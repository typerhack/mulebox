//! The device's end of a session: through the relay to the gateway, the inner TLS as its client
//! (its own certificate, the root it was paired with, the gateway's pinned key), then requests one
//! at a time. `mulebox-link call` runs one; the held sessions of M27.7 build on the same.

use std::time::Duration;

use mulebox_tls::{Fingerprint, GATEWAY_NAME};
use rustls::pki_types::{CertificateDer, PrivateKeyDer, ServerName};
use tokio::io::{AsyncRead, AsyncReadExt as _, AsyncWrite, AsyncWriteExt as _};
use tokio_rustls::client::TlsStream;

use crate::dial::{self, DialError, Target};
use crate::frames::{self, Bye, Decoder, Exit, Frame, Kind, Open};
use crate::outer::Outer;
use crate::wsio::WsIo;
use crate::{HEARTBEAT, SILENCE};

/// What a device connects with: kept in `~/.mulebox/remote/` since its pairing.
pub struct Credentials {
    pub root: CertificateDer<'static>,
    pub gateway_pin: Fingerprint,
    pub cert: CertificateDer<'static>,
    pub key: PrivateKeyDer<'static>,
    pub relay: Target,
    pub token: String,
}

#[derive(Debug)]
pub enum CallError {
    Dial(DialError),
    /// The inner TLS failed: a gateway that is not the pinned one, or bytes changed on the way.
    Tls(String),
    /// The gateway ended the session, with its code.
    Bye(Bye),
    Broken(String),
}

impl std::fmt::Display for CallError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Dial(e) => write!(f, "{e}"),
            Self::Tls(e) => write!(f, "the inner TLS: {e}"),
            Self::Bye(b) => write!(f, "{}", b.message),
            Self::Broken(e) => write!(f, "the session broke: {e}"),
        }
    }
}

impl std::error::Error for CallError {}

pub struct Session {
    tls: TlsStream<WsIo<Outer>>,
    decoder: Decoder,
}

const HANDSHAKE_WAIT: Duration = Duration::from_secs(20);

/// Opens a session.
///
/// # Errors
/// The relay not reached or refusing ([`CallError::Dial`]), or the inner TLS failing.
pub async fn connect(creds: Credentials) -> Result<Session, CallError> {
    let ws = dial::dial(&creds.relay, &creds.token, None)
        .await
        .map_err(CallError::Dial)?;
    let config = mulebox_tls::client_config(&creds.root, creds.gateway_pin, creds.cert, creds.key)
        .map_err(|e| CallError::Tls(e.to_string()))?;
    let name = ServerName::try_from(GATEWAY_NAME).map_err(|e| CallError::Tls(e.to_string()))?;
    let connect = tokio_rustls::TlsConnector::from(config).connect(name, WsIo::new(ws));
    let tls = tokio::time::timeout(HANDSHAKE_WAIT, connect)
        .await
        .map_err(|_| CallError::Tls("the handshake took too long".into()))?
        .map_err(|e| CallError::Tls(e.to_string()))?;
    mulebox_tls::check_session(tls.get_ref().1).map_err(|e| CallError::Tls(e.to_string()))?;
    Ok(Session {
        tls,
        decoder: Decoder::default(),
    })
}

impl Session {
    async fn send(&mut self, frame: &Frame) -> Result<(), CallError> {
        frames::write(&mut self.tls, frame)
            .await
            .map_err(|e| CallError::Broken(e.to_string()))
    }

    /// The next frame from the gateway, a `Bye` turned into its error.
    async fn next(&mut self, buf: &mut [u8]) -> Result<Option<Frame>, CallError> {
        loop {
            if let Some(frame) = self
                .decoder
                .next_frame()
                .map_err(|e| CallError::Broken(e.to_string()))?
            {
                if frame.kind == Kind::Bye {
                    let bye: Bye = frame
                        .parse()
                        .map_err(|e| CallError::Broken(e.to_string()))?;
                    return Err(CallError::Bye(bye));
                }
                return Ok(Some(frame));
            }
            let n = self.tls.read(buf).await.map_err(|e| {
                if e.kind() == std::io::ErrorKind::InvalidData {
                    CallError::Tls(e.to_string())
                } else {
                    CallError::Broken(e.to_string())
                }
            })?;
            if n == 0 {
                return Ok(None);
            }
            self.decoder.push(&buf[..n]);
        }
    }

    /// Runs one request: `input` to its end as the request's input, its output to `output`, what
    /// the node said on stderr to `errors`; how it ended.
    ///
    /// # Errors
    /// The session failing or ended by the gateway.
    pub async fn call(
        &mut self,
        open: &Open,
        mut input: impl AsyncRead + Unpin,
        mut output: impl AsyncWrite + Unpin,
        mut errors: impl AsyncWrite + Unpin,
    ) -> Result<Exit, CallError> {
        self.send(&Frame::json(Kind::Open, open)).await?;
        let mut ping = tokio::time::interval(HEARTBEAT);
        let (mut chunk, mut buf) = (vec![0u8; frames::MAX_FRAME], vec![0u8; 64 * 1024]);
        let mut input_open = true;
        let mut heard = tokio::time::Instant::now();
        loop {
            tokio::select! {
                n = input.read(&mut chunk), if input_open => {
                    let n = n.map_err(|e| CallError::Broken(format!("the input: {e}")))?;
                    if n == 0 {
                        input_open = false;
                        self.send(&Frame::new(Kind::End, Vec::new())).await?;
                    } else {
                        self.send(&Frame::new(Kind::Data, chunk[..n].to_vec())).await?;
                    }
                }
                got = self.next(&mut buf) => {
                    heard = tokio::time::Instant::now();
                    let Some(frame) = got? else {
                        return Err(CallError::Broken("the gateway closed the session".into()));
                    };
                    let write = |e: std::io::Error| CallError::Broken(format!("the output: {e}"));
                    match frame.kind {
                        Kind::Data => output.write_all(&frame.body).await.map_err(write)?,
                        Kind::Err => errors.write_all(&frame.body).await.map_err(write)?,
                        Kind::Exit => {
                            output.flush().await.map_err(write)?;
                            return frame.parse().map_err(|e| CallError::Broken(e.to_string()));
                        }
                        _ => {}
                    }
                }
                _ = ping.tick() => {
                    if heard.elapsed() > SILENCE {
                        return Err(CallError::Broken("nothing heard from the gateway".into()));
                    }
                    self.send(&Frame::new(Kind::Ping, Vec::new())).await?;
                }
            }
        }
    }
}
