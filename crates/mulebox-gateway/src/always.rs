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
use crate::store::{self, Store};
use crate::{Error, Now, away};

pub const FILE: &str = "always.json";
/// Named in `away_status`, in the entry's header and in `remote_read`'s answer.
pub const FEATURE: &str = "always-v1";
const EVENT: &str = "always_on";

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Always {
    pub since: Now,
    pub by: String,
}

/// Opens the lock until it is shut; the code is taken before (request.rs).
///
/// # Errors
/// A store that cannot be written.
pub fn on(store: &Store, by: &str, now: Now) -> Result<Value, Error> {
    let mut record = Record::new(now, EVENT);
    record.by = Some(by);
    audit::write(store, &record)?;
    store.remove(away::FILE)?;
    let always = Always {
        since: now,
        by: by.to_owned(),
    };
    store.write_json(FILE, &always)?;
    away::status(store, now)
}

/// As the service reads it, without the store's lock.
///
/// # Errors
/// A file that does not read.
pub fn peek(dir: &Path) -> Result<Option<Always>, Error> {
    store::peek_json(dir, FILE)
}

/// Takes `always.json` away if the lock's last word in the audit log is another: one said to an older
/// gateway, which left the file where it was. Whether it did.
///
/// # Errors
/// A store that does not read, or cannot be written.
pub fn settle(store: &Store) -> Result<bool, Error> {
    if store.read(FILE)?.is_none() {
        return Ok(false);
    }
    let log = store.read(audit::FILE)?.unwrap_or_default();
    let last = log.lines().rev().find_map(|line| {
        let event = serde_json::from_str::<Value>(line).ok()?["event"]
            .as_str()?
            .to_owned();
        [EVENT, "away_on", "away_off"]
            .contains(&event.as_str())
            .then_some(event)
    });
    let stale = last.is_some_and(|event| event != EVENT);
    if stale {
        store.remove(FILE)?;
    }
    Ok(stale)
}
