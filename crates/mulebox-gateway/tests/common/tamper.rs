//! A relay that cheats, between the device and the real relay: it passes the WebSocket on with
//! the device's own headers, and once told to, changes a byte of every message the device sends
//! after that, or slips in one of its own. The inner TLS must refuse both.

use std::net::SocketAddr;
use std::sync::Arc;
use std::sync::atomic::{AtomicU8, Ordering};

use futures_util::{SinkExt as _, StreamExt as _};
use tokio::net::{TcpListener, TcpStream};
use tokio_tungstenite::tungstenite::client::IntoClientRequest as _;
use tokio_tungstenite::tungstenite::handshake::server::{Request, Response};
use tokio_tungstenite::tungstenite::http::HeaderValue;
use tokio_tungstenite::tungstenite::{Bytes, Message};

pub const PASS: u8 = 0;
pub const FLIP: u8 = 1;
pub const INJECT: u8 = 2;

/// A cheating relay in front of `relay`; set the returned mode to [`FLIP`] or [`INJECT`].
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
            if dev_tx.send(message).await.is_err() {
                return;
            }
        }
    };
    tokio::select! { () = up => {}, () = down => {} }
}
