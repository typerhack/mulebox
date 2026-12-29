//! The audit log (design.md, Audit log): one JSON line per pairing, confirmation, revocation, wrong
//! code and lock-out, with when, which device and who asked; never a key, a code or the secret.

use std::path::Path;

use serde::Serialize;

use crate::store::{Store, append_line};
use crate::{Error, Now};

pub const FILE: &str = "audit.jsonl";

#[derive(Serialize)]
pub struct Record<'a> {
    pub at: Now,
    pub event: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub device: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub fingerprint: Option<&'a str>,
    /// Who asked, as the coordinator names them (`home ssh` and the dev machine's name).
    #[serde(skip_serializing_if = "Option::is_none")]
    pub by: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub detail: Option<&'a str>,
    /// The id of the relay it is about (relays.rs). A lock's line without one is of a gateway from before
    /// several relays, or about all of them (always.rs, `settle`).
    #[serde(skip_serializing_if = "Option::is_none")]
    pub relay: Option<&'a str>,
}

impl<'a> Record<'a> {
    #[must_use]
    pub fn new(at: Now, event: &'a str) -> Self {
        Self {
            at,
            event,
            device: None,
            fingerprint: None,
            by: None,
            detail: None,
            relay: None,
        }
    }
}

/// Appends `record` to the log.
///
/// # Errors
/// When the log cannot be written: the request then fails, as an action with no record must not
/// stand.
pub fn write(store: &Store, record: &Record<'_>) -> Result<(), Error> {
    append(store.dir(), record)
}

/// [`write`] without the store's lock, as each line is one write: for the service.
///
/// # Errors
/// As [`write`].
pub fn append(dir: &Path, record: &Record<'_>) -> Result<(), Error> {
    let line = serde_json::to_string(record).map_err(|e| Error::Store(e.to_string()))?;
    append_line(dir, FILE, &line)
}
