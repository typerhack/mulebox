//! Always connected (design.md, Always connected, and on from the dashboard, M36.2): `always.json`,
//! the gateway's lock open until the owner shuts it, beside `away.json`, which opens it for a time.
//! Writing one takes the other away first, so the last word wins and a crash between the two leaves
//! the lock shut.
//!
//! It is a file of its own, not a far-off time: a gateway from before it, put back by a failed
//! upgrade, knows no such file and stays shut. What the owner then says to that gateway is the later
//! word, which its audit log has: [`settle`], as the service starts, keeps the file only while
//! nothing was said after it.

use std::path::Path;

use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::audit::{self, Record};
use crate::relays::{self, FIRST, file};
use crate::store::{self, Store};
use crate::{Error, Now, away, lock};

pub const FILE: &str = "always.json";
/// Named in `away_status`, in the entry's header and in `remote_read`'s answer.
pub const FEATURE: &str = "always-v1";
const EVENT: &str = "always_on";

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Always {
    pub since: Now,
    pub by: String,
}

/// Opens the lock of `relay` until it is shut; the code is taken before (request.rs).
///
/// # Errors
/// A store that cannot be written.
pub fn on(store: &Store, relay: &str, by: &str, now: Now) -> Result<(), Error> {
    let mut record = Record::new(now, EVENT);
    record.by = Some(by);
    record.relay = Some(relay);
    audit::write(store, &record)?;
    store.remove(&file(relay, away::FILE))?;
    let always = Always {
        since: now,
        by: by.to_owned(),
    };
    store.write_json(&file(relay, FILE), &always)
}

/// Takes away what `relay`'s lock still has against its last word in the audit log: one said to an older
/// gateway, which left the files it does not know where they were, `always.json` and both of each further
/// relay. Whether it did.
///
/// An older gateway names no relay in its lines and knows the first alone: what it opened was the first's.
/// What it shut, or the relay it forgot, was all it had of remote access, so that is taken for every relay.
///
/// # Errors
/// A store that does not read, or cannot be written.
pub fn settle(store: &Store, relay: &str) -> Result<bool, Error> {
    let (always, timed) = (file(relay, FILE), file(relay, away::FILE));
    let (always_on, timed_on) = (
        store.read(&always)?.is_some(),
        store.read(&timed)?.is_some(),
    );
    if !always_on && !timed_on {
        return Ok(false);
    }
    let log = store.read(audit::FILE)?.unwrap_or_default();
    let last = log.lines().rev().find_map(|line| {
        let line = serde_json::from_str::<Value>(line).ok()?;
        let event = line["event"].as_str()?;
        let shuts = [lock::SHUT, "relay_forgotten"].contains(&event);
        let about = match line["relay"].as_str() {
            Some(id) => id == relay,
            None => shuts || relay == FIRST,
        };
        (about && (shuts || [EVENT, "away_on"].contains(&event))).then(|| event.to_owned())
    });
    match last.as_deref() {
        None | Some(EVENT) => Ok(false),
        Some("away_on") if !always_on => Ok(false),
        Some("away_on") => store.remove(&always).map(|()| true),
        Some(_) => lock::clear(store, relay).map(|()| true),
    }
}

/// What the service says as it starts: each lock that is open, always or for a time, though an older gateway ran since,
/// which knew nothing of it and stood shut. `status.json` tells, as that one wrote it without the words.
///
/// # Errors
/// A store that does not read.
pub fn open_again(dir: &Path, now: Now) -> Result<Vec<String>, Error> {
    let Some(last) = store::peek_json::<Value>(dir, away::STATUS)? else {
        return Ok(Vec::new());
    };
    let knew = |id: &str| {
        let several = last["relays"].as_array();
        several.is_some_and(|rows| rows.iter().any(|r| r["id"] == id))
            || (id == FIRST && last.get("always").is_some())
    };
    Ok((relays::load(dir, now)?.into_iter())
        .filter(|r| !knew(&r.id))
        .filter_map(|r| {
            let how = match (&r.lock.always, &r.lock.away) {
                (Some(always), _) => format!("always connected since {}", when(always.since)),
                (None, Some(away)) if r.open && r.id != FIRST => format!(
                    "for a time since {}, until {}",
                    when(away.set_at),
                    when(away.until)
                ),
                _ => return None, // the first's own time every gateway knew
            };
            Some(format!(
                "the node is open again through {}, {how}: an older gateway that ran here meanwhile did not \
                 know of it",
                r.name()
            ))
        })
        .collect())
}

fn when(at: Now) -> String {
    time::OffsetDateTime::from_unix_timestamp(at).map_or_else(
        |_| at.to_string(),
        |t| format!("{} {:02}:{:02} UTC", t.date(), t.hour(), t.minute()),
    )
}
