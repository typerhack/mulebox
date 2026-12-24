//! Frames both ways over one stream, reading beside writing: while a frame is written, what the
//! other side sends is still read, so a long write on a slow line hides neither its pings nor its
//! silence. When the other side was last heard is kept here and moves only as its bytes come: a
//! write that ends says that a buffer, or a relay that reads on, took it, not that the other side
//! is there.

use std::future::poll_fn;
use std::pin::Pin;
use std::task::{Context, Poll, ready};
use std::time::Duration;

use tokio::io::{AsyncRead, AsyncWrite, ReadBuf};
use tokio::time::Instant;

use crate::frames::{self, Decoder, Frame, MAX_FRAME};

/// What is read ahead while writing: up to a whole frame and one more read, then the other side
/// waits until those frames are taken.
const AHEAD: usize = MAX_FRAME + 5;
const CHUNK: usize = 64 * 1024;

pub struct FrameStream<S> {
    io: S,
    decoder: Decoder,
    chunk: Vec<u8>,
    heard: Instant,
    ended: bool,
    /// A write began and did not end well: what follows would land in the middle of a frame.
    cut: bool,
    /// A read that failed beside a write, for the next read to say.
    failed: Option<std::io::Error>,
}

impl<S: AsyncRead + AsyncWrite + Unpin> FrameStream<S> {
    pub fn new(io: S) -> Self {
        Self {
            io,
            decoder: Decoder::default(),
            chunk: vec![0; CHUNK],
            heard: Instant::now(),
            ended: false,
            cut: false,
            failed: None,
        }
    }

    pub fn io_mut(&mut self) -> &mut S {
        &mut self.io
    }

    /// Counts the silence from now, as when a request begins on a stream that lay idle.
    pub fn restart_silence(&mut self) {
        self.heard = Instant::now();
    }

    /// Whether nothing came for `limit`. What waits unread is taken first: a loop busy elsewhere
    /// must not take its own deafness for the other side's silence.
    pub async fn silent(&mut self, limit: Duration) -> bool {
        if self.heard.elapsed() > limit {
            self.look().await;
        }
        self.heard.elapsed() > limit
    }

    /// Reads what is there already, without waiting for more; whether a whole frame is held then.
    pub async fn look(&mut self) -> bool {
        let look = poll_fn(|cx| {
            self.hear(cx);
            Poll::Ready(())
        });
        tokio::task::unconstrained(look).await;
        self.behind()
    }

    /// Whether a whole frame read ahead is yet to be taken: how long ago something came says
    /// nothing of the other side then, as this one is behind.
    #[must_use]
    pub fn behind(&self) -> bool {
        self.decoder.whole()
    }

    /// The next whole frame among the bytes read, if one is there.
    ///
    /// # Errors
    /// What is not a frame.
    pub fn next_frame(&mut self) -> std::io::Result<Option<Frame>> {
        self.decoder.next_frame()
    }

    /// Reads more bytes; false at the stream's end. Safe to cancel (in a `select!`).
    ///
    /// # Errors
    /// The stream broke.
    pub async fn fill(&mut self) -> std::io::Result<bool> {
        poll_fn(|cx| self.poll_fill(cx)).await
    }

    /// The next frame; None at the stream's end. Safe to cancel (in a `select!`): a frame read
    /// halfway stays here.
    ///
    /// # Errors
    /// The stream broke, or carried what is not a frame.
    pub async fn read_frame(&mut self) -> std::io::Result<Option<Frame>> {
        loop {
            if let Some(frame) = self.next_frame()? {
                return Ok(Some(frame));
            }
            if !self.fill().await? {
                return Ok(None);
            }
        }
    }

    /// Writes `frame` and flushes it, reading what comes meanwhile. Once a write failed or was
    /// dropped half way (a deadline), every later one is refused; reading goes on.
    ///
    /// # Errors
    /// A body over [`MAX_FRAME`], a broken stream, or one whose last write was cut short.
    pub async fn send(&mut self, frame: &Frame) -> std::io::Result<()> {
        self.write(&frames::encode(frame)?).await
    }

    /// Flushes what the stream itself has to send (TLS's new keys), reading what comes meanwhile.
    ///
    /// # Errors
    /// A broken stream.
    pub async fn flush(&mut self) -> std::io::Result<()> {
        self.write(&[]).await
    }

    async fn write(&mut self, bytes: &[u8]) -> std::io::Result<()> {
        if std::mem::replace(&mut self.cut, true) {
            let why = "an earlier write was cut short";
            return Err(std::io::Error::new(std::io::ErrorKind::BrokenPipe, why));
        }
        let mut done = 0;
        let written = poll_fn(|cx| {
            self.hear(cx);
            while done < bytes.len() {
                let n = ready!(Pin::new(&mut self.io).poll_write(cx, &bytes[done..]))?;
                if n == 0 {
                    return Poll::Ready(Err(std::io::ErrorKind::WriteZero.into()));
                }
                done += n;
            }
            Pin::new(&mut self.io).poll_flush(cx)
        })
        .await;
        self.cut = written.is_err();
        written
    }

    /// Takes what is there to read, up to [`AHEAD`]; an end or an error is left for [`Self::fill`].
    fn hear(&mut self, cx: &mut Context<'_>) {
        while !self.ended && self.failed.is_none() && self.decoder.waiting() < AHEAD {
            match self.poll_fill(cx) {
                Poll::Ready(Ok(_)) => {}
                Poll::Ready(Err(e)) => self.failed = Some(e),
                Poll::Pending => return,
            }
        }
    }

    fn poll_fill(&mut self, cx: &mut Context<'_>) -> Poll<std::io::Result<bool>> {
        if let Some(e) = self.failed.take() {
            return Poll::Ready(Err(e));
        }
        if self.ended {
            return Poll::Ready(Ok(false));
        }
        let mut buf = ReadBuf::new(&mut self.chunk);
        ready!(Pin::new(&mut self.io).poll_read(cx, &mut buf))?;
        if buf.filled().is_empty() {
            self.ended = true;
            return Poll::Ready(Ok(false));
        }
        self.heard = Instant::now();
        self.decoder.push(buf.filled());
        Poll::Ready(Ok(true))
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use tokio::io::{AsyncReadExt as _, AsyncWriteExt as _, DuplexStream, duplex, split};
    use tokio::time::sleep;

    use super::{AHEAD, CHUNK, FrameStream};
    use crate::frames::{self, Frame, Kind, MAX_FRAME};
    use crate::{HEARTBEAT, SILENCE};

    fn pair() -> (FrameStream<DuplexStream>, DuplexStream) {
        let (near, far) = duplex(1024);
        (FrameStream::new(near), far)
    }

    fn ping() -> Frame {
        Frame::new(Kind::Ping, vec![1])
    }

    #[tokio::test(start_paused = true)]
    async fn what_the_other_side_sends_is_heard_during_one_long_write() {
        let (mut stream, far) = pair();
        let (mut far_read, mut far_write) = split(far);
        let pings = tokio::spawn(async move {
            for _ in 0..6 {
                sleep(HEARTBEAT).await;
                frames::write(&mut far_write, &ping()).await.unwrap();
            }
            // Only now does it read, two silences later.
            frames::read(&mut far_read).await.unwrap().unwrap()
        });
        stream
            .send(&Frame::new(Kind::Data, vec![7; MAX_FRAME]))
            .await
            .unwrap();
        assert!(stream.heard.elapsed() < Duration::from_secs(1));
        assert!(!stream.silent(SILENCE).await);
        assert_eq!(pings.await.unwrap().body.len(), MAX_FRAME);
        for _ in 0..6 {
            assert_eq!(stream.next_frame().unwrap(), Some(ping()));
        }
        assert_eq!(stream.next_frame().unwrap(), None);
    }

    #[tokio::test(start_paused = true)]
    async fn writes_that_are_taken_say_nothing_of_the_other_side() {
        let (mut stream, mut far) = pair();
        tokio::spawn(async move { tokio::io::copy(&mut far, &mut tokio::io::sink()).await });
        for _ in 0..4 {
            sleep(HEARTBEAT).await;
            stream.send(&ping()).await.unwrap();
        }
        assert!(stream.silent(SILENCE).await);
    }

    #[tokio::test(start_paused = true)]
    async fn what_waits_unread_is_not_silence() {
        let (mut stream, mut far) = pair();
        frames::write(&mut far, &ping()).await.unwrap();
        sleep(SILENCE * 2).await; // busy elsewhere
        assert!(!stream.silent(SILENCE).await);
        assert_eq!(stream.read_frame().await.unwrap(), Some(ping()));
    }

    #[tokio::test(start_paused = true)]
    async fn a_write_reads_ahead_only_so_far() {
        let (mut stream, far) = pair();
        let (_far_read, mut far_write) = split(far);
        tokio::spawn(async move { while far_write.write_all(&[6, 0, 0, 0, 0]).await.is_ok() {} });
        let frame = Frame::new(Kind::Data, vec![7; MAX_FRAME]);
        let stuck = tokio::time::timeout(SILENCE, stream.send(&frame)).await;
        assert!(stuck.is_err());
        assert!((AHEAD..AHEAD + CHUNK).contains(&stream.decoder.waiting()));
    }

    #[tokio::test(start_paused = true)]
    async fn a_stream_with_a_write_cut_short_is_never_written_again() {
        let (mut stream, mut far) = pair();
        let long = Frame::new(Kind::Data, vec![7; 10_000]);
        let cut = tokio::time::timeout(SILENCE, stream.send(&long)).await;
        assert!(cut.is_err());
        let rest = tokio::spawn(async move {
            let mut all = Vec::new();
            far.read_to_end(&mut all).await.unwrap();
            all.len()
        });
        assert!(stream.send(&ping()).await.is_err());
        assert!(stream.flush().await.is_err());
        drop(stream);
        assert_eq!(rest.await.unwrap(), 1024, "only what fitted before the cut");
    }

    #[tokio::test]
    async fn frames_then_the_end_met_during_a_write_are_read_after_it() {
        let (mut stream, far) = pair();
        let (mut far_read, mut far_write) = split(far);
        let other = tokio::spawn(async move {
            frames::write(&mut far_write, &ping()).await.unwrap();
            far_write.shutdown().await.unwrap();
            let mut all = Vec::new();
            far_read.read_to_end(&mut all).await.unwrap();
            all.len()
        });
        stream
            .send(&Frame::new(Kind::Data, vec![7; 10_000]))
            .await
            .unwrap();
        assert_eq!(stream.read_frame().await.unwrap(), Some(ping()));
        assert_eq!(stream.read_frame().await.unwrap(), None);
        drop(stream);
        assert_eq!(other.await.unwrap(), 10_005);
    }
}
