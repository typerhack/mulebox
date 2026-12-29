//! The start of the home's line to the relay: the relay's hello, until when it runs, and what a line that
//! did not come about means, in words that do not say more than is known. Used by the service
//! (control.rs) and by the probe (trial.rs).

use std::path::Path;
use std::time::Duration;

use futures_util::StreamExt as _;
use mulebox_relay::wire::{self, ToHome};
use mulebox_remote::dial::{DialError, Ws};
use serde_json::{Value, json};
use tokio_tungstenite::tungstenite::Message;

use crate::Now;
use crate::relay_link::RelayConfig;
use crate::relays::{Relay, file};
use crate::store::{peek_json, write_whole};

const HELLO_WAIT: Duration = Duration::from_secs(10);
/// Beside a relay's own file: that it took this home's token once, by when that was set.
pub const WORKED: &str = "relay-worked.json";
/// The kinds of a lost line that something is made of: the relay's 404, and another gateway in its place.
pub const OFF: &str = "off";
pub const REPLACED: &str = "replaced";

/// When the relay stops by itself, as far as it says.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Ends {
    /// A relay on version 1 of the protocol does not say.
    #[default]
    Unknown,
    Never,
    At(Now),
}

impl Ends {
    #[must_use]
    pub fn of(until: Option<Now>) -> Self {
        until.map_or(Self::Never, Self::At)
    }

    /// `relay_until` and, as nothing there may mean two things, `relay_says`.
    pub fn tell(self, into: &mut Value) {
        into["relay_until"] = match self {
            Self::At(at) => json!(at),
            Self::Unknown | Self::Never => Value::Null,
        };
        into["relay_says"] = (self != Self::Unknown).into();
    }
}

/// Why there is no line: its kind, for programs, and the words.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Lost {
    pub kind: &'static str,
    pub why: String,
}

impl Lost {
    pub fn new(kind: &'static str, why: impl Into<String>) -> Self {
        Self {
            kind,
            why: why.into(),
        }
    }
}

/// What a dial that failed means. A stopped relay and a token it does not know both answer 404, on
/// purpose, so they cannot be told apart: which is likelier depends on whether the token `worked`.
#[must_use]
pub fn lost(e: &DialError, worked: bool) -> Lost {
    match e {
        DialError::Status(404) if worked => {
            Lost::new(OFF, "the relay is off, or no longer knows this node")
        }
        DialError::Status(404) => Lost::new(
            OFF,
            "the relay does not know this node's home token, or it is off",
        ),
        e => Lost::new("unreachable", e.to_string()),
    }
}

/// Reads the relay's hello, spoken in `version`.
///
/// # Errors
/// Anything else than a hello of that version, or nothing.
pub async fn take(ws: &mut Ws, version: u32) -> Result<Ends, Lost> {
    let odd = |why: String| Lost::new("protocol", why);
    let Ok(Some(Ok(Message::Text(text)))) = tokio::time::timeout(HELLO_WAIT, ws.next()).await
    else {
        return Err(odd("no hello from the relay".into()));
    };
    match serde_json::from_str::<ToHome>(&text) {
        Ok(ToHome::Hello { proto, until, .. }) if proto == version => {
            Ok(if version == wire::VERSION_2 {
                Ends::of(until)
            } else {
                Ends::Unknown
            })
        }
        Ok(ToHome::Hello { proto, .. }) => Err(odd(format!(
            "the relay speaks mulebox-relay-{proto}, where {version} was agreed"
        ))),
        _ => Err(odd("the relay's first message was not its hello".into())),
    }
}

/// Whether `relay` took this token before.
#[must_use]
pub fn worked(dir: &Path, relay: &Relay) -> bool {
    let RelayConfig { url, set_at, .. } = &relay.config;
    peek_json::<Value>(dir, &file(&relay.id, WORKED))
        .ok()
        .flatten()
        .is_some_and(|had| had["set_at"] == *set_at && had["url"] == url.as_str())
}

/// Keeps that `relay` took this token; the service alone writes it.
pub fn note(dir: &Path, relay: &Relay, now: Now) {
    let had = json!({"url": relay.config.url, "set_at": relay.config.set_at, "at": now});
    let _ = write_whole(dir, &file(&relay.id, WORKED), &had.to_string());
}

#[cfg(test)]
mod tests {
    use super::{DialError, Ends, OFF, lost};

    #[test]
    fn a_404_says_both_and_the_likelier_first() {
        let known = lost(&DialError::Status(404), true);
        assert_eq!(known.kind, OFF);
        assert!(known.why.starts_with("the relay is off, or"));
        assert!(
            lost(&DialError::Status(404), false)
                .why
                .ends_with("or it is off")
        );
        assert_ne!(lost(&DialError::Status(429), true).kind, OFF);
    }

    #[test]
    fn no_end_and_not_known_are_told_apart() {
        let told = |ends: Ends| {
            let mut said = serde_json::json!({});
            ends.tell(&mut said);
            said
        };
        assert_eq!(told(Ends::Unknown)["relay_says"], false);
        assert_eq!(told(Ends::Never)["relay_says"], true);
        assert!(told(Ends::Never)["relay_until"].is_null());
        assert_eq!(told(Ends::At(7))["relay_until"], 7);
    }
}
