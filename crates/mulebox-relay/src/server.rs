//! The relay's listener: each connection's head read, its token checked, and then a control
//! connection, an accept or a device joined to its home (design.md, The relay's protocol).

use std::net::SocketAddr;
use std::sync::Arc;
use std::time::Instant;

use tokio::net::{TcpListener, TcpStream};
use tokio_tungstenite::WebSocketStream;
use tokio_tungstenite::tungstenite::protocol::{Role, WebSocketConfig};

use crate::http::{self, Answer};
use crate::hub::{Admission, Hub, Joined, Ws};
use crate::{control, splice, token, wire};

/// Serves connections from `listener` until `stop` ends.
pub async fn serve(listener: TcpListener, hub: Arc<Hub>, stop: impl Future<Output = ()>) {
    tokio::pin!(stop);
    loop {
        tokio::select! {
            accepted = listener.accept() => match accepted {
                Ok((stream, peer)) => {
                    tokio::spawn(handle(stream, peer, hub.clone()));
                }
                Err(e) => {
                    log(&format!("accept failed: {e}"));
                    tokio::time::sleep(std::time::Duration::from_millis(100)).await;
                }
            },
            () = &mut stop => return,
        }
    }
}

/// Prints one line of the relay's log: what connected and how it ended, never a payload, a
/// token or a whole hash.
pub fn log(line: &str) {
    eprintln!("mulebox-relay: {line}");
}

fn config() -> WebSocketConfig {
    WebSocketConfig::default()
        .max_message_size(Some(wire::MAX_MESSAGE))
        .max_frame_size(Some(wire::MAX_MESSAGE))
        .accept_unmasked_frames(false)
}

async fn upgrade(mut stream: TcpStream, key: &str, version: u32) -> Option<Ws> {
    http::switch(&mut stream, key, version).await.ok()?;
    Some(WebSocketStream::from_raw_socket(stream, Role::Server, Some(config())).await)
}

async fn handle(mut stream: TcpStream, peer: SocketAddr, hub: Arc<Hub>) {
    let _ = stream.set_nodelay(true);
    let Some(_counted) = hub.take_total() else {
        http::send(&mut stream, Answer::NotFound).await;
        return;
    };
    let head = tokio::time::timeout(hub.settings.header_timeout(), http::read_head(&mut stream));
    let Ok(Some(head)) = head.await else {
        http::send(&mut stream, Answer::NotFound).await;
        return;
    };
    let parsed = http::parse(&head);
    let addr = parsed
        .as_ref()
        .ok()
        .and_then(|u| u.real_ip)
        .unwrap_or(peer.ip())
        .to_string();
    let Ok(up) = parsed else {
        hub.fail(&addr);
        http::send(&mut stream, Answer::NotFound).await;
        return;
    };
    match hub.admit(&up, &addr) {
        Err(answer) => http::send(&mut stream, answer).await,
        Ok(Admission::Control { home, slot }) => {
            let Some(ws) = upgrade(stream, &up.key, up.version).await else {
                return;
            };
            log(&format!("home {home} connected from {addr}"));
            let why = control::run(ws, hub.clone(), home.clone(), addr.clone(), up.version).await;
            log(&format!("home {home} left: {why}"));
            drop(slot);
        }
        Ok(Admission::Accept { home, id, slot }) => {
            let Some(waiting) = hub.take_waiting(&home, &id) else {
                http::send(&mut stream, Answer::NotFound).await;
                return;
            };
            let Some(ws) = upgrade(stream, &up.key, up.version).await else {
                return;
            };
            if let Err(Joined { mut ws, .. }) = waiting.send(Joined { ws, slot }) {
                let _ = ws.close(None).await; // the device stopped waiting meanwhile
            }
        }
        Ok(Admission::Device {
            home,
            hash,
            label,
            slot,
        }) => {
            device(stream, &up, &hub, &home, &hash, &label, &addr).await;
            drop(slot);
        }
    }
}

async fn device(
    mut stream: TcpStream,
    up: &http::Upgrade,
    hub: &Arc<Hub>,
    home: &str,
    hash: &str,
    label: &str,
    addr: &str,
) {
    let Some((id, joined)) = hub.wait_for_home(home, label, addr) else {
        http::send(&mut stream, Answer::NotFound).await;
        return;
    };
    let Ok(Ok(joined)) = tokio::time::timeout(hub.settings.accept_wait(), joined).await else {
        hub.forget_waiting(home, &id);
        http::send(&mut stream, Answer::Unavailable).await;
        return;
    };
    let Some(ws) = upgrade(stream, &up.key, up.version).await else {
        return;
    };
    let started = Instant::now();
    let (number, kill) = hub.pair_started(home, hash);
    let ended = splice::run(ws, joined.ws, hub.bucket(hash), kill, hub.settings.idle()).await;
    hub.pair_ended(number);
    drop(joined.slot);
    log(&format!(
        "pair home={home} device={label} token={} from={addr} up={} down={} secs={} end: {}",
        token::short(hash),
        ended.up,
        ended.down,
        started.elapsed().as_secs(),
        ended.why
    ));
}
