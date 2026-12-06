//! The inner TLS's bytes over a joined pair of the relay: each write a binary WebSocket message
//! of at most the relay's limit, each binary message read back as bytes. Pings and pongs are the
//! WebSocket's own and never reach the reader; a text message breaks the protocol.

use std::io;
use std::pin::Pin;
use std::task::{Context, Poll, ready};

use futures_util::{Sink as _, Stream as _};
use mulebox_relay::wire::MAX_MESSAGE;
use tokio::io::{AsyncRead, AsyncWrite, ReadBuf};
use tokio_tungstenite::WebSocketStream;
use tokio_tungstenite::tungstenite::{Bytes, Message};

pub struct WsIo<S> {
    ws: WebSocketStream<S>,
    buf: Bytes,
    pos: usize,
    ended: bool,
    close_code: Option<u16>,
}

impl<S> WsIo<S> {
    #[must_use]
    pub fn new(ws: WebSocketStream<S>) -> Self {
        Self {
            ws,
            buf: Bytes::new(),
            pos: 0,
            ended: false,
            close_code: None,
        }
    }

    /// The close code the other side ended with, once it has (such as the relay's 4002, revoked).
    #[must_use]
    pub fn close_code(&self) -> Option<u16> {
        self.close_code
    }
}

fn broken(e: impl std::fmt::Display) -> io::Error {
    io::Error::new(io::ErrorKind::BrokenPipe, e.to_string())
}

impl<S: AsyncRead + AsyncWrite + Unpin> AsyncRead for WsIo<S> {
    fn poll_read(
        self: Pin<&mut Self>,
        cx: &mut Context<'_>,
        out: &mut ReadBuf<'_>,
    ) -> Poll<io::Result<()>> {
        let this = self.get_mut();
        loop {
            if this.pos < this.buf.len() {
                let n = out.remaining().min(this.buf.len() - this.pos);
                out.put_slice(&this.buf[this.pos..this.pos + n]);
                this.pos += n;
                return Poll::Ready(Ok(()));
            }
            if this.ended {
                return Poll::Ready(Ok(())); // the end of the stream
            }
            match ready!(Pin::new(&mut this.ws).poll_next(cx)) {
                Some(Ok(Message::Binary(bytes))) => {
                    this.buf = bytes;
                    this.pos = 0;
                }
                Some(Ok(Message::Close(frame))) => {
                    this.close_code = frame.map(|f| u16::from(f.code));
                    this.ended = true;
                }
                Some(Ok(Message::Text(_))) => {
                    return Poll::Ready(Err(io::Error::new(
                        io::ErrorKind::InvalidData,
                        "a text message on a joined pair",
                    )));
                }
                Some(Ok(_)) => {} // ping, pong: the WebSocket answers them itself
                Some(Err(e)) => return Poll::Ready(Err(broken(e))),
                None => this.ended = true,
            }
        }
    }
}

impl<S: AsyncRead + AsyncWrite + Unpin> AsyncWrite for WsIo<S> {
    fn poll_write(
        self: Pin<&mut Self>,
        cx: &mut Context<'_>,
        data: &[u8],
    ) -> Poll<io::Result<usize>> {
        let this = self.get_mut();
        ready!(Pin::new(&mut this.ws).poll_ready(cx)).map_err(broken)?;
        let n = data.len().min(MAX_MESSAGE);
        Pin::new(&mut this.ws)
            .start_send(Message::Binary(Bytes::copy_from_slice(&data[..n])))
            .map_err(broken)?;
        Poll::Ready(Ok(n))
    }

    fn poll_flush(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<io::Result<()>> {
        Pin::new(&mut self.get_mut().ws)
            .poll_flush(cx)
            .map_err(broken)
    }

    fn poll_shutdown(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<io::Result<()>> {
        Pin::new(&mut self.get_mut().ws)
            .poll_close(cx)
            .map_err(broken)
    }
}
