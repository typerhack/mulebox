//! Away mode's gateway lock (design.md, Away mode, two locks), open for a time: `away.json`, the time until which
//! the gateway dials out to the relay. Off by default; it ends by itself. The gateway's service
//! reads it every second; with it off or past its end the service holds no connection to the relay
//! and ends every session at once.
//!
//! Open until it is shut is always.rs, a file beside this one; writing one takes the other away.
//!
//! Set here by the `away_on` and `away_off` requests, the owner's (`mulebox remote-gateway away
//! on|off|status` on the node, over the owner's own ssh). `mulebox away` (M27.9) adds the relay's
//! lock and the rules for agents and 2FA on top.

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::store::{self, Store};
use crate::{DAY, Error, Now, always, limits, permission, relay_link, remote_page, trust};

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

/// Turns away mode on for `seconds` (the default when None), from now. It ends always connected at that
/// time, which the answer says (`was_always`).
///
/// # Errors
/// A length out of range (`remote.request_invalid`), or a store that cannot be written.
pub fn on(store: &Store, seconds: Option<i64>, by: &str, now: Now) -> Result<Value, Error> {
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
    audit::write(store, &record)?;
    let was_always = store.read(always::FILE)?.is_some();
    store.remove(always::FILE)?; // first: a crash here leaves the lock shut
    store.write_json(FILE, &away)?;
    let mut said = status(store, now)?;
    said["was_always"] = was_always.into();
    Ok(said)
}

/// Turns away mode off at once, always connected too. Lowers exposure, so anyone who may send a request may.
///
/// # Errors
/// A store that cannot be written.
pub fn off(store: &Store, by: &str, now: Now) -> Result<Value, Error> {
    let mut record = Record::new(now, "away_off");
    record.by = Some(by);
    audit::write(store, &record)?;
    store.remove(always::FILE)?;
    store.remove(FILE)?;
    status(store, now)
}

/// What this gateway can beside the first ones' requests (`features`), whether away mode is on and until when, or
/// `always`, whose trust ends soon, the relay (without its token), the limits, and what
/// the service last wrote of its connection.
///
/// # Errors
/// A store that does not read.
pub fn status(store: &Store, now: Now) -> Result<Value, Error> {
    let always = always::peek(store.dir())?;
    let away: Option<Away> = store.read_json(FILE)?;
    let relay: Option<relay_link::RelayConfig> = store.read_json(relay_link::FILE)?;
    let service: Option<Value> = store.read_json(STATUS)?;
    let away = away.filter(|a| always.is_none() && a.on(now));
    Ok(json!({
        "features": remote_page::FEATURES,
        "audit_mark": permission::mark(store.dir()),
        "away": always.is_some() || away.is_some(),
        "always": always.is_some(),
        "since": always.as_ref().map(|a| a.since),
        "until": away.as_ref().map(|a| a.until),
        "set_by": always.map(|a| a.by).or(away.map(|a| a.by)),
        "trust_ends_soon": trust::soon(store, now)?,
        "relay": relay.as_ref().map(relay_link::RelayConfig::public),
        "limits": limits::load(store)?,
        "service": service,
    }))
}

/// Away mode as the service reads it, without the store's lock.
///
/// # Errors
/// A file that does not read.
pub fn peek(dir: &std::path::Path) -> Result<Option<Away>, Error> {
    store::peek_json(dir, FILE)
}
