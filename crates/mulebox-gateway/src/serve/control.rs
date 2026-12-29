//! The home's control connection to one relay (protocol `mulebox-relay-2`, or 1 with an older
//! relay): held only while its lock is open, for a time or always, or the nodes' switch needs it, dialed again after a
//! drop with a growing wait (1 s to 60 s, with jitter), each reason written to the journal once, pinged every 20 s and taken as gone after 60 s of silence. It lists the token hashes of the trusted
//! devices that use this relay, and no other's, again whenever they change, so a revoked device's token is listed out
//! (the relay then closes its pairs) within `BYE_GRACE`: its sessions end at once here (session.rs),
//! and their `Bye` saying why gets to the device first, rather than a connection cut with no word.
//! It answers each device the relay announces with an accept connection (accept.rs) or a refusal.
//!
//! A relay is trusted with nothing here: what it announces is looked up, counted against itself until a
//! certificate says whose it is, and what it says of its end is taken a few times a minute at most.

use std::sync::Arc;
use std::time::{Duration, Instant};

use futures_util::{SinkExt as _, StreamExt as _};
use mulebox_relay::wire::{self, DeviceToken, FromHome, ToHome};
use mulebox_remote::dial::{self, Ws};
use mulebox_remote::{HEARTBEAT, SILENCE};
use tokio::sync::watch;
use tokio_tungstenite::tungstenite::Message;

use super::accept::Waiting;
use super::hello::{self, Ends, Lost};
use super::lines::Link;
use super::registry::{Count, MAX_PENDING};
use super::state::Snapshot;
use super::until::{UNTIL_EVERY, Until};
use super::{Shared, accept, flood, log};
use crate::decoy;
use crate::relays::Relay;

const FIRST_WAIT: Duration = Duration::from_secs(1);
const MAX_WAIT: Duration = Duration::from_secs(60);
/// How long a token taken off the list waits before the relay hears of it.
const BYE_GRACE: Duration = Duration::from_secs(1);

/// The journal's lines name the relay once there are several.
fn say(shared: &Shared, relay: &Relay, what: &str) {
    if shared.snapshot.borrow().relays.len() > 1 {
        log::say(&format!("{}: {what}", relay.name()));
    } else {
        log::say(what);
    }
}

/// Holds the line to the relay `id` until that is removed or the service stops.
pub async fn run(shared: Arc<Shared>, id: String) {
    let mut snapshot = shared.snapshot.clone();
    let mut wait = FIRST_WAIT;
    let mut said: Option<String> = None; // the reason last written to the journal
    loop {
        let snap = snapshot.borrow_and_update().clone();
        let Some(relay) = snap.relay(&id).cloned() else {
            shared.set_link(&id, |l| *l = Link::default());
            if snap.broken.is_some() && snapshot.changed().await.is_ok() {
                continue; // a store that does not read now removes nothing
            }
            return;
        };
        if !snap.dial(&id) {
            shared.set_link(&id, |l| *l = Link::default());
            (wait, said) = (FIRST_WAIT, None);
            if snapshot.changed().await.is_err() {
                return;
            }
            continue;
        }
        let (lost, held) = match once(&shared, &relay).await {
            (Ok(why), _) => {
                say(
                    &shared,
                    &relay,
                    &format!("the relay's connection ended: {why}"),
                );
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
            say(
                &shared,
                &relay,
                &format!("the relay's connection: {}", lost.why),
            );
        }
        let now = shared.now();
        shared.set_link(&id, |l| {
            *l = Link {
                last_error: Some(lost.why.clone()),
                last_error_kind: Some(lost.kind),
                last_error_at: Some(now),
                relay_set_at: Some(relay.config.set_at),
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
        match pause_until(&mut snapshot, &snap, &id, pause).await {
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
    id: &str,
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
                if now.dial(id) != was.dial(id)
                    || now.relay(id) != was.relay(id)
                    || now.nodes_on != was.nodes_on
                {
                    return Pause::Changed;
                }
            }
        }
    }
}

/// One line to `relay`, to its end: why the owner's settings ended it, or how it was lost, and
/// whether it stood.
async fn once(shared: &Arc<Shared>, relay: &Relay) -> (Result<String, Lost>, bool) {
    let target = match dial::parse(&relay.config.url) {
        Ok(target) => target,
        Err(e) => return (Err(Lost::new("address", e.to_string())), false),
    };
    let (mut ws, version) = match dial::dial_home(&target, &relay.config.home_token).await {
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
    relay: &Relay,
    ends: Ends,
) -> Result<String, Lost> {
    let (mut tx, mut rx) = ws.split();
    let now = shared.now();
    hello::note(&shared.dir, relay, now);
    shared.set_link(&relay.id, |l| {
        *l = Link {
            connected_since: Some(now),
            relay_set_at: Some(relay.config.set_at),
            ends,
            ..Link::default()
        }
    });
    log::say(&format!("connected to the relay {}", target.host));
    let mut until = Until::new(ends, UNTIL_EVERY);
    let mut snapshot = shared.snapshot.clone();
    let mut listed: Option<Vec<DeviceToken>> = None;
    let mut ping = tokio::time::interval(HEARTBEAT);
    let mut heard = Instant::now();
    loop {
        let snap = snapshot.borrow_and_update().clone();
        let same = (snap.relay(&relay.id)).is_some_and(|r| r.config.same_line(&relay.config));
        if !same || !snap.dial(&relay.id) {
            let _ = tx.send(Message::Close(None)).await;
            return Ok(if same {
                "away mode and the nodes' switch are off".to_owned()
            } else {
                "the relay's settings changed".to_owned()
            });
        }
        let (tokens, decoy) = shared.decoys.listed(&snap, &relay.id);
        if listed.as_ref() != Some(&tokens) {
            if listed
                .as_ref()
                .is_some_and(|l| l.iter().any(|t| !tokens.contains(t)))
            {
                tokio::time::sleep(BYE_GRACE).await; // the sessions' Bye first (module docs)
            }
            let text = serde_json::to_string(&FromHome::Devices {
                tokens: tokens.clone(),
            })
            .unwrap_or_default();
            if tx.send(Message::text(text)).await.is_err() {
                return Err(broken("the connection broke"));
            }
            let extra = decoy.is_some();
            shared.set_link(&relay.id, |l| {
                (l.listed, l.decoy) = (tokens.len() - usize::from(extra), extra);
            });
            listed = Some(tokens);
        }
        tokio::select! {
            got = rx.next() => {
                heard = Instant::now();
                match got {
                    Some(Ok(Message::Text(text))) => {
                        let refuse = match serde_json::from_str(&text) {
                            Ok(ToHome::Incoming { id, device, from }) => {
                                incoming(shared, target, relay, Waiting { id, label: device, from })
                            }
                            Ok(ToHome::Until { until: ends }) => {
                                until.heard(Ends::of(ends));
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
                        shared.decoys.closed(&relay.id, decoy.as_ref(), code);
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
            told = until.due() => shared.set_link(&relay.id, |l| l.ends = told),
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

/// A device waits at the relay: its accept connection is opened, unless it is none that uses this relay, it
/// holds all the sessions it may, or this relay announced too many at once (then the refusal to send).
fn incoming(
    shared: &Arc<Shared>,
    target: &dial::Target,
    relay: &Relay,
    waiting: Waiting,
) -> Option<FromHome> {
    let (known, limit) = {
        let snap = shared.snapshot.borrow();
        (
            snap.known_at(&waiting.label, &relay.id),
            snap.limits.sessions,
        )
    };
    let refuse = |why: &str| {
        if let Some(count) =
            shared
                .flood
                .line(flood::Kind::Announced, &relay.id, false, Instant::now())
        {
            say(shared, relay, &flood::counted(why, count));
        }
        Some(FromHome::Refuse {
            id: waiting.id.clone(),
        })
    };
    if waiting.label == decoy::LABEL && shared.decoy_used(&relay.id, &waiting.from) {
        return Some(FromHome::Refuse { id: waiting.id }); // as any device that is turned away, with no TLS
    }
    if shared.flood.rests(&relay.id, Instant::now()) {
        return refuse("too many of its connections failed: refused for a minute");
    }
    if !known {
        return refuse("it announced a device that does not use it: refused");
    }
    if shared.registry.full(&waiting.label, limit) {
        return refuse(&format!(
            "{} holds all its sessions: refused one more",
            waiting.label
        ));
    }
    let pending = (shared.registry).take(Count::Pending, &relay.id, MAX_PENDING, shared.now());
    let Some(pending) = pending else {
        return refuse("too many devices wait at it at once: refused one more");
    };
    let (shared, target, relay) = (shared.clone(), target.clone(), relay.clone());
    tokio::spawn(async move {
        accept::accept(shared, target, relay, waiting, pending).await;
    });
    None
}
