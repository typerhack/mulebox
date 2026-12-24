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
use crate::frames::{self, Bye, Exit, Frame, Kind, Open};
use crate::outer::Outer;
use crate::stream::FrameStream;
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
    stream: FrameStream<S>,
}

/// A session to the gateway, through the relay.
pub type Remote = Session<TlsStream<WsIo<Outer>>>;

const HANDSHAKE_WAIT: Duration = Duration::from_secs(20);
/// After a write failed, how long what the gateway said last (why it refuses, or ended the
/// session) is still read for.
pub const LAST_WORDS: Duration = Duration::from_secs(2);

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
    Ok(Session::over(tls))
}

impl<S: AsyncRead + AsyncWrite + Unpin> Session<S> {
    /// A session over a stream that carries frames (the inner TLS, `mulebox-link hold`'s socket).
    pub fn over(stream: S) -> Self {
        Self {
            stream: FrameStream::new(stream),
        }
    }

    /// Sends one frame, reading beside it what the other side sends (stream.rs).
    ///
    /// # Errors
    /// The stream broke.
    pub async fn send(&mut self, frame: &Frame) -> Result<(), CallError> {
        // A deadline, as a write that never ends (a stalled relay) would keep the caller from
        // the gateway's refusal, read beside it but taken only after it.
        tokio::time::timeout(SILENCE, self.stream.send(frame))
            .await
            .map_err(|_| CallError::Broken("a write waited too long".into()))?
            .map_err(|e| CallError::Broken(e.to_string()))
    }

    /// Whether a frame read already is yet to be taken.
    #[must_use]
    pub fn behind(&self) -> bool {
        self.stream.behind()
    }

    /// Reads what is there already; whether a whole frame is yet to be taken then.
    pub async fn look(&mut self) -> bool {
        self.stream.look().await
    }

    /// Sends one frame with no deadline: to a caller on this machine, which may be slow to read.
    ///
    /// # Errors
    /// The stream broke.
    pub async fn send_unhurried(&mut self, frame: &Frame) -> Result<(), CallError> {
        let sent = self.stream.send(frame).await;
        sent.map_err(|e| CallError::Broken(e.to_string()))
    }

    /// Waits for `work` (output a slow reader has yet to take) and pings the other side meanwhile,
    /// so that it does not take this one for gone. What comes is read only as far as a write reads
    /// ahead (stream.rs). Also whether every ping went: when not, nothing more can be sent, but
    /// what came before can still be read.
    pub async fn beside<T>(&mut self, work: impl Future<Output = T>) -> (T, bool) {
        let mut work = std::pin::pin!(work);
        let ping = Frame::new(Kind::Ping, Vec::new());
        let mut sends = true;
        loop {
            tokio::select! {
                biased;
                done = &mut work => return (done, sends),
                () = tokio::time::sleep(HEARTBEAT), if sends => {}
            }
            let mut beat = std::pin::pin!(self.send(&ping));
            tokio::select! {
                biased;
                done = &mut work => return (done, beat.await.is_ok()), // never half a frame
                sent = &mut beat => sends = sent.is_ok(),
            }
        }
    }

    /// The next frame as it came, a `Bye` included; None at the stream's end. Safe to cancel
    /// (in a `select!`): a frame read halfway stays in the decoder.
    ///
    /// # Errors
    /// The stream broke, or carried what is not a frame.
    pub async fn read_frame(&mut self) -> Result<Option<Frame>, CallError> {
        let broken = |e: std::io::Error| CallError::Broken(e.to_string());
        loop {
            if let Some(frame) = self.stream.next_frame().map_err(broken)? {
                return Ok(Some(frame));
            }
            let more = self.stream.fill().await.map_err(|e| {
                if e.kind() == std::io::ErrorKind::InvalidData {
                    CallError::Tls(e.to_string())
                } else {
                    broken(e)
                }
            })?;
            if !more {
                return Ok(None);
            }
        }
    }

    /// The next frame from the gateway, a `Bye` turned into its error.
    async fn next(&mut self) -> Result<Option<Frame>, CallError> {
        let frame = self.read_frame().await?;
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
        let mut failed = Failed::default();
        failed.note(self.send(&Frame::json(Kind::Open, open)).await);
        let mut ping = tokio::time::interval(HEARTBEAT);
        let mut chunk = vec![0u8; frames::MAX_FRAME];
        let (mut input_open, mut sends) = (true, true);
        self.stream.restart_silence();
        loop {
            tokio::select! {
                n = input.read(&mut chunk), if input_open && sends && !failed.any() => {
                    let n = n.map_err(|e| CallError::Broken(format!("the input: {e}")))?;
                    if n == 0 {
                        input_open = false;
                        failed.note(self.send(&Frame::new(Kind::End, Vec::new())).await);
                    } else {
                        failed.note(self.send(&Frame::new(Kind::Data, chunk[..n].to_vec())).await);
                        // During an upload the gateway sends only pongs, each behind the input
                        // still in the buffers on the way: on a slow line that takes minutes, so
                        // input taken still counts here. It ends with the input, and the gateway
                        // itself goes only by what this side sends.
                        self.stream.restart_silence();
                    }
                }
                got = self.next() => {
                    let Some(frame) = got? else {
                        return Err(CallError::Broken("the gateway closed the session".into()));
                    };
                    let taking = tokio::time::Instant::now();
                    let write = |e: std::io::Error| CallError::Broken(format!("the output: {e}"));
                    match frame.kind {
                        Kind::Data => {
                            let (put, pinged) = self.beside(output.write_all(&frame.body)).await;
                            put.map_err(write)?;
                            sends &= pinged;
                        }
                        Kind::Err => {
                            let (put, pinged) = self.beside(errors.write_all(&frame.body)).await;
                            put.map_err(write)?;
                            sends &= pinged;
                        }
                        Kind::Exit => {
                            output.flush().await.map_err(write)?;
                            return frame.parse().map_err(|e| CallError::Broken(e.to_string()));
                        }
                        _ => {}
                    }
                    failed.leave_out(taking);
                }
                () = failed.over(), if !self.stream.behind() => {
                    if !self.stream.look().await && let Some(why) = failed.take() {
                        return Err(why);
                    }
                }
                _ = ping.tick(), if !failed.any() => {
                    if !self.stream.behind() && self.stream.silent(SILENCE).await {
                        return Err(CallError::Broken("nothing heard from the gateway".into()));
                    }
                    if sends {
                        // One that fails: what came before it (a Bye, an Exit) is read first.
                        sends = self.send(&Frame::new(Kind::Ping, Vec::new())).await.is_ok();
                    }
                }
            }
        }
    }
}

/// The write of a request that failed, told only once what was still to be read has been.
#[derive(Default)]
pub struct Failed(Option<(CallError, tokio::time::Instant)>);

impl Failed {
    /// Keeps `sent`'s failure, if it is one.
    pub fn note(&mut self, sent: Result<(), CallError>) {
        if let Err(why) = sent {
            self.0 = Some((why, tokio::time::Instant::now() + LAST_WORDS));
        }
    }

    #[must_use]
    pub fn any(&self) -> bool {
        self.0.is_some()
    }

    /// Leaves out the time since `from`, spent on a slow reader and not on waiting for the gateway.
    pub fn leave_out(&mut self, from: tokio::time::Instant) {
        if let Some((_, until)) = &mut self.0 {
            *until += from.elapsed();
        }
    }

    /// Waits until [`LAST_WORDS`] after the failure; for ever without one. Safe to cancel.
    pub async fn over(&self) {
        match &self.0 {
            Some((_, until)) => tokio::time::sleep_until(*until).await,
            None => std::future::pending().await,
        }
    }

    /// The failure itself, if there is one.
    pub fn take(&mut self) -> Option<CallError> {
        self.0.take().map(|(why, _)| why)
    }
}
