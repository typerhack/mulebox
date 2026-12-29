//! A decoy on a relay's VPS (design.md, A decoy on the VPS): a device token that no device has, in a file only
//! root reads there (mulebox/relay/decoy.py). The gateway keeps its hash beside the home token and lists it to
//! that relay as it lists a device's; whoever shows the token took it from the VPS, so the owner is told.
//!
//! It is no device: it is in no table and no list, counts against no limit, and is turned away before any TLS
//! (serve/control.rs). Its use stops and locks nothing, as whoever holds the VPS could otherwise shut the owner
//! out with it. Silence proves nothing.
//!
//! ```text
//! {"command": "relay_decoy", "by": "...", "relay": "<id>", "decoy": "<hash>", "code": ...}   (a code to replace one)
//! {"command": "decoy_seen", "by": "...", "relay": "<id>", "through": 12}   (no code; a later use is told again)
//! ```
//!
//! Its uses are the service's to write (`decoy-used.json`), what was seen of them the requests'
//! (`decoy-seen.json`), so neither overwrites the other. Both name the hash: another decoy begins anew.

use std::path::Path;

use mulebox_relay::token;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::relays::{self, Relay, file};
use crate::store::{Store, peek_json, write_whole};
use crate::{Error, Now, Settings, exposure, relay_link};

/// What the relay is told it is called. No device can be: a device's name never begins with a dot.
pub const LABEL: &str = ".backup";
pub const USED: &str = "decoy-used.json";
pub const SEEN: &str = "decoy-seen.json";

/// How often the token was shown, as the service counts it.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Used {
    pub hash: String,
    pub count: u64,
    /// The first time since the owner last saw it, and the last.
    pub first: Now,
    pub last: Now,
    /// The address the last one came from, as the relay says.
    pub from: Option<String>,
}

#[derive(Serialize, Deserialize)]
struct Seen {
    hash: String,
    through: u64,
}

/// The one line `mulebox relay home add` gives, taken apart: the home's token, and the decoy's hash after
/// another `_` where the relay has one.
#[must_use]
pub fn split(line: &str) -> (&str, Option<&str>) {
    match line.rsplit_once('_') {
        Some((home, hash)) if home.contains('_') && token::is_hash(hash) => (home, Some(hash)),
        _ => (line, None),
    }
}

/// The uses of the decoy `hash` of the relay `id`; none for a file that does not read, as an alarm must
/// never keep the rest from being shown.
#[must_use]
pub fn used(dir: &Path, id: &str, hash: &str) -> Option<Used> {
    let had: Option<Used> = peek_json(dir, &file(id, USED)).ok().flatten();
    had.filter(|used| used.hash == hash)
}

/// Up to which use the owner has seen them.
#[must_use]
pub fn seen(dir: &Path, id: &str, hash: &str) -> u64 {
    let had: Option<Seen> = peek_json(dir, &file(id, SEEN)).ok().flatten();
    had.filter(|seen| seen.hash == hash)
        .map_or(0, |seen| seen.through)
}

/// Keeps the uses of the relay `id`; the service alone does.
///
/// # Errors
/// A file that cannot be written.
pub fn keep(dir: &Path, id: &str, used: &Used) -> Result<(), Error> {
    let text = serde_json::to_string(used).map_err(|e| Error::Store(e.to_string()))?;
    write_whole(dir, &file(id, USED), &text)
}

/// What the owner's page reads of it: null without one; else whether the relay took it (`service`: its line,
/// as the service last wrote it), and the uses nobody has seen yet. Never the hash.
#[must_use]
pub fn shown(dir: &Path, relay: &Relay, service: Option<&Value>) -> Value {
    let Some(hash) = &relay.config.decoy else {
        return Value::Null;
    };
    let through = seen(dir, &relay.id, hash);
    let new = used(dir, &relay.id, hash)
        .filter(|used| used.count > through)
        .map(|used| {
            json!({"count": used.count - through, "through": used.count, "first": used.first,
                   "last": used.last, "from": used.from})
        });
    json!({"listed": service.map(|line| &line["decoy_listed"]), "used": new})
}

#[derive(Deserialize)]
pub struct Give {
    decoy: String,
    #[serde(default)]
    code: Option<String>,
}

/// Keeps the decoy of the relay `id`, with the owner's code where it takes another's place, which would
/// silence that one.
///
/// # Errors
/// What is no hash, or another relay's (`remote.request_invalid`); the code's refusals.
pub fn give(
    store: &Store,
    id: &str,
    ask: &Give,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<(), Error> {
    let Some(before) = checked(store, id, &ask.decoy, now)? else {
        return Ok(());
    };
    if before.config.decoy.is_some() {
        let what = "replacing a relay's decoy";
        exposure::require_code(store, ask.code.as_deref(), what, by, now, s)?;
    }
    set(store, &before, &ask.decoy, by, now)
}

/// The relay `id` whose decoy `given` is to be; None when it is already.
///
/// # Errors
/// As [`give`], but for the code. What was given is never said back, as it may be a token.
pub fn checked(store: &Store, id: &str, given: &str, now: Now) -> Result<Option<Relay>, Error> {
    let invalid = |why: String| Error::refused("remote.request_invalid", why);
    let hash = given.trim();
    if !token::is_hash(hash) {
        return Err(invalid(
            "that is not a decoy's hash (64 hex digits, as `mulebox relay install` shows it on the VPS)"
                .into(),
        ));
    }
    let relay = relays::one(store.dir(), id, now)?;
    if relay.config.decoy.as_deref() == Some(hash) {
        return Ok(None);
    }
    let mut config = relay.config.clone();
    config.decoy = Some(hash.to_owned());
    relays::own_alone(&config, Some(id), &relays::load(store.dir(), now)?)?;
    Ok(Some(relay))
}

/// Writes it, checked before ([`checked`]).
///
/// # Errors
/// A store that cannot be written.
pub fn set(store: &Store, relay: &Relay, hash: &str, by: &str, now: Now) -> Result<(), Error> {
    let mut record = Record::new(now, "decoy_set");
    record.by = Some(by);
    record.relay = Some(&relay.id);
    audit::write(store, &record)?;
    let mut config = relay.config.clone();
    config.decoy = Some(hash.trim().to_owned());
    store.write_json(&file(&relay.id, relay_link::FILE), &config)
}

/// Puts the notice away: the uses up to `through` were seen.
///
/// # Errors
/// `remote.relay_unset`, or a store that cannot be written.
pub fn mark_seen(store: &Store, id: &str, through: u64, by: &str, now: Now) -> Result<(), Error> {
    let relay = relays::one(store.dir(), id, now)?;
    let Some(hash) = relay.config.decoy else {
        return Ok(());
    };
    // Never past what there was: a use to come is not seen.
    let through = through.min(used(store.dir(), id, &hash).map_or(0, |used| used.count));
    if through <= seen(store.dir(), id, &hash) {
        return Ok(());
    }
    let mut record = Record::new(now, "decoy_seen");
    record.by = Some(by);
    record.relay = Some(id);
    audit::write(store, &record)?;
    store.write_json(&file(id, SEEN), &Seen { hash, through })
}

#[cfg(test)]
mod tests {
    use super::{LABEL, split};
    use crate::devices::valid_name;

    #[test]
    fn one_line_holds_both_and_anything_else_is_left_whole() {
        let (home, hash) = (format!("mbh1_{}", "a".repeat(64)), "b".repeat(64));
        assert_eq!(
            split(&format!("{home}_{hash}")),
            (home.as_str(), Some(hash.as_str()))
        );
        for line in [
            home.clone(),
            format!("{home}_"),
            format!("{home}_{}", "B".repeat(64)),
        ] {
            assert_eq!(split(&line), (line.as_str(), None));
        }
    }

    #[test]
    fn no_device_can_have_its_name() {
        assert!(!valid_name(LABEL));
        assert!(mulebox_relay::token::is_label(LABEL));
    }
}
