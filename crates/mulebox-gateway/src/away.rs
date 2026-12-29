//! Away mode's gateway lock (design.md, Away mode, two locks), open for a time: `away.json`, the time until which
//! the gateway dials out to the relay. Off by default; it ends by itself. The gateway's service
//! reads it every second; with it off or past its end the service holds no connection to the relay
//! and ends every session at once.
//!
//! Open until it is shut is always.rs, a file beside this one; writing one takes the other away.
//!
//! Set here by the `away_on` and `away_off` requests, the owner's (`mulebox remote-gateway away
//! on|off|status` on the node, over the owner's own ssh). `mulebox away` (M27.9) adds the relay's
//! lock and the rules for agents and 2FA on top. Each relay has a lock of its own (M36.4); shutting is lock.rs's.

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::devices::{self, Devices};
use crate::lock::Lock;
use crate::relays::{self, FIRST, file};
use crate::store::Store;
use crate::{DAY, Error, Now, Settings, always, decoy, limits, permission, remote_page, trust};

pub const FILE: &str = "away.json";
/// What the service writes of its state (serve/status.rs).
pub const STATUS: &str = "status.json";
/// Away mode when no length is given, and the most it may be.
pub const DEFAULT_S: i64 = 12 * 3600;
pub const MAX_S: i64 = 7 * DAY;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Away {
    pub until: Now,
    pub set_at: Now,
    pub by: String,
}

impl Away {
    #[must_use]
    pub fn on(&self, now: Now) -> bool {
        now < self.until
    }
}

/// How long away mode is to last: `seconds`, or the default when None. Checked before a 2FA code
/// is taken, so a wrong length does not use the code up.
///
/// # Errors
/// A length out of range (`remote.request_invalid`).
pub fn length(seconds: Option<i64>) -> Result<i64, Error> {
    let seconds = seconds.unwrap_or(DEFAULT_S);
    if (60..=MAX_S).contains(&seconds) {
        Ok(seconds)
    } else {
        Err(Error::refused(
            "remote.request_invalid",
            format!("away mode lasts 1 minute to {} days", MAX_S / DAY),
        ))
    }
}

/// Opens the lock of `relay` for `seconds` (the default when None), from now. It ends always connected
/// there at that time; whether it was so, which the answer says (`was_always`).
///
/// # Errors
/// A length out of range (`remote.request_invalid`), or a store that cannot be written.
pub fn on(
    store: &Store,
    relay: &str,
    seconds: Option<i64>,
    by: &str,
    now: Now,
) -> Result<bool, Error> {
    let seconds = length(seconds)?;
    let away = Away {
        until: now + seconds,
        set_at: now,
        by: by.to_owned(),
    };
    let until = away.until.to_string();
    let mut record = Record::new(now, "away_on");
    record.by = Some(by);
    record.detail = Some(&until);
    record.relay = Some(relay);
    audit::write(store, &record)?;
    let was_always = store.read(&file(relay, always::FILE))?.is_some();
    store.remove(&file(relay, always::FILE))?; // first: a crash here leaves the lock shut
    store.write_json(&file(relay, FILE), &away)?;
    Ok(was_always)
}

/// What this gateway can beside the first ones' requests (`features`), each relay with its lock and its line
/// (relays.rs, `row`), whose trust ends soon, the limits, and what the service last wrote.
///
/// The fields of one lock beside them (`away`, `always`, `until`, `set_by`, `relay`) are the first
/// relay's, for a reader from before there were several.
///
/// # Errors
/// A store that does not read.
pub fn status(store: &Store, now: Now, s: &Settings) -> Result<Value, Error> {
    let relays = relays::load(store.dir(), now)?;
    let first = relays.first();
    let lock = match first {
        Some(relay) => relay.lock.clone(),
        None => Lock::peek(store.dir(), FIRST)?,
    };
    let service: Option<Value> = store.read_json(STATUS)?;
    let table: Devices = store.read_json(devices::FILE)?.unwrap_or_default();
    let of = |id: &str| {
        let rows = service.as_ref()?["relays"].as_array()?;
        rows.iter().find(|r| r["id"] == id)
    };
    let timed = lock.away.as_ref().filter(|_| lock.until(now).is_some());
    let rows: Vec<Value> = (relays.iter())
        .map(|r| {
            let mut row = relays::row(r, now, &table, of(&r.id));
            row["decoy"] = decoy::shown(store.dir(), r, of(&r.id));
            row
        })
        .collect();
    Ok(json!({
        "features": remote_page::FEATURES,
        "audit_mark": permission::mark(store.dir()),
        "away": lock.on(now),
        "always": lock.always.is_some(),
        "since": lock.always.as_ref().map(|a| a.since),
        "until": lock.until(now),
        "set_by": lock.always.as_ref().map(|a| &a.by).or(timed.map(|a| &a.by)),
        "trust_ends_soon": trust::soon(store, now, s)?,
        "relay": first.map(|r| r.config.public()),
        "relays": rows,
        "limits": limits::load(store)?,
        "service": service,
    }))
}
