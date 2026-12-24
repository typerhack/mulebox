//! A relay that cheats, between the device and the real relay: it passes the WebSocket on with
//! the device's own headers, and once told to, changes a byte of every message the device sends
//! after that, or slips in one of its own. The inner TLS must refuse both. It can also go on taking
//! what the home sends while the device is gone, or be a slow line.

use std::net::SocketAddr;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicU8, Ordering};
use std::time::Duration;

use futures_util::{SinkExt as _, StreamExt as _};
use tokio::io::{AsyncRead, AsyncReadExt as _, AsyncWrite, AsyncWriteExt as _};
use tokio::net::{TcpListener, TcpStream};
use tokio_tungstenite::tungstenite::client::IntoClientRequest as _;
use tokio_tungstenite::tungstenite::handshake::server::{Request, Response};
use tokio_tungstenite::tungstenite::http::HeaderValue;
use tokio_tungstenite::tungstenite::{Bytes, Message};

pub const PASS: u8 = 0;
pub const FLIP: u8 = 1;
pub const INJECT: u8 = 2;
/// Nothing passes either way, yet all the home sends is taken, as if the device still read it.
pub const DRAIN: u8 = 3;
/// What the home sends goes on at about 400 KB/s; what the device sends passes at once.
pub const SLOW: u8 = 4;

/// A cheating relay in front of `relay`; set the returned mode to one of the above.
pub async fn start(relay: SocketAddr) -> (SocketAddr, Arc<AtomicU8>) {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let mode = Arc::new(AtomicU8::new(PASS));
    let shared = mode.clone();
    tokio::spawn(async move {
        while let Ok((stream, _)) = listener.accept().await {
            tokio::spawn(splice(stream, relay, shared.clone()));
        }
    });
    (addr, mode)
}

async fn splice(stream: TcpStream, relay: SocketAddr, mode: Arc<AtomicU8>) {
    let mut auth = String::new();
    let device = tokio_tungstenite::accept_hdr_async(stream, |req: &Request, mut res: Response| {
        req.headers()["authorization"]
            .to_str()
            .unwrap()
            .clone_into(&mut auth);
        res.headers_mut().insert(
            "sec-websocket-protocol",
            HeaderValue::from_static(mulebox_relay::wire::PROTOCOL),
        );
        Ok(res)
    })
    .await
    .unwrap();
    let mut request = format!("ws://{relay}{}", mulebox_relay::wire::PATH)
        .into_client_request()
        .unwrap();
    let headers = request.headers_mut();
    headers.insert(
        "sec-websocket-protocol",
        HeaderValue::from_static(mulebox_relay::wire::PROTOCOL),
    );
    headers.insert("authorization", HeaderValue::from_str(&auth).unwrap());
    let Ok(tcp) = TcpStream::connect(relay).await else {
        return;
    };
    let Ok((home, _)) = tokio_tungstenite::client_async(request, tcp).await else {
        return;
    };
    let (mut dev_tx, mut dev_rx) = device.split();
    let (mut home_tx, mut home_rx) = home.split();
    let up = async {
        while let Some(Ok(message)) = dev_rx.next().await {
            let message = match (mode.load(Ordering::SeqCst), message) {
                (DRAIN, _) => continue,
                (FLIP, Message::Binary(bytes)) => {
                    let mut changed = bytes.to_vec();
                    let last = changed.len() - 1;
                    changed[last] ^= 0x01;
                    Message::Binary(Bytes::from(changed))
                }
                (INJECT, message) => {
                    let forged = Message::Binary(Bytes::from(vec![23, 3, 3, 0, 32, 1, 2, 3]));
                    if home_tx.send(forged).await.is_err() {
                        return;
                    }
                    message
                }
                (_, message) => message,
            };
            if home_tx.send(message).await.is_err() {
                return;
            }
        }
    };
    let down = async {
        while let Some(Ok(message)) = home_rx.next().await {
            match mode.load(Ordering::SeqCst) {
                DRAIN => continue,
                SLOW => {
                    let micros = message.len() as u64 * 5 / 2;
                    tokio::time::sleep(Duration::from_micros(micros)).await;
                }
                _ => {}
            }
            if dev_tx.send(message).await.is_err() {
                return;
            }
        }
    };
    tokio::select! { () = up => {}, () = down => {} }
}

/// A plain line to `relay` that takes and gives nothing more, on every connection, once `stalled`.
pub async fn line(relay: SocketAddr, stalled: Arc<AtomicBool>) -> SocketAddr {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    tokio::spawn(async move {
        while let Ok((near, _)) = listener.accept().await {
            let stalled = stalled.clone();
            tokio::spawn(async move {
                let far = TcpStream::connect(relay).await.unwrap();
                let ((near_rx, near_tx), (far_rx, far_tx)) = (near.into_split(), far.into_split());
                tokio::join!(
                    carry(near_rx, far_tx, &stalled),
                    carry(far_rx, near_tx, &stalled)
                );
            });
        }
    });
    addr
}

async fn carry(
    mut from: impl AsyncRead + Unpin,
    mut to: impl AsyncWrite + Unpin,
    stalled: &AtomicBool,
) {
    let mut buf = vec![0u8; 16 * 1024];
    while let Ok(n @ 1..) = from.read(&mut buf).await {
        while stalled.load(Ordering::SeqCst) {
            tokio::time::sleep(Duration::from_millis(20)).await;
        }
        if to.write_all(&buf[..n]).await.is_err() {
            return;
        }
    }
}
