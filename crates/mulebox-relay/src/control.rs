//! A home's control connection: the relay says hello, tells it of waiting devices, and takes its
//! list of device tokens and its refusals (wire.rs). One per home: a new one takes the place of
//! the last, which is closed (design.md, The relay, One coordinator per home).

use std::sync::Arc;
use std::time::Instant;

use futures_util::{SinkExt as _, StreamExt as _};
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::tungstenite::protocol::CloseFrame;
use tokio_tungstenite::tungstenite::protocol::frame::coding::CloseCode;

use crate::hub::{Hub, Ws};
use crate::until;
use crate::wire::{self, FromHome, ToHome, close};

/// How often a home on version 2 is told of a new end time, when there is one.
const LOOK_AGAIN: std::time::Duration = std::time::Duration::from_secs(2);

/// Runs the control connection of `home` to its end in `version`, and says how it ended.
pub async fn run(ws: Ws, hub: Arc<Hub>, home: String, from: String, version: u32) -> String {
    let (session, mut told, mut kill) = hub.go_online(&home);
    let (mut tx, mut rx) = ws.split();
    let s = &hub.settings;
    let tells = version == wire::VERSION_2;
    let mut ends = until::end(&s.state).filter(|_| tells);
    let hello = ToHome::Hello {
        proto: version,
        relay: mulebox_common::VERSION.to_owned(),
        max_message: wire::MAX_MESSAGE,
        max_devices: s.max_devices,
        ping_s: s.ping_s,
        idle_s: s.idle_s,
        accept_wait_s: s.accept_wait_s,
        from,
        until: ends,
        features: Vec::new(),
    };
    let mut heard = Instant::now();
    let mut ping = tokio::time::interval(s.ping());
    ping.tick().await;
    let mut look = tokio::time::interval(LOOK_AGAIN);
    let mut send = vec![hello];
    let (code, why) = 'run: loop {
        for message in send.drain(..) {
            let text = serde_json::to_string(&message).unwrap_or_default();
            if tx.send(Message::text(text)).await.is_err() {
                break 'run (None, "the connection broke".to_owned());
            }
        }
        tokio::select! {
            biased; // a replaced connection is told so, though its queue also ends
            _ = kill.changed() => {
                let code = *kill.borrow();
                break (code, "another control connection of the home took its place".to_owned());
            }
            message = told.recv() => match message {
                Some(m) => send.push(m),
                None => break (Some(close::GOING_AWAY), "the relay stops".to_owned()),
            },
            _ = look.tick(), if tells => {
                let now = until::end(&s.state);
                if now != ends {
                    ends = now;
                    send.push(ToHome::Until { until: now });
                }
            }
            _ = ping.tick() => {
                if heard.elapsed() > s.idle() {
                    break (Some(close::IDLE), format!("nothing heard for {} s", s.idle_s));
                }
                if tx.send(Message::Ping(Vec::new().into())).await.is_err() {
                    break (None, "the connection broke".to_owned());
                }
            }
            got = rx.next() => {
                heard = Instant::now();
                match got {
                    Some(Ok(Message::Text(text))) => {
                        if let Err((code, why)) = take(&hub, &home, session, text.as_str(), tells) {
                            break (Some(code), why);
                        }
                    }
                    Some(Ok(Message::Binary(_))) => {
                        break (Some(close::POLICY), "binary on the control connection".to_owned());
                    }
                    Some(Ok(Message::Close(_))) | None => break (None, "closed by the home".to_owned()),
                    Some(Ok(_)) => {}
                    Some(Err(e)) => break (None, format!("broken: {e}")),
                }
            }
        }
    };
    hub.go_offline(&home, session);
    if let Some(code) = code {
        let frame = CloseFrame {
            code: CloseCode::from(code),
            reason: "".into(),
        };
        let _ = tx.send(Message::Close(Some(frame))).await;
    }
    let _ = tokio::time::timeout(std::time::Duration::from_secs(2), tx.close()).await;
    why
}

fn take(
    hub: &Hub,
    home: &str,
    session: u64,
    text: &str,
    passes_over: bool,
) -> Result<(), (u16, String)> {
    if text.len() > wire::MAX_CONTROL {
        return Err((
            close::TOO_BIG,
            "a control message over its limit".to_owned(),
        ));
    }
    match serde_json::from_str::<FromHome>(text) {
        Ok(FromHome::Devices { tokens }) => hub
            .set_devices(home, session, &tokens)
            .map_err(|e| (close::POLICY, e)),
        Ok(FromHome::Refuse { id }) => {
            hub.forget_waiting(home, &id);
            Ok(())
        }
        Ok(FromHome::Unknown) if passes_over => Ok(()),
        Ok(FromHome::Unknown) => Err((
            close::POLICY,
            "a control message of a kind it does not know".to_owned(),
        )),
        Err(e) => Err((
            close::POLICY,
            format!("a control message not understood: {e}"),
        )),
    }
}
