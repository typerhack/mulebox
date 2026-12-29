//! The devices table and 2FA as the owner sees and changes them: `list`, `revoke` (lowers
//! exposure, so no code) and `reset_2fa` (the gateway's own user only, never a request).

use serde_json::{Value, json};

use crate::audit::Record;
use crate::authority;
use crate::devices::Device;
use crate::enroll;
use crate::relays;
use crate::store::Store;
use crate::two_factor::{self, TwoFactor};
use crate::{Error, Now, Settings, lock, reserve, table};

/// Every device and node, with its state and when its trust ends, and the state of 2FA.
///
/// # Errors
/// When the store does not read.
pub fn list(store: &Store, now: Now, s: &Settings) -> Result<Value, Error> {
    let table = table::read(store)?;
    let factor: Option<TwoFactor> = store.read_json(two_factor::FILE)?;
    let authority = authority::load(store)?;
    let rows = |list: &[Device]| -> Vec<Value> { list.iter().map(|d| row(d, now, s)).collect() };
    Ok(json!({
        "devices": rows(&table.devices),
        "nodes": rows(&table.nodes),
        "two_factor_key_until": enroll::waiting(store, now)?,
        "two_factor_since": factor.as_ref().filter(|f| f.confirmed).map(|f| f.made_at),
        "two_factor": match factor { None => "none", Some(f) if !f.confirmed => "waiting", Some(_) => "set" },
        "root": authority.as_ref().map(|a| a.root.fingerprint().text()),
        "gateway_pin": authority.as_ref().map(|a| a.gateway_pin.text()),
        "unused_days": s.unused_days,
        "total_days": s.total_days,
        "relay": relays::load(store.dir(), now)?.first().map(|r| r.config.url.clone()),
    }))
}

pub(crate) fn row(d: &Device, now: Now, s: &Settings) -> Value {
    json!({
        "name": d.name,
        "fingerprint": d.fingerprint,
        "short": d.short(),
        "algorithm": d.algorithm,
        "projects": d.projects,
        "compose": d.compose,
        "relays": d.picked(),
        "relays_heard": d.picked().into_iter().filter(|id| d.token_hash(id).is_some()).collect::<Vec<_>>(),
        "paired_at": d.paired_at,
        "last_used": d.last_used,
        "trust_ends": d.trust_ends(s),
        "state": d.state(now, s).name(),
        "revoked_at": d.revoked_at,
        "revoked_why": d.revoked_why,
    })
}

/// Revokes a device: refused from now on. Lowers exposure, so it needs no code.
///
/// # Errors
/// `remote.not_paired` when no live device has that name; those of [`reserve::take_away`].
pub fn revoke(store: &Store, name: &str, by: &str, now: Now) -> Result<Value, Error> {
    let mut table = table::read(store)?;
    let Some(live) = table.live(name).cloned() else {
        return Err(Error::refused(
            "remote.not_paired",
            format!("no paired device is called {name:?}"),
        ));
    };
    let mut record = Record::new(now, "revoked");
    record.device = Some(name);
    record.fingerprint = Some(&live.fingerprint);
    record.by = Some(by);
    table.revoke(name, now, &format!("revoked by {by}"));
    reserve::take_away(store, &record, || table::write(store, &table)).map_err(|e| match e {
        Error::Refused { code, message } => {
            Error::refused(code, format!("{name} is not revoked. {message}"))
        }
        done => done,
    })?;
    Ok(json!({"device": name, "fingerprint": live.fingerprint, "revoked_at": now}))
}

/// Forgets the 2FA secret: the way back from a lost phone. `init` then makes the next one (a
/// pairing does only when trying it out). Never reachable through the coordinator: only the
/// gateway's own user runs it, on the node.
///
/// # Errors
/// When the store cannot be written.
pub fn reset_2fa(store: &Store, by: &str, now: Now) -> Result<Value, Error> {
    let mut record = Record::new(now, "two_factor_reset");
    record.by = Some(by);
    store.remove(enroll::FILE)?; // a key shown before the reset opens nothing after it
    store.remove(two_factor::FILE)?;
    store.remove(crate::pairing::PENDING)?;
    lock::recorded(store, &record)?;
    Ok(json!({"two_factor": "none"}))
}
