//! The device's end of a session: through the relay to the gateway, the inner TLS as its client
//! (its own certificate, the root it was paired with, the gateway's pinned key), then requests one
//! at a time. `mulebox-link call` runs one; `mulebox-link hold` keeps sessions open and passes
//! a call's frames through (M27.7), so the same [`Session::call`] also runs over its local socket.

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

/// One request at a time over a stream of frames: the inner TLS to the gateway ([`connect`]), or a
/// local socket to `mulebox-link hold`, which passes the frames on ([`Session::over`]).
pub struct Session<S = TlsStream<WsIo<Outer>>> {
    tls: S,
    decoder: Decoder,
}

/// A session to the gateway, through the relay.
pub type Remote = Session<TlsStream<WsIo<Outer>>>;

const HANDSHAKE_WAIT: Duration = Duration::from_secs(20);

/// Opens a session.
///
/// # Errors
/// The relay not reached or refusing ([`CallError::Dial`]), or the inner TLS failing.
pub async fn connect(creds: Credentials) -> Result<Remote, CallError> {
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

impl<S: AsyncRead + AsyncWrite + Unpin> Session<S> {
    /// A session over a stream that already carries frames (`mulebox-link hold`'s socket).
    pub fn over(stream: S) -> Self {
        Self {
            tls: stream,
            decoder: Decoder::default(),
        }
    }

    /// Sends one frame.
    ///
    /// # Errors
    /// The stream broke.
    pub async fn send(&mut self, frame: &Frame) -> Result<(), CallError> {
        // A deadline, as a write that never ends (a stalled relay) would keep the caller from
        // reading the gateway's refusal or noticing the silence.
        tokio::time::timeout(SILENCE, frames::write(&mut self.tls, frame))
            .await
            .map_err(|_| CallError::Broken("a write waited too long".into()))?
            .map_err(|e| CallError::Broken(e.to_string()))
    }

    /// The next frame as it came, a `Bye` included; None at the stream's end. Safe to cancel
    /// (in a `select!`): a frame read halfway stays in the decoder.
    ///
    /// # Errors
    /// The stream broke, or carried what is not a frame.
    pub async fn read_frame(&mut self, buf: &mut [u8]) -> Result<Option<Frame>, CallError> {
        loop {
            if let Some(frame) = self
                .decoder
                .next_frame()
                .map_err(|e| CallError::Broken(e.to_string()))?
            {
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

    /// The next frame from the gateway, a `Bye` turned into its error.
    async fn next(&mut self, buf: &mut [u8]) -> Result<Option<Frame>, CallError> {
        let frame = self.read_frame(buf).await?;
        if let Some(frame) = frame.as_ref().filter(|f| f.kind == Kind::Bye) {
            let bye: Bye = frame
                .parse()
                .map_err(|e| CallError::Broken(e.to_string()))?;
            return Err(CallError::Bye(bye));
        }
        Ok(frame)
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
                        // Taken: the gateway reads (an upload over a slow link keeps its
                        // session, though the loop reads less often while it writes).
                        heard = tokio::time::Instant::now();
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
