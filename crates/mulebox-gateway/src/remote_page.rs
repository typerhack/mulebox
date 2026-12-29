//! `remote_read` and `remote_change` (design.md, The Remote access page, from away; M36): a dev
//! machine's own remote access, read and changed from away. The gateway answers them itself
//! (serve/own.rs) and never passes them on. The device is the session's, from its certificate: no
//! field names whose row is read or changed, and one that tries is refused. `may` lists the
//! changes open to it now, so that its page draws nothing else.
//!
//! ```text
//! remote_change  {"change": "compose_on", "project": ..., "code": ...}   its own row, one project
//!                {"change": "project_add", "project": ..., "code": ...}
//!                {"change": "compose_off" | "project_off", "project": ...}
//!                {"change": "revoke", "device": ..., "code": ...}        another dev machine
//!                {"change": "revoke_self"}
//!                {"change": "lock"}                                      away mode off
//! ```

use std::path::Path;

use serde_json::{Map, Value, json};

use crate::allow::DEV_MACHINE;
use crate::devices::{Device, Role};
use crate::serve::hello::Ends;
use crate::serve::state::Snapshot;
use crate::store::{Store, peek_json};
use crate::two_factor::{self, TwoFactor};
use crate::{Error, Now, Settings, admin, audit_read, away, exposure, own_row, pairing, projects};

/// Named in `away_status`, in the entry's header and in `remote_read`'s answer.
pub const FEATURE: &str = "remote-page-v1";
/// What this gateway can beside the first ones' requests, in those three places.
pub const FEATURES: [&str; 3] = [FEATURE, crate::always::FEATURE, crate::permission::FEATURE];
/// The longest line of either message: one change of one project fits many times over.
pub const MAX_BYTES: usize = 8 * 1024;
/// The changes that take the owner's code, and those that take none.
pub const WITH_CODE: [&str; 3] = ["compose_on", "project_add", "revoke"];
pub const NO_CODE: [&str; 4] = ["compose_off", "project_off", "revoke_self", "lock"];

fn invalid(why: impl Into<String>) -> Error {
    Error::refused("remote.request_invalid", why)
}

/// One change, its shape checked.
#[derive(Debug, PartialEq, Eq)]
pub struct Change {
    pub what: What,
    code: Option<String>,
}

#[derive(Debug, PartialEq, Eq)]
pub enum What {
    ComposeOn(String),
    ComposeOff(String),
    ProjectAdd(String),
    ProjectOff(String),
    Revoke(String),
    RevokeSelf,
    Lock,
}

impl What {
    /// Whether the session it came by ends with it.
    #[must_use]
    pub fn ends(&self) -> bool {
        matches!(self, Self::RevokeSelf | Self::Lock)
    }
}

/// `body`'s fields, less what every request says of its mulebox.
fn fields(body: &Value) -> Result<Map<String, Value>, Error> {
    let mut said = body
        .as_object()
        .cloned()
        .ok_or_else(|| invalid("the message has no body"))?;
    said.remove(DEV_MACHINE);
    Ok(said)
}

/// Checks that a `remote_read` names nothing: it reads the sender's own row.
///
/// # Errors
/// Any field at all.
pub fn screen_read(body: &Value) -> Result<(), Error> {
    if fields(body)?.is_empty() {
        Ok(())
    } else {
        Err(invalid(
            "`remote_read` takes no field: it reads this device's own row",
        ))
    }
}

/// Reads a `remote_change`: one change, with exactly its own fields. A code sent with a change that
/// takes none is refused rather than used up.
///
/// # Errors
/// Any other shape, a name that is not one.
pub fn screen(body: &Value) -> Result<Change, Error> {
    let mut said = fields(body)?;
    let mut text = |key: &str| -> Result<Option<String>, Error> {
        match said.remove(key) {
            None => Ok(None),
            Some(Value::String(text)) => Ok(Some(text)),
            Some(_) => Err(invalid(format!("`{key}` is text"))),
        }
    };
    let kind = text("change")?.unwrap_or_default();
    let code = if WITH_CODE.contains(&kind.as_str()) {
        text("code")?
    } else {
        None
    };
    let mut named =
        |key: &str| text(key)?.ok_or_else(|| invalid(format!("`{kind}` names its {key}")));
    let what = match kind.as_str() {
        "compose_on" => What::ComposeOn(named("project")?),
        "compose_off" => What::ComposeOff(named("project")?),
        "project_add" => What::ProjectAdd(named("project")?),
        "project_off" => What::ProjectOff(named("project")?),
        "revoke" => What::Revoke(named("device")?),
        "revoke_self" => What::RevokeSelf,
        "lock" => What::Lock,
        _ => {
            return Err(Error::refused(
                "remote.not_allowed",
                "that change is not open from away: only the owner makes it, at home",
            ));
        }
    };
    if let Some(key) = said.keys().next() {
        return Err(invalid(format!(
            "`{kind}` does not take `{key}`: one change a message, for this device alone"
        )));
    }
    if let What::ComposeOn(p) | What::ComposeOff(p) | What::ProjectAdd(p) | What::ProjectOff(p) =
        &what
    {
        pairing::checked_projects(vec![p.clone()])?;
    }
    Ok(Change { what, code })
}

/// Whether `d` is another dev machine `device` may see the name of, and revoke.
fn other(d: &Device, device: &Device, snap: &Snapshot) -> bool {
    d.role == Role::Device
        && d.fingerprint != device.fingerprint
        && d.revoked_at.is_none()
        && snap.trusted.contains(&d.fingerprint)
}

/// Makes `change` for `device`; whether anything changed. Under the store's lock, as a revoke is:
/// a device revoked since it asked, or away mode shut, changes nothing and uses up no code.
///
/// # Errors
/// The device's own refusal (`remote.revoked`, `remote.away_off`, ...), the code's (exposure.rs),
/// `remote.project_not_allowed`, `remote.not_paired` for a machine that is not there.
pub fn change(
    store: &Store,
    device: &Device,
    change: &Change,
    now: Now,
    s: &Settings,
) -> Result<bool, Error> {
    let snap = Snapshot::load(store.dir(), now, s);
    snap.admits(device)?;
    let (key, code) = (device.fingerprint.as_str(), change.code.as_deref());
    match &change.what {
        What::ComposeOn(project) => own_row::allow_compose(store, key, project, code, now, s),
        What::ComposeOff(project) => own_row::take_compose(store, key, project, now),
        What::ProjectOff(project) => own_row::take_project(store, key, project, now),
        What::ProjectAdd(project) => {
            let had = device_now(&snap, device)?.projects.contains(project);
            projects::add_from_away(store, key, project, code, now, s).map(|_| !had)
        }
        What::Revoke(name) => {
            let found = snap.devices.live(name);
            if !found.is_some_and(|d| other(d, device, &snap)) {
                return Err(Error::refused(
                    "remote.not_paired",
                    format!("no other dev machine is called {name:?}"),
                ));
            }
            let what = "revoking another dev machine from away";
            exposure::require_code_from(store, device, code, what, now, s)?;
            admin::revoke(store, name, &exposure::from_away(&device.name), now).map(|_| true)
        }
        What::RevokeSelf => {
            admin::revoke(store, &device.name, &exposure::from_away(&device.name), now)
                .map(|_| true)
        }
        What::Lock => away::off(store, &exposure::from_away(&device.name), now).map(|_| true),
    }
}

fn device_now<'a>(snap: &'a Snapshot, device: &Device) -> Result<&'a Device, Error> {
    snap.check(&device.fingerprint)
}

/// What only the running service knows of this device and the relay.
#[derive(Default)]
pub struct Live {
    pub connected_since: Option<Now>,
    /// When the relay stops by itself, as it says.
    pub ends: Ends,
    /// Since when each of its sessions is open, and what they hold.
    pub sessions: Vec<Now>,
    pub uploads: u32,
    pub watches: u32,
}

/// What `device` reads of remote access from away: its own row, sessions and audit lines, the lock,
/// the relay and the limits, the other dev machines' names and last use, and what it may change.
/// Never another machine's projects or key, nodes in other places, or who set what.
///
/// # Errors
/// The device's own refusal, or a store that does not read.
pub fn read(
    dir: &Path,
    device: &Device,
    live: &Live,
    now: Now,
    s: &Settings,
) -> Result<Value, Error> {
    let snap = Snapshot::load(dir, now, s);
    snap.admits(device)?;
    let device = device_now(&snap, device)?;
    let factor: Option<TwoFactor> = peek_json(dir, two_factor::FILE)?;
    let factor = factor.filter(|f| f.confirmed);
    let mut others: Vec<&Device> = (snap.devices.devices.iter())
        .filter(|d| other(d, device, &snap))
        .collect();
    others.sort_by_key(|d| std::cmp::Reverse(d.last_used));
    let codes: &[&str] = if factor.is_some() { &WITH_CODE } else { &[] };
    let may: Vec<&str> = (codes.iter().chain(&NO_CODE).copied())
        .filter(|what| *what != "revoke" || !others.is_empty())
        .collect();
    let asker = two_factor::away_asker(&device.fingerprint);
    let relays: Vec<Value> = (snap.relay.iter())
        .map(|r| {
            let mut relay = json!({"url": r.url, "connected_since": live.connected_since});
            live.ends.tell(&mut relay);
            relay
        })
        .collect();
    Ok(json!({
        "features": FEATURES,
        "now": now,
        "device": admin::row(device, now, s),
        "away": {"on": snap.away_on, "until": snap.until(), "always": snap.always.is_some()},
        "relays": relays,
        "limits": snap.limits,
        "sessions": live.sessions.iter().map(|at| json!({"since": at})).collect::<Vec<_>>(),
        "uploads": live.uploads,
        "watches": live.watches,
        "codes_locked_until": factor.and_then(|f| f.locked_until(&asker, now)),
        "others": others.iter()
            .map(|d| json!({"name": d.name, "last_used": d.last_used})).collect::<Vec<_>>(),
        "may": may,
        "audit": audit_read::own(dir, device)?,
    }))
}
