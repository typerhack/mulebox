//! The requests about the relays and their locks (request.rs has the others, and how a request is read):
//!
//! ```text
//! {"command": "away_on", "by": "...", "seconds": 43200, "code": "123456"}   (M27.6; `mulebox away` is M27.9)
//! {"command": "always_on", "by": "...", "code": "123456"}   (until it is shut; M36.2)
//! {"command": "away_off", "by": "..."}   (both kinds; every relay's when it names none)
//! {"command": "away_status"}
//! {"command": "relay_set", "by": "...", "url": ..., "token": ..., "always": true | "seconds": ..., "code": ...}
//! {"command": "relay_add", ... as `relay_set` ..., "name": "travel"}   (another one; M36.4)
//! {"command": "relay_name", "by": "...", "name": "travel"}
//! {"command": "relay_forget", "by": "..."}
//! {"command": "relay_probe"}   (trial.rs, which takes `"wait_s": 20` of those that open a lock too)
//! {"command": "relay_decoy" | "decoy_seen", ...}   (the decoy on its VPS; decoy.rs)
//! {"command": "device_relays", "by": "...", "name": "alice-mac", "set": ["<id>", "<backup's id>"], "code": ...}
//! {"command": "relays", "fingerprint": ..., "have": ["<hash>", ...]}   (a paired device, at home; relay_uses.rs)
//! ```
//!
//! Those that open a lock take the address the owner was shown as `"url"`, and `device_relays` as `"urls"`, by id:
//! a relay that is at another now is refused before the code is looked at (`relay_link.rs`, `as_shown`).
//!
//! Each but the last two takes `"relay": "<id>"`, as `away_status` gives it; without one it is about the first
//! relay, as before there were several. Whatever opens a lock or adds a relay takes the owner's code, after all
//! else was checked; what shuts or takes away takes none.

use serde::Deserialize;
use serde_json::Value;

use crate::relays::{self, asked};
use crate::store::Store;
use crate::{Error, Now, Settings, always, away, decoy, exposure, lock, relay_link, relay_uses};

#[derive(Deserialize)]
struct Named {
    #[serde(default)]
    relay: Option<String>,
    #[serde(default)]
    name: Option<String>,
}

#[derive(Deserialize)]
struct Open {
    #[serde(default)]
    relay: Option<String>,
    /// The address it was shown with to who gives the code.
    #[serde(default)]
    url: Option<String>,
    #[serde(default)]
    seconds: Option<i64>,
    #[serde(default)]
    code: Option<String>,
}

/// A relay with the home's token, and how long the lock opens with it. Its shape is told without what
/// was sent, as one of its fields is a secret.
#[derive(Deserialize)]
struct RelayAsk {
    url: String,
    token: String,
    #[serde(default)]
    name: Option<String>,
    #[serde(default)]
    always: bool,
    #[serde(default)]
    seconds: Option<i64>,
    #[serde(default)]
    code: Option<String>,
}

#[derive(Deserialize)]
struct Through {
    through: u64,
    /// The notice's own; an older dashboard sends none.
    #[serde(default)]
    generation: Option<String>,
}

#[derive(Deserialize)]
struct Tell {
    fingerprint: String,
}

fn invalid(why: impl Into<String>) -> Error {
    Error::refused("remote.request_invalid", why)
}

fn parse<T: for<'de> Deserialize<'de>>(line: &str) -> Result<T, Error> {
    serde_json::from_str(line).map_err(|e| invalid(format!("the request: {e}")))
}

/// Answers `command` when it is one of these; None when it is another module's.
///
/// # Errors
/// The refusal to give back.
pub fn run(
    command: &str,
    store: &Store,
    line: &str,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<Option<Value>, Error> {
    let done = match command {
        "away_on" => {
            let ask = parse::<Open>(line)?;
            away::length(ask.seconds)?; // before the code, so a wrong length does not use it up
            let relay = asked(store, ask.relay.as_deref(), now)?;
            as_shown(store, &relay, ask.url.as_deref(), now)?;
            let what = "turning away mode on";
            exposure::require_code(store, ask.code.as_deref(), what, by, now, s)?;
            opened(store, &relay, false, ask.seconds, by, now, s)?
        }
        "always_on" => {
            let ask = parse::<Open>(line)?;
            let relay = asked(store, ask.relay.as_deref(), now)?;
            as_shown(store, &relay, ask.url.as_deref(), now)?;
            let what = "always connected";
            exposure::require_code(store, ask.code.as_deref(), what, by, now, s)?;
            opened(store, &relay, true, None, by, now, s)?
        }
        "away_off" => {
            let ask = parse::<Named>(line)?;
            let relay = (ask.relay.as_deref())
                .map(|id| asked(store, Some(id), now))
                .transpose()?;
            lock::shut(store, relay.as_deref(), by, now)?;
            away::status(store, now, s)?
        }
        "away_status" => away::status(store, now, s)?,
        "relay_set" | "relay_add" => with_token(store, line, command == "relay_add", by, now, s)?,
        "relay_name" => {
            let ask = parse::<Named>(line)?;
            let relay = asked(store, ask.relay.as_deref(), now)?;
            relays::rename(store, &relay, ask.name.as_deref(), by, now)?;
            away::status(store, now, s)?
        }
        "relay_forget" => {
            let ask = parse::<Named>(line)?;
            let relay = asked(store, ask.relay.as_deref(), now)?;
            if ask.relay.is_none() && relays::load(store.dir(), now)?.is_empty() {
                lock::shut(store, None, by, now)?; // what was asked holds already
            } else {
                relays::remove(store, &relay, by, now)?;
            }
            let mut said = away::status(store, now, s)?;
            said["removed"] = relay.into();
            said
        }
        "relay_decoy" => {
            let relay = asked(store, parse::<Named>(line)?.relay.as_deref(), now)?;
            // Told without what was sent, which may be a token.
            let ask = serde_json::from_str(line)
                .map_err(|_| invalid("a decoy takes its hash and a code"))?;
            decoy::give(store, &relay, &ask, by, now, s)?;
            away::status(store, now, s)?
        }
        "decoy_seen" => {
            let relay = asked(store, parse::<Named>(line)?.relay.as_deref(), now)?;
            let ask = parse::<Through>(line)?;
            decoy::mark_seen(
                store,
                &relay,
                ask.through,
                ask.generation.as_deref(),
                by,
                now,
            )?;
            away::status(store, now, s)?
        }
        "device_relays" => relay_uses::set(store, &parse::<relay_uses::Uses>(line)?, by, now, s)?,
        "relays" => {
            let have = relay_uses::held(&parse::<Value>(line)?)?;
            relay_uses::tell(store, &parse::<Tell>(line)?.fingerprint, &have, now)?
        }
        _ => return Ok(None),
    };
    Ok(Some(done))
}

fn as_shown(store: &Store, id: &str, url: Option<&str>, now: Now) -> Result<(), Error> {
    let all = relays::load(store.dir(), now)?;
    relay_link::as_shown(all.iter().find(|r| r.id == id), url)
}

/// Opens the lock of `relay`, whose code was taken: how things stand then.
fn opened(
    store: &Store,
    relay: &str,
    always: bool,
    seconds: Option<i64>,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<Value, Error> {
    let was_always = if always {
        always::on(store, relay, by, now)?;
        false
    } else {
        away::on(store, relay, seconds, by, now)?
    };
    let mut said = away::status(store, now, s)?;
    // The answer to who names no relay is the first one's; `until` here is of the one that was asked.
    lock::Lock::peek(store.dir(), relay)?.tell(&mut said, now);
    said["was_always"] = was_always.into();
    said["relay_id"] = relay.into();
    Ok(said)
}

/// Sets the first relay or adds another, and opens its lock with it, by one code; everything is checked
/// before that is used up.
fn with_token(
    store: &Store,
    line: &str,
    add: bool,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<Value, Error> {
    let ask: RelayAsk = serde_json::from_str(line)
        .map_err(|_| invalid("a relay takes an url, a token, a length and a code"))?;
    if ask.always == ask.seconds.is_some() {
        return Err(invalid("give `always` or `seconds`"));
    }
    away::length(ask.seconds)?;
    let config = if add {
        relays::to_add(store, ask.name.as_deref(), &ask.url, &ask.token, now)?
    } else {
        relay_link::to_set(store, &ask.url, &ask.token, now)?
    };
    let what = "setting the relay and turning remote access on";
    exposure::require_code(store, ask.code.as_deref(), what, by, now, s)?;
    let relay = if add {
        relays::add(store, &config, by, now)?
    } else {
        relay_link::set(store, &ask.url, &ask.token, by, now)?;
        relays::FIRST.to_owned()
    };
    opened(store, &relay, ask.always, ask.seconds, by, now, s)
}
