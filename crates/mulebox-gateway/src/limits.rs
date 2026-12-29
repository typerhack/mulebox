//! What one device may hold at once from away (design.md, Numbers), in `limits.json`; the owner
//! changes them with the `limits` request (`mulebox remote-gateway limits`), at home. The gateway
//! counts sessions, uploads and watch streams itself; queued jobs are counted by the coordinator's
//! remote entry, which has the job table, from the number the gateway passes it.

use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::audit::Record;
use crate::store::Store;
use crate::{Error, Now, reserve};

pub const FILE: &str = "limits.json";

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Limits {
    /// Sessions (relay pairs) at once.
    pub sessions: u32,
    /// Uploads at once (`rpc-upload`, `rpc-upload-delta`, `rpc-upload-resume`).
    pub uploads: u32,
    /// Bytes one upload may send, as sent (compressed); unpacking keeps the node's own limits.
    pub upload_bytes: u64,
    /// Live views at once (`watch`, `queue_watch`, a live `board`).
    pub watches: u32,
    /// Jobs waiting in line (uploading or queued) at once.
    pub queued_jobs: u32,
}

impl Default for Limits {
    fn default() -> Self {
        Self {
            sessions: 12, // the desktop icon and the dashboard page hold one each
            uploads: 2,
            upload_bytes: 2 * 1024 * 1024 * 1024,
            watches: 8,
            queued_jobs: 20,
        }
    }
}

/// The most each may be set to: a limit stays a limit.
const CEILING: Limits = Limits {
    sessions: 64,
    uploads: 16,
    upload_bytes: 16 * 1024 * 1024 * 1024,
    watches: 64,
    queued_jobs: 500,
};

impl Limits {
    fn within(&self) -> bool {
        let fits = |n: u64, top: u64| (1..=top).contains(&n);
        fits(self.sessions.into(), CEILING.sessions.into())
            && fits(self.uploads.into(), CEILING.uploads.into())
            && fits(self.upload_bytes, CEILING.upload_bytes)
            && fits(self.watches.into(), CEILING.watches.into())
            && fits(self.queued_jobs.into(), CEILING.queued_jobs.into())
    }
}

/// The limits in force.
///
/// # Errors
/// A file that does not read.
pub fn load(store: &Store) -> Result<Limits, Error> {
    Ok(store.read_json(FILE)?.unwrap_or_default())
}

impl Limits {
    /// Whether any of `self` is higher than in `before`: that raises exposure, so it needs the
    /// owner's code (exposure.rs); lowering does not.
    #[must_use]
    pub fn raises(&self, before: &Self) -> bool {
        self.sessions > before.sessions
            || self.uploads > before.uploads
            || self.upload_bytes > before.upload_bytes
            || self.watches > before.watches
            || self.queued_jobs > before.queued_jobs
    }
}

/// The limits in force with the fields of `change` set (the ones left out keep their value),
/// checked, but not kept.
///
/// # Errors
/// A value out of its range or an unknown name (`remote.request_invalid`), or a store that does
/// not read.
pub fn merged(store: &Store, change: &Value) -> Result<Limits, Error> {
    let invalid = |why: String| Error::refused("remote.request_invalid", why);
    let mut merged = serde_json::to_value(load(store)?).map_err(|e| invalid(e.to_string()))?;
    if let (Some(into), Some(from)) = (merged.as_object_mut(), change.as_object()) {
        for (name, value) in from {
            into.insert(name.clone(), value.clone());
        }
    }
    let limits: Limits =
        serde_json::from_value(merged).map_err(|e| invalid(format!("the limits: {e}")))?;
    if !limits.within() {
        return Err(invalid(format!(
            "each limit is 1 at least, and at most {}",
            serde_json::to_string(&CEILING).unwrap_or_default()
        )));
    }
    Ok(limits)
}

/// Keeps `limits` (from `merged`), with who set them in the audit log.
///
/// # Errors
/// A store that cannot be written.
pub fn set(store: &Store, limits: Limits, by: &str, now: Now) -> Result<Limits, Error> {
    let text = serde_json::to_string(&limits).unwrap_or_default();
    let mut record = Record::new(now, "limits_set");
    record.by = Some(by);
    record.detail = Some(&text);
    let write = || store.write_json(FILE, &limits);
    if limits.raises(&load(store)?) {
        reserve::give(store, &record, write)?;
    } else {
        reserve::take_away(store, &record, write)?;
    }
    Ok(limits)
}
