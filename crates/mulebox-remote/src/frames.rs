//! What travels inside the inner TLS (`mulebox-remote/1`): frames of a kind byte, a 4-byte
//! big-endian length and at most [`MAX_FRAME`] bytes. The same frames carry a request from the
//! gateway to the coordinator's remote entry, a Unix socket on the node.
//!
//! One request at a time per session, as one `mulebox rpc...` run over SSH today: the device sends
//! `Open` (`{"op": "rpc", "args": [...]}`), its input as `Data` and `End`; the gateway answers with
//! the output as `Data`, what the node said on stderr as `Err`, and `Exit` (`{"code": 0}`). `Ping`
//! is answered by `Pong` at any time. `Bye` ends a session with why (`{"error", "message"}`).

use serde::{Deserialize, Serialize};
use tokio::io::{AsyncRead, AsyncReadExt as _, AsyncWrite, AsyncWriteExt as _};

/// The largest frame's body (design.md, Numbers: frames of 256 KB).
pub const MAX_FRAME: usize = 256 * 1024;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Open,
    Data,
    End,
    Exit,
    Err,
    Ping,
    Pong,
    Bye,
}

impl Kind {
    #[must_use]
    pub fn byte(self) -> u8 {
        match self {
            Self::Open => 1,
            Self::Data => 2,
            Self::End => 3,
            Self::Exit => 4,
            Self::Err => 5,
            Self::Ping => 6,
            Self::Pong => 7,
            Self::Bye => 8,
        }
    }

    #[must_use]
    pub fn from_byte(byte: u8) -> Option<Self> {
        Some(match byte {
            1 => Self::Open,
            2 => Self::Data,
            3 => Self::End,
            4 => Self::Exit,
            5 => Self::Err,
            6 => Self::Ping,
            7 => Self::Pong,
            8 => Self::Bye,
            _ => return None,
        })
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Frame {
    pub kind: Kind,
    pub body: Vec<u8>,
}

/// A request: which of the node's streams (`rpc`, `rpc-upload`, ...) and its words.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Open {
    pub op: String,
    #[serde(default)]
    pub args: Vec<String>,
}

/// How a request ended: the exit code `mulebox rpc...` would have given, and for a refusal its
/// code and words.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Exit {
    pub code: i32,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub message: Option<String>,
    /// The project the request was about, when the node knew it (for the gateway's audit log).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub project: Option<String>,
}

/// Why a session ended.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Bye {
    pub error: String,
    pub message: String,
}

impl Frame {
    #[must_use]
    pub fn new(kind: Kind, body: Vec<u8>) -> Self {
        Self { kind, body }
    }

    /// A frame whose body is `value` as JSON.
    #[must_use]
    pub fn json<T: Serialize>(kind: Kind, value: &T) -> Self {
        Self::new(kind, serde_json::to_vec(value).unwrap_or_default())
    }

    /// The body read as JSON.
    ///
    /// # Errors
    /// When it is not that JSON.
    pub fn parse<T: for<'de> Deserialize<'de>>(&self) -> std::io::Result<T> {
        serde_json::from_slice(&self.body).map_err(|e| invalid(format!("a frame's body: {e}")))
    }
}

fn invalid(why: impl Into<String>) -> std::io::Error {
    std::io::Error::new(std::io::ErrorKind::InvalidData, why.into())
}

/// Frames taken out of bytes as they come, for a loop that reads with `select!`: a read of a
/// stream is safe to cancel there, a read of a whole frame is not.
#[derive(Default)]
pub struct Decoder {
    buf: Vec<u8>,
    /// Where the bytes not yet given as a frame begin.
    start: usize,
}

impl Decoder {
    pub fn push(&mut self, bytes: &[u8]) {
        self.buf.drain(..self.start);
        self.start = 0;
        self.buf.extend_from_slice(bytes);
    }

    /// The bytes held, not yet given as a frame.
    #[must_use]
    pub fn waiting(&self) -> usize {
        self.buf.len() - self.start
    }

    /// Whether a whole frame is there.
    #[must_use]
    pub fn whole(&self) -> bool {
        let buf = &self.buf[self.start..];
        buf.len() >= 5
            && buf.len() - 5 >= u32::from_be_bytes([buf[1], buf[2], buf[3], buf[4]]) as usize
    }

    /// The next whole frame, if one is there.
    ///
    /// # Errors
    /// An unknown kind, or a body over [`MAX_FRAME`].
    pub fn next_frame(&mut self) -> std::io::Result<Option<Frame>> {
        let buf = &self.buf[self.start..];
        if buf.len() < 5 {
            return Ok(None);
        }
        let kind = Kind::from_byte(buf[0]).ok_or_else(|| invalid("an unknown frame kind"))?;
        let len = u32::from_be_bytes([buf[1], buf[2], buf[3], buf[4]]) as usize;
        if len > MAX_FRAME {
            return Err(invalid("a frame over its limit"));
        }
        if buf.len() < 5 + len {
            return Ok(None);
        }
        let body = buf[5..5 + len].to_vec();
        self.start += 5 + len;
        Ok(Some(Frame { kind, body }))
    }

    /// Whether part of a frame is waiting for the rest.
    #[must_use]
    pub fn partial(&self) -> bool {
        self.waiting() > 0
    }
}

/// The next frame; None when the stream ended cleanly before one began.
///
/// # Errors
/// A broken stream, an unknown kind, or a body over [`MAX_FRAME`].
pub async fn read<R: AsyncRead + Unpin>(from: &mut R) -> std::io::Result<Option<Frame>> {
    let mut head = [0u8; 5];
    let first = from.read(&mut head[..1]).await?;
    if first == 0 {
        return Ok(None);
    }
    from.read_exact(&mut head[1..]).await?;
    let kind = Kind::from_byte(head[0]).ok_or_else(|| invalid("an unknown frame kind"))?;
    let len = u32::from_be_bytes([head[1], head[2], head[3], head[4]]) as usize;
    if len > MAX_FRAME {
        return Err(invalid("a frame over its limit"));
    }
    let mut body = vec![0u8; len];
    from.read_exact(&mut body).await?;
    Ok(Some(Frame { kind, body }))
}

/// `frame` as its bytes.
///
/// # Errors
/// A body over [`MAX_FRAME`].
pub fn encode(frame: &Frame) -> std::io::Result<Vec<u8>> {
    let len = u32::try_from(frame.body.len())
        .ok()
        .filter(|n| *n as usize <= MAX_FRAME)
        .ok_or_else(|| invalid("a frame over its limit"))?;
    let mut bytes = Vec::with_capacity(5 + frame.body.len());
    bytes.push(frame.kind.byte());
    bytes.extend_from_slice(&len.to_be_bytes());
    bytes.extend_from_slice(&frame.body);
    Ok(bytes)
}

/// Writes `frame` and flushes it.
///
/// # Errors
/// A body over [`MAX_FRAME`], or a broken stream.
pub async fn write<W: AsyncWrite + Unpin>(to: &mut W, frame: &Frame) -> std::io::Result<()> {
    to.write_all(&encode(frame)?).await?;
    to.flush().await
}

/// Writes `data` as `Data` frames of at most [`MAX_FRAME`] each.
///
/// # Errors
/// A broken stream.
pub async fn write_data<W: AsyncWrite + Unpin>(to: &mut W, data: &[u8]) -> std::io::Result<()> {
    for chunk in data.chunks(MAX_FRAME) {
        write(to, &Frame::new(Kind::Data, chunk.to_vec())).await?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{Exit, Frame, Kind, MAX_FRAME, read, write};

    #[tokio::test]
    async fn frames_go_and_come_back_whole() {
        let (mut a, mut b) = tokio::io::duplex(1 << 20);
        let exit = Exit {
            code: 4,
            error: Some("remote.not_allowed".into()),
            ..Exit::default()
        };
        write(&mut a, &Frame::json(Kind::Exit, &exit))
            .await
            .unwrap();
        write(&mut a, &Frame::new(Kind::Data, vec![7; MAX_FRAME]))
            .await
            .unwrap();
        drop(a);
        let got = read(&mut b).await.unwrap().unwrap();
        assert_eq!(got.kind, Kind::Exit);
        assert_eq!(got.parse::<Exit>().unwrap(), exit);
        assert_eq!(read(&mut b).await.unwrap().unwrap().body.len(), MAX_FRAME);
        assert!(read(&mut b).await.unwrap().is_none());
    }

    #[test]
    fn a_decoder_takes_frames_out_as_their_bytes_come() {
        let mut bytes = vec![6, 0, 0, 0, 2, 1, 2, 3, 0, 0, 0, 0];
        let mut d = super::Decoder::default();
        d.push(&bytes[..3]);
        assert!(d.next_frame().unwrap().is_none());
        d.push(&bytes.split_off(3));
        assert_eq!(
            d.next_frame().unwrap().unwrap(),
            Frame::new(Kind::Ping, vec![1, 2])
        );
        assert_eq!(
            d.next_frame().unwrap().unwrap(),
            Frame::new(Kind::End, vec![])
        );
        assert!(!d.partial());
        d.push(&[0, 0, 0, 0, 0]);
        assert!(d.next_frame().is_err());
    }

    #[tokio::test]
    async fn an_unknown_kind_or_an_oversized_frame_is_refused() {
        use tokio::io::AsyncWriteExt as _;
        let (mut a, mut b) = tokio::io::duplex(64);
        a.write_all(&[9, 0, 0, 0, 0]).await.unwrap();
        assert!(read(&mut b).await.is_err());
        let (mut a, mut b) = tokio::io::duplex(64);
        let len = u32::try_from(MAX_FRAME + 1).unwrap().to_be_bytes();
        a.write_all(&[2, len[0], len[1], len[2], len[3]])
            .await
            .unwrap();
        assert!(read(&mut b).await.is_err());
        let mut sink = tokio::io::sink();
        assert!(
            write(&mut sink, &Frame::new(Kind::Data, vec![0; MAX_FRAME + 1]))
                .await
                .is_err()
        );
    }
}
