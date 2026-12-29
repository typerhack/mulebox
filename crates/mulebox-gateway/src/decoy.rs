//! A decoy on a relay's VPS (design.md, A decoy on the VPS): a device token that no device has, in a file only
//! root reads there (mulebox/relay/decoy.py). The gateway keeps its hash beside the home token and lists it to
//! that relay as it lists a device's; whoever shows the token most likely took it from the VPS, so the owner is told.
//!
//! It is no device: it is in no table and no list, counts against no limit, and is turned away before any TLS
//! (serve/control.rs). Its use stops and locks nothing, as whoever holds the VPS could otherwise shut the owner
//! out with it. Silence proves nothing.
//!
//! ```text
//! {"command": "relay_decoy", "by": "...", "relay": "<id>", "decoy": "<hash>", "code": ...}   (always a code)
//! {"command": "decoy_seen", "by": "...", "relay": "<id>", "through": 12, "generation": "..."}   (no code; told again when used)
//! ```
//!
//! Its uses are the service's to write (`decoy-used.json`), what was seen of them the requests'
//! (`decoy-seen.json`), so neither overwrites the other. Both name the hash: another decoy begins anew. The one
//! that knows of more counts (`used`), as either may be put back from a backup, or begin anew, without the other.
//!
//! The service also keeps that a relay is watched (`decoy-watched.json`), which no older gateway writes or
//! removes: a hash that went without a word, as with a home token given alone, is then told (`lost`).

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
pub const WATCHED: &str = "decoy-watched.json";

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
    /// When the last of them was.
    #[serde(default)]
    last: Now,
}

/// The relay at `url` has a decoy.
#[derive(PartialEq, Eq, Serialize, Deserialize)]
struct Watched {
    url: String,
}

/// Gives each decoy that has none its id (`RelayConfig::decoy_id`), as the service starts: one that was set before
/// there were ids. A relay whose file cannot be written goes on without, and its notice stays.
///
/// # Errors
/// A store that does not read.
pub fn identify(store: &Store, now: Now) -> Result<(), Error> {
    for relay in relays::load(store.dir(), now)? {
        let mut config = relay.config;
        if relay.broken.is_none() && config.decoy.is_some() && config.decoy_id.is_none() {
            config.decoy_id = Some(relays::new_id()?);
            let _ = store.write_json(&file(&relay.id, relay_link::FILE), &config);
        }
    }
    Ok(())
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

/// The uses of the decoy `hash` of the relay `id`, never fewer than were seen, or the next ones would pass for
/// seen; none for a file that does not read, as an alarm must never keep the rest from being shown.
#[must_use]
pub fn used(dir: &Path, id: &str, hash: &str) -> Option<Used> {
    let had: Option<Used> = peek_json(dir, &file(id, USED)).ok().flatten();
    let had = had.filter(|used| used.hash == hash);
    let Some(seen) = was_seen(dir, id, hash) else {
        return had;
    };
    let mut used = had.unwrap_or_else(|| Used {
        hash: seen.hash,
        ..Used::default()
    });
    used.count = used.count.max(seen.through);
    used.last = used.last.max(seen.last);
    Some(used)
}

fn was_seen(dir: &Path, id: &str, hash: &str) -> Option<Seen> {
    let had: Option<Seen> = peek_json(dir, &file(id, SEEN)).ok().flatten();
    had.filter(|seen| seen.hash == hash)
}

/// Up to which use the owner has seen them.
#[must_use]
pub fn seen(dir: &Path, id: &str, hash: &str) -> u64 {
    was_seen(dir, id, hash).map_or(0, |seen| seen.through)
}

/// Keeps that `relay` is watched, where it has a decoy; the service alone does.
///
/// # Errors
/// A file that cannot be written.
pub fn note(dir: &Path, relay: &Relay) -> Result<(), Error> {
    if relay.config.decoy.is_none() || watched(dir, relay) {
        return Ok(());
    }
    let now = Watched {
        url: relay.config.url.clone(),
    };
    let text = serde_json::to_string(&now).map_err(|e| Error::Store(e.to_string()))?;
    write_whole(dir, &file(&relay.id, WATCHED), &text)
}

/// Whether the relay at this address was watched: at another one it is another relay.
fn watched(dir: &Path, relay: &Relay) -> bool {
    let had: Option<Watched> = (peek_json(dir, &file(&relay.id, WATCHED)).ok()).flatten();
    had.is_some_and(|had| had.url == relay.config.url)
}

/// Whether `relay` had a decoy and has none now, so that nobody is told any more.
#[must_use]
pub fn lost(dir: &Path, relay: &Relay) -> bool {
    relay.config.decoy.is_none() && watched(dir, relay)
}

/// Keeps the uses of the relay `id`; the service alone does.
///
/// # Errors
/// A file that cannot be written.
pub fn keep(dir: &Path, id: &str, used: &Used) -> Result<(), Error> {
    let text = serde_json::to_string(used).map_err(|e| Error::Store(e.to_string()))?;
    write_whole(dir, &file(id, USED), &text)
}

/// What the owner's page reads of it: null without one, `lost` where there was one; else whether the relay took it
/// (`service`: its line, as the service last wrote it) or would not (`refused`), the uses nobody has seen yet, and
/// whatever was seen, how many there were in all and when the last was. Never the hash.
#[must_use]
pub fn shown(dir: &Path, relay: &Relay, service: Option<&Value>) -> Value {
    let Some(hash) = &relay.config.decoy else {
        return if lost(dir, relay) {
            json!({"lost": true})
        } else {
            Value::Null
        };
    };
    let through = seen(dir, &relay.id, hash);
    let all = used(dir, &relay.id, hash);
    let new = (all.as_ref())
        .filter(|used| used.count > through)
        .map(|used| {
            json!({"count": used.count - through, "through": used.count, "first": used.first,
                   "last": used.last, "from": used.from, "generation": relay.config.decoy_id})
        });
    json!({"listed": service.map(|line| &line["decoy_listed"]),
           "refused": service.is_some_and(|line| line["decoy_refused"] == true),
           "total": all.as_ref().map_or(0, |used| used.count),
           "last": all.map(|used| used.last).filter(|last| *last > 0), "used": new})
}

#[derive(Deserialize)]
pub struct Give {
    decoy: String,
    #[serde(default)]
    code: Option<String>,
}

/// Keeps the decoy of the relay `id`, always with the owner's code, the first and the same one again too: a hash of
/// somebody else's making would silence the alarm, or raise it, while the page says that it is on.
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
    let before = checked(store, id, &ask.decoy, now)?;
    let what = "setting a relay's decoy";
    exposure::require_code(store, ask.code.as_deref(), what, by, now, s)?;
    match before {
        Some(before) => set(store, &before, &ask.decoy, by, now),
        None => Ok(()),
    }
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
    config.decoy_id = Some(relays::new_id()?);
    store.write_json(&file(&relay.id, relay_link::FILE), &config)
}

/// Puts the notice away: the uses up to `through` of the decoy it was about were seen. One about a decoy that was
/// replaced since changes nothing, and the answer has the notice of the one there is.
///
/// # Errors
/// `remote.relay_unset`; `remote.request_invalid` without `said`, the notice's `generation`, as from an older
/// page: it could hide a new decoy's uses; or a store that cannot be written.
pub fn mark_seen(
    store: &Store,
    id: &str,
    through: u64,
    said: Option<&str>,
    by: &str,
    now: Now,
) -> Result<(), Error> {
    let relay = relays::one(store.dir(), id, now)?;
    let Some(hash) = relay.config.decoy else {
        return Ok(());
    };
    let Some(said) = said else {
        return Err(Error::refused(
            "remote.request_invalid",
            "this page is older than the node's gateway and does not say which decoy it means: load it again",
        ));
    };
    if relay.config.decoy_id.as_deref() != Some(said) {
        return Ok(());
    }
    // Never past what there was: a use to come is not seen.
    let there = used(store.dir(), id, &hash).unwrap_or_default();
    let through = through.min(there.count);
    if through <= seen(store.dir(), id, &hash) {
        return Ok(());
    }
    let mut record = Record::new(now, "decoy_seen");
    record.by = Some(by);
    record.relay = Some(id);
    audit::write(store, &record)?;
    let last = there.last;
    store.write_json(
        &file(id, SEEN),
        &Seen {
            hash,
            through,
            last,
        },
    )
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
