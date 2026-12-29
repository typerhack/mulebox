//! The switch that lets in the owner's nodes in other places (design.md, Nodes in other places),
//! `nodes.json`: on with a 2FA code until it is switched off, apart from away mode, which lets in
//! dev machines alone. While either is on the service holds its connection to the relay; each lets
//! in only its own.

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::store::{self, Store};
use crate::{Error, Now};

pub const FILE: &str = "nodes.json";

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Switch {
    pub since: Now,
    pub by: String,
}

/// Switches it on; the code is taken before (request.rs).
///
/// # Errors
/// A store that cannot be written.
pub fn on(store: &Store, by: &str, now: Now) -> Result<Value, Error> {
    record(store, "nodes_on", by, now)?;
    let switch = Switch {
        since: now,
        by: by.to_owned(),
    };
    store.write_json(FILE, &switch)?;
    status(store)
}

/// Switches it off at once. Lowers exposure, so it takes no code.
///
/// # Errors
/// A file that cannot be removed; [`Error::Unrecorded`] when it is off and the log could not say so.
pub fn off(store: &Store, by: &str, now: Now) -> Result<Value, Error> {
    store.remove(FILE)?; // first, as a lock's (lock.rs): a full disk must not keep them in
    record(store, "nodes_off", by, now).map_err(|e| Error::Unrecorded(e.to_string()))?;
    status(store)
}

/// Whether it is on, since when and by whom.
///
/// # Errors
/// A store that does not read.
pub fn status(store: &Store) -> Result<Value, Error> {
    let found: Option<Switch> = store.read_json(FILE)?;
    Ok(json!({
        "nodes": found.is_some(),
        "since": found.as_ref().map(|s| s.since),
        "set_by": found.map(|s| s.by),
    }))
}

/// The switch as the service reads it, without the store's lock.
///
/// # Errors
/// A file that does not read.
pub fn peek(dir: &std::path::Path) -> Result<bool, Error> {
    Ok(store::peek_json::<Switch>(dir, FILE)?.is_some())
}

fn record(store: &Store, event: &'static str, by: &str, now: Now) -> Result<(), Error> {
    let mut record = Record::new(now, event);
    record.by = Some(by);
    audit::write(store, &record)
}
