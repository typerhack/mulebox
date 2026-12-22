//! The home's control connection to the relay (protocol `mulebox-relay-1`): held only while away
//! mode is on and a relay is set, dialed again after a drop with a growing wait (1 s to 60 s, with
//! jitter), pinged every 20 s and taken as gone after 60 s of silence. It lists the trusted
//! devices' token hashes, again whenever they change, so a revoked device's token is listed out
//! (the relay then closes its pairs) within `BYE_GRACE`: its sessions end at once here (session.rs),
//! and their `Bye` saying why gets to the device first, rather than a connection cut with no word.
//! It answers each device the relay announces with an
//! accept connection (session.rs) or a refusal.

use std::sync::Arc;
use std::time::{Duration, Instant};

use futures_util::{SinkExt as _, StreamExt as _};
use mulebox_relay::wire::{self, DeviceToken, FromHome, ToHome};
use mulebox_remote::dial::{self, DialError, Ws};
use mulebox_remote::{HEARTBEAT, SILENCE};
use tokio_tungstenite::tungstenite::Message;

use super::registry::Count;
use super::{Shared, accept, log};
use crate::relay_link::RelayConfig;

const HELLO_WAIT: Duration = Duration::from_secs(10);
const MAX_WAIT: Duration = Duration::from_secs(60);
/// How long a token taken off the list waits before the relay hears of it.
const BYE_GRACE: Duration = Duration::from_secs(1);

/// Holds the connection for as long as the service runs.
pub async fn run(shared: Arc<Shared>) {
    let mut snapshot = shared.snapshot.clone();
    let mut wait = Duration::from_secs(1);
    loop {
        let snap = snapshot.borrow_and_update().clone();
        let Some(relay) = snap.relay.clone().filter(|_| snap.dial()) else {
            shared.set_link(|l| l.connected_since = None);
            if snapshot.changed().await.is_err() {
                return;
            }
            continue;
        };
        let why = match dial::parse(&relay.url) {
            Err(e) => e.to_string(),
            Ok(target) => match dial::dial(&target, &relay.home_token, None).await {
                Err(DialError::Status(404)) => {
                    "the relay does not know this home's token (404)".to_owned()
                }
                Err(e) => e.to_string(),
                Ok(ws) => {
                    let why = hold(&shared, ws, &target, &relay, &mut wait).await;
                    shared.set_link(|l| l.connected_since = None);
                    why
                }
            },
        };
        log::say(&format!("the relay's connection: {why}"));
        shared.set_link(|l| l.last_error = Some(why));
        // Wait before the next try, unless the settings change meanwhile.
        let jitter = Duration::from_millis(u64::from(random_byte()) * 4);
        tokio::select! {
            () = tokio::time::sleep(wait + jitter) => {}
            r = snapshot.changed() => if r.is_err() { return },
        }
        wait = (wait * 2).min(MAX_WAIT);
    }
}

fn random_byte() -> u8 {
    let mut b = [0u8; 1];
    let _ = aws_lc_rs::rand::fill(&mut b);
    b[0]
}

async fn hold(
    shared: &Arc<Shared>,
    ws: Ws,
    target: &dial::Target,
    relay: &RelayConfig,
    wait: &mut Duration,
) -> String {
    let (mut tx, mut rx) = ws.split();
    match tokio::time::timeout(HELLO_WAIT, rx.next()).await {
        Ok(Some(Ok(Message::Text(text)))) => match serde_json::from_str::<ToHome>(&text) {
            Ok(ToHome::Hello { proto, .. }) if proto == wire::VERSION => {}
            Ok(ToHome::Hello { proto, .. }) => {
                return format!("the relay speaks mulebox-relay-{proto}, this gateway 1");
            }
            _ => return "the relay's first message was not its hello".to_owned(),
        },
        _ => return "no hello from the relay".to_owned(),
    }
    *wait = Duration::from_secs(1);
    let now = shared.now();
    shared.set_link(|l| {
        l.connected_since = Some(now);
        l.last_error = None;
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
            return if snap.away_on || snap.nodes_on {
                "the relay's settings changed".to_owned()
            } else {
                "away mode and the nodes' switch are off".to_owned()
            };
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
                return "the connection broke".to_owned();
            }
            shared.set_link(|l| l.listed = count);
            listed = Some(tokens);
        }
        tokio::select! {
            got = rx.next() => {
                heard = Instant::now();
                match got {
                    Some(Ok(Message::Text(text))) => {
                        if let Ok(ToHome::Incoming { id, device, from }) = serde_json::from_str(&text)
                            && let Some(refuse) = incoming(shared, target, relay, id, device, from)
                        {
                            let line = serde_json::to_string(&refuse).unwrap_or_default();
                            let _ = tx.send(Message::text(line)).await;
                        }
                    }
                    Some(Ok(Message::Close(frame))) => {
                        let code = frame.map_or(0, |f| u16::from(f.code));
                        return format!("the relay closed it ({code})");
                    }
                    Some(Ok(_)) => {}
                    Some(Err(e)) => return format!("broken: {e}"),
                    None => return "the relay closed it".to_owned(),
                }
            }
            r = snapshot.changed() => if r.is_err() { return "the service stops".to_owned() },
            _ = ping.tick() => {
                if heard.elapsed() > SILENCE {
                    return format!("nothing heard for {} s", SILENCE.as_secs());
                }
                if tx.send(Message::Ping(Vec::new().into())).await.is_err() {
                    return "the connection broke".to_owned();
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
