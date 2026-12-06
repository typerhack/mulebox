//! A joined pair: binary messages passed whole and in order between a device and its home, each
//! within the device token's byte budget. The relay never reads them; they are the inner TLS.

use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

use futures_util::stream::{SplitSink, SplitStream};
use futures_util::{SinkExt as _, StreamExt as _};
use tokio::sync::watch;
use tokio_tungstenite::tungstenite::protocol::CloseFrame;
use tokio_tungstenite::tungstenite::protocol::frame::coding::CloseCode;
use tokio_tungstenite::tungstenite::{Error as WsError, Message};

use crate::hub::Ws;
use crate::limits::Bucket;
use crate::wire::close;

/// How a pair ended, for the relay's log: counts and a reason, never content.
#[derive(Debug)]
pub struct Ended {
    pub up: u64,
    pub down: u64,
    pub why: String,
}

/// Why one direction stopped.
enum Stop {
    /// The sending side closed, with its code if it gave one.
    Closed(Option<u16>),
    /// A text message, or a message too big: the sender broke the protocol.
    Broke(u16),
    /// The connection itself failed.
    Lost,
    /// The receiving side could not be written to.
    Unwritable,
}

/// Moves messages both ways until one end closes, the pair is idle for `idle`, or `kill` names a
/// close code (the device's token was listed out).
pub async fn run(
    device: Ws,
    home: Ws,
    bucket: Arc<Bucket>,
    mut kill: watch::Receiver<Option<u16>>,
    idle: Duration,
) -> Ended {
    let (mut dev_tx, mut dev_rx) = device.split();
    let (mut home_tx, mut home_rx) = home.split();
    let (up, down) = (AtomicU64::new(0), AtomicU64::new(0));
    let start = Instant::now();
    let heard = AtomicU64::new(0);
    let mut check = tokio::time::interval(Duration::from_secs(1).min(idle));
    let killed = *kill.borrow();
    let (to_device, to_home, why) = if let Some(code) = killed {
        (
            Some(code),
            Some(code),
            "the device's token is not listed".to_owned(),
        )
    } else {
        tokio::select! {
            stop = pump(&mut dev_rx, &mut home_tx, &bucket, &up, &heard, start) => {
                ends(&stop, "device")
            }
            stop = pump(&mut home_rx, &mut dev_tx, &bucket, &down, &heard, start) => {
                let (to_home, to_device, why) = ends(&stop, "home");
                (to_device, to_home, why)
            }
            _ = kill.changed() => {
                let code = (*kill.borrow()).unwrap_or(close::REVOKED);
                (Some(code), Some(code), "the device's token was listed out".to_owned())
            }
            () = idle_out(&mut check, &heard, start, idle) => {
                (Some(close::IDLE), Some(close::IDLE), format!("idle for {} s", idle.as_secs()))
            }
        }
    };
    let finish = async {
        shut(&mut dev_tx, to_device).await;
        shut(&mut home_tx, to_home).await;
    };
    let _ = tokio::time::timeout(Duration::from_secs(2), finish).await;
    Ended {
        up: up.load(Ordering::Relaxed),
        down: down.load(Ordering::Relaxed),
        why,
    }
}

/// The close codes for (the side that stopped, the other side) and the reason.
fn ends(stop: &Stop, side: &str) -> (Option<u16>, Option<u16>, String) {
    match *stop {
        Stop::Closed(code) => {
            let passed = code.filter(|c| *c == 1000 || (4000..=4999).contains(c));
            (
                None,
                Some(passed.unwrap_or(close::PEER_GONE)),
                format!("closed by the {side}"),
            )
        }
        Stop::Broke(code) => (
            Some(code),
            Some(close::PEER_GONE),
            format!("the {side} broke the protocol"),
        ),
        Stop::Lost => (
            None,
            Some(close::PEER_GONE),
            format!("the {side}'s connection broke"),
        ),
        Stop::Unwritable => (
            Some(close::PEER_GONE),
            None,
            format!("the {side}'s peer could not be written to"),
        ),
    }
}

async fn pump(
    from: &mut SplitStream<Ws>,
    to: &mut SplitSink<Ws, Message>,
    bucket: &Bucket,
    count: &AtomicU64,
    heard: &AtomicU64,
    start: Instant,
) -> Stop {
    loop {
        let message = match from.next().await {
            Some(Ok(m)) => m,
            Some(Err(WsError::Capacity(_))) => return Stop::Broke(close::TOO_BIG),
            Some(Err(_)) | None => return Stop::Lost,
        };
        heard.store(millis(start), Ordering::Relaxed);
        match message {
            Message::Binary(bytes) => {
                bucket.spend(bytes.len()).await;
                count.fetch_add(bytes.len() as u64, Ordering::Relaxed);
                if to.send(Message::Binary(bytes)).await.is_err() {
                    return Stop::Unwritable;
                }
            }
            Message::Text(_) => return Stop::Broke(close::POLICY),
            Message::Close(frame) => return Stop::Closed(frame.map(|f| u16::from(f.code))),
            Message::Ping(_) | Message::Pong(_) | Message::Frame(_) => {}
        }
    }
}

async fn idle_out(
    check: &mut tokio::time::Interval,
    heard: &AtomicU64,
    start: Instant,
    idle: Duration,
) {
    loop {
        check.tick().await;
        let last = Duration::from_millis(heard.load(Ordering::Relaxed));
        if start.elapsed().saturating_sub(last) > idle {
            return;
        }
    }
}

fn millis(start: Instant) -> u64 {
    u64::try_from(start.elapsed().as_millis()).unwrap_or(u64::MAX)
}

async fn shut(tx: &mut SplitSink<Ws, Message>, code: Option<u16>) {
    if let Some(code) = code {
        let frame = CloseFrame {
            code: CloseCode::from(code),
            reason: "".into(),
        };
        let _ = tx.send(Message::Close(Some(frame))).await;
    }
    let _ = tx.close().await;
}
