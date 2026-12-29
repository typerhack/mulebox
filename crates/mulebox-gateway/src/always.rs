//! Always connected (design.md, Always connected, and on from the dashboard, M36.2): `always.json`,
//! the gateway's lock open until the owner shuts it, beside `away.json`, which opens it for a time.
//! Writing one takes the other away first, so the last word wins and a crash between the two leaves
//! the lock shut.
//!
//! It is a file of its own, not a far-off time: a gateway from before it, put back by a failed
//! upgrade, knows no such file and stays shut. What the owner then says to that gateway is the later
//! word, which its audit log has: [`settle`], as the service starts, keeps the file only while
//! nothing was said after it.

use std::collections::BTreeMap;
use std::path::Path;

use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::audit::{self, Record};
use crate::relays::{self, FIRST, file};
use crate::store::{self, Store};
use crate::{Error, Now, away, lock, reserve};

pub const FILE: &str = "always.json";
/// Named in `away_status`, in the entry's header and in `remote_read`'s answer.
pub const FEATURE: &str = "always-v1";
const EVENT: &str = "always_on";
/// The further relays whose lock could not be settled ([`settle_all`]), each with why: shut for whoever reads the
/// relays (relays.rs), whatever their own files say, until it can. The service alone writes it.
pub const UNSETTLED: &str = "unsettled.json";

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

/// The relays in [`UNSETTLED`].
///
/// # Errors
/// A file that does not read.
pub fn unsettled(dir: &Path) -> Result<BTreeMap<String, String>, Error> {
    Ok(store::peek_json(dir, UNSETTLED)?.unwrap_or_default())
}

/// Each lock as it was last said, whoever wrote it down: one that an older gateway shut, or that could not be
/// listed as every lock was shut, is shut. A further relay where that fails is kept shut by [`UNSETTLED`], and
/// stops no other. The lines for the journal: a failure once, not at each try.
///
/// # Errors
/// The first relay's files, a folder that cannot be listed, or [`UNSETTLED`] that cannot be written: no relay may
/// be used then.
pub fn settle_all(store: &Store) -> Result<Vec<String>, Error> {
    let was = unsettled(store.dir()).unwrap_or_default(); // written anew below
    let (mut now, mut lines) = (BTreeMap::new(), Vec::new());
    for id in relays::every_place(store.dir())? {
        let of = if id == FIRST { "the first relay" } else { &id };
        match settle(store, &id) {
            Ok(false) => {}
            Ok(true) => lines.push(format!(
                "the lock of {of} was shut, or set for a time, while its files stayed: it is as was last said"
            )),
            Err(e) if id == FIRST => return Err(e),
            Err(e) => {
                let why = format!("its lock could not be set to what was last said of it: {e}");
                if was.get(&id) != Some(&why) {
                    lines.push(format!("{of} is kept shut until it can be settled: {why}"));
                }
                now.insert(id, why);
            }
        }
    }
    if now.is_empty() {
        store.remove(UNSETTLED)?;
    } else if now != was {
        reserve::spend(store, || store.write_json(UNSETTLED, &now))?;
    }
    Ok(lines)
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
