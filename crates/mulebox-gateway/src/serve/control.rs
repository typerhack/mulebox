//! The home's control connection to the relay (protocol `mulebox-relay-2`, or 1 with an older
//! relay): held only while away mode is on, for a time or always, and a relay is set, dialed again after a
//! drop with a growing wait (1 s to 60 s, with jitter), each reason written to the journal once, pinged every 20 s and taken as gone after 60 s of silence. It lists the trusted
//! devices' token hashes, again whenever they change, so a revoked device's token is listed out
//! (the relay then closes its pairs) within `BYE_GRACE`: its sessions end at once here (session.rs),
//! and their `Bye` saying why gets to the device first, rather than a connection cut with no word.
//! It answers each device the relay announces with an
//! accept connection (session.rs) or a refusal.

use std::sync::Arc;
use std::time::{Duration, Instant};

use futures_util::{SinkExt as _, StreamExt as _};
use mulebox_relay::wire::{self, DeviceToken, FromHome, ToHome};
use mulebox_remote::dial::{self, Ws};
use mulebox_remote::{HEARTBEAT, SILENCE};
use tokio::sync::watch;
use tokio_tungstenite::tungstenite::Message;

use super::hello::{self, Ends, Lost};
use super::registry::Count;
use super::state::Snapshot;
use super::{Link, Shared, accept, log};
use crate::relay_link::RelayConfig;

const FIRST_WAIT: Duration = Duration::from_secs(1);
const MAX_WAIT: Duration = Duration::from_secs(60);
/// How long a token taken off the list waits before the relay hears of it.
const BYE_GRACE: Duration = Duration::from_secs(1);

/// Holds the connection for as long as the service runs.
pub async fn run(shared: Arc<Shared>) {
    let mut snapshot = shared.snapshot.clone();
    let mut wait = FIRST_WAIT;
    let mut said: Option<String> = None; // the reason last written to the journal
    loop {
        let snap = snapshot.borrow_and_update().clone();
        let Some(relay) = snap.relay.clone().filter(|_| snap.dial()) else {
            shared.set_link(|l| *l = Link::default());
            (wait, said) = (FIRST_WAIT, None);
            if snapshot.changed().await.is_err() {
                return;
            }
            continue;
        };
        let (lost, held) = match once(&shared, &relay).await {
            (Ok(why), _) => {
                log::say(&format!("the relay's connection ended: {why}"));
                (wait, said) = (FIRST_WAIT, None);
                if snapshot.has_changed().is_err() {
                    return;
                }
                continue; // the snapshot changed: read again at the top
            }
            (Err(lost), held) => (lost, held),
        };
        if held {
            wait = FIRST_WAIT;
        }
        if held || said.as_ref() != Some(&lost.why) {
            log::say(&format!("the relay's connection: {}", lost.why));
        }
        let now = shared.now();
        shared.set_link(|l| {
            *l = Link {
                last_error: Some(lost.why.clone()),
                last_error_kind: Some(lost.kind),
                last_error_at: Some(now),
                relay_set_at: Some(relay.set_at),
                ..Link::default()
            }
        });
        // Another gateway with this token took the place: a quick try would only take it back.
        let pause = if lost.kind == hello::REPLACED {
            MAX_WAIT
        } else {
            wait
        };
        said = Some(lost.why);
        match pause_until(&mut snapshot, &snap, pause).await {
            Pause::Over => wait = (wait * 2).min(MAX_WAIT),
            Pause::Changed => wait = FIRST_WAIT,
            Pause::Stops => return,
        }
    }
}

enum Pause {
    Over,
    /// The owner said something about the lock or the relay: tried again at once.
    Changed,
    Stops,
}

/// Waits before the next try, unless the relay or a switch changes meanwhile. Any other change of the
/// store, such as a device marked used, does not shorten it.
async fn pause_until(
    snapshot: &mut watch::Receiver<Arc<Snapshot>>,
    was: &Snapshot,
    pause: Duration,
) -> Pause {
    let jitter = Duration::from_millis(u64::from(random_byte()) * 4);
    let mut over = std::pin::pin!(tokio::time::sleep(pause + jitter));
    loop {
        tokio::select! {
            () = &mut over => return Pause::Over,
            r = snapshot.changed() => {
                if r.is_err() {
                    return Pause::Stops;
                }
                let now = snapshot.borrow_and_update().clone();
                if now.dial() != was.dial()
                    || now.relay != was.relay
                    || now.nodes_on != was.nodes_on
                    || now.away != was.away
                    || now.always != was.always
                {
                    return Pause::Changed;
                }
            }
        }
    }
}

/// One line to `relay`, to its end: why the owner's settings ended it, or how it was lost, and
/// whether it stood.
async fn once(shared: &Arc<Shared>, relay: &RelayConfig) -> (Result<String, Lost>, bool) {
    let target = match dial::parse(&relay.url) {
        Ok(target) => target,
        Err(e) => return (Err(Lost::new("address", e.to_string())), false),
    };
    let (mut ws, version) = match dial::dial_home(&target, &relay.home_token).await {
        Ok(line) => line,
        Err(e) => {
            let worked = hello::worked(&shared.dir, relay);
            return (Err(hello::lost(&e, worked)), false);
        }
    };
    match hello::take(&mut ws, version).await {
        Ok(ends) => (hold(shared, ws, &target, relay, ends).await, true),
        Err(lost) => (Err(lost), false),
    }
}

fn random_byte() -> u8 {
    let mut b = [0u8; 1];
    let _ = aws_lc_rs::rand::fill(&mut b);
    b[0]
}

fn broken(why: impl Into<String>) -> Lost {
    Lost::new("lost", why)
}

/// Holds the line until the owner's settings end it (`Ok`) or it is lost.
async fn hold(
    shared: &Arc<Shared>,
    ws: Ws,
    target: &dial::Target,
    relay: &RelayConfig,
    ends: Ends,
) -> Result<String, Lost> {
    let (mut tx, mut rx) = ws.split();
    let now = shared.now();
    hello::note(&shared.dir, relay, now);
    shared.set_link(|l| {
        *l = Link {
            connected_since: Some(now),
            relay_set_at: Some(relay.set_at),
            ends,
            ..Link::default()
        }
    });
    log::say(&format!("connected to the relay {}", target.host));
    let mut snapshot = shared.snapshot.clone();
    let mut listed: Option<Vec<DeviceToken>> = None;
    let mut ping = tokio::time::interval(HEARTBEAT);
    let mut heard = Instant::now();
    loop {
        let snap = snapshot.borrow_and_update().clone();
        if !snap.dial() || snap.relay.as_ref() != Some(relay) {
            let _ = tx.send(Message::Close(None)).await;
            return Ok(if snap.away_on || snap.nodes_on {
                "the relay's settings changed".to_owned()
            } else {
                "away mode and the nodes' switch are off".to_owned()
            });
        }
        let tokens = snap.tokens();
        if listed.as_ref() != Some(&tokens) {
            if listed
                .as_ref()
                .is_some_and(|l| l.iter().any(|t| !tokens.contains(t)))
            {
                tokio::time::sleep(BYE_GRACE).await; // the sessions' Bye first (module docs)
            }
            let count = tokens.len();
            let text = serde_json::to_string(&FromHome::Devices {
                tokens: tokens.clone(),
            })
            .unwrap_or_default();
            if tx.send(Message::text(text)).await.is_err() {
                return Err(broken("the connection broke"));
            }
            shared.set_link(|l| l.listed = count);
            listed = Some(tokens);
        }
        tokio::select! {
            got = rx.next() => {
                heard = Instant::now();
                match got {
                    Some(Ok(Message::Text(text))) => {
                        let refuse = match serde_json::from_str(&text) {
                            Ok(ToHome::Incoming { id, device, from }) => {
                                incoming(shared, target, relay, id, device, from)
                            }
                            Ok(ToHome::Until { until }) => {
                                shared.set_link(|l| l.ends = Ends::of(until));
                                None
                            }
                            _ => None, // of a later version: passed over
                        };
                        if let Some(refuse) = refuse {
                            let line = serde_json::to_string(&refuse).unwrap_or_default();
                            let _ = tx.send(Message::text(line)).await;
                        }
                    }
                    Some(Ok(Message::Close(frame))) => {
                        let code = frame.map_or(0, |f| u16::from(f.code));
                        return Err(if code == wire::close::REPLACED {
                            Lost::new(hello::REPLACED, "another gateway uses this home token")
                        } else {
                            broken(format!("the relay closed it ({code})"))
                        });
                    }
                    Some(Ok(_)) => {}
                    Some(Err(e)) => return Err(broken(format!("broken: {e}"))),
                    None => return Err(broken("the relay closed it")),
                }
            }
            r = snapshot.changed() => if r.is_err() { return Ok("the service stops".to_owned()) },
            _ = ping.tick() => {
                if heard.elapsed() > SILENCE {
                    let quiet = format!("nothing heard for {} s", SILENCE.as_secs());
                    return Err(broken(quiet));
                }
                if tx.send(Message::Ping(Vec::new().into())).await.is_err() {
                    return Err(broken("the connection broke"));
                }
            }
        }
    }
}

/// A device waits at the relay: its accept connection is opened, unless the device holds all the
/// sessions it may (then the refusal to send).
fn incoming(
    shared: &Arc<Shared>,
    target: &dial::Target,
    relay: &RelayConfig,
    id: String,
    device: String,
    from: String,
) -> Option<FromHome> {
    let limit = shared.snapshot.borrow().limits.sessions;
    let Some(held) = shared
        .registry
        .take(Count::Session, &device, limit, shared.now())
    else {
        log::say(&format!(
            "{device} holds all its sessions: refused one more"
        ));
        return Some(FromHome::Refuse { id });
    };
    let (shared, target, token) = (shared.clone(), target.clone(), relay.home_token.clone());
    tokio::spawn(async move {
        accept::accept(shared, target, token, id, device, from, held).await;
    });
    None
}
