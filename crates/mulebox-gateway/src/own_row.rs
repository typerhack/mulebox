//! What a device changes of its own row from away (design.md, The Remote access page, from away):
//! compose jobs of a project on its list allowed, with one code, and a permission of its own taken
//! back, with none. The device is the one of the session's certificate, so no message names whose
//! row it is. Adding a project is projects.rs's `add_from_away`, as a submit's.

use crate::audit::Record;
use crate::devices::{Device, Role};
use crate::store::Store;
use crate::{Error, Now, Settings, exposure, pairing, reserve, table};

/// The live dev machine of `fingerprint`.
///
/// # Errors
/// `remote.not_paired`, or a store that does not read.
pub fn load(store: &Store, fingerprint: &str) -> Result<Device, Error> {
    let table = table::read(store)?;
    table
        .by_fingerprint(fingerprint)
        .filter(|d| d.revoked_at.is_none() && d.role == Role::Device)
        .cloned()
        .ok_or_else(|| Error::refused("remote.not_paired", "this key is not paired"))
}

/// Lets the device send `project`'s compose jobs; whether that changed anything.
///
/// # Errors
/// `remote.project_not_allowed` for a project not on its list, before any code is looked at; the
/// code's refusals.
pub fn allow_compose(
    store: &Store,
    fingerprint: &str,
    project: &str,
    code: Option<&str>,
    now: Now,
    s: &Settings,
) -> Result<bool, Error> {
    let device = load(store, fingerprint)?;
    if !device.projects.iter().any(|p| p == project) {
        return Err(Error::refused(
            "remote.project_not_allowed",
            format!(
                "{project:?} is not on the projects {} may use from away: add it first, with a \
                 code of its own",
                device.name
            ),
        ));
    }
    if device.compose.iter().any(|p| p == project) {
        return Ok(false); // no code is used up for what holds already
    }
    pairing::new_name(project)?;
    let what = "allowing compose jobs from away";
    exposure::require_code_from(store, &device, code, what, now, s)?;
    keep(store, &device, "compose_added", project, now, |d| {
        d.compose.push(project.to_owned());
        d.compose.sort();
    })?;
    Ok(true)
}

/// Takes `project`'s compose permission back; whether it had it.
///
/// # Errors
/// `remote.not_paired`, or a store that cannot be written.
pub fn take_compose(
    store: &Store,
    fingerprint: &str,
    project: &str,
    now: Now,
) -> Result<bool, Error> {
    let device = load(store, fingerprint)?;
    if !device.compose.iter().any(|p| p == project) {
        return Ok(false);
    }
    keep(store, &device, "compose_taken", project, now, |d| {
        d.compose.retain(|p| p != project);
    })?;
    Ok(true)
}

/// Takes `project` off the device's list, its compose permission with it, so that adding it again
/// never brings compose back unasked; whether it was there.
///
/// # Errors
/// As [`take_compose`].
pub fn take_project(
    store: &Store,
    fingerprint: &str,
    project: &str,
    now: Now,
) -> Result<bool, Error> {
    let device = load(store, fingerprint)?;
    if !device.projects.iter().any(|p| p == project) {
        return Ok(false);
    }
    keep(store, &device, "project_taken", project, now, |d| {
        d.projects.retain(|p| p != project);
        d.compose.retain(|p| p != project);
    })?;
    Ok(true)
}

fn keep(
    store: &Store,
    device: &Device,
    event: &str,
    project: &str,
    now: Now,
    change: impl FnOnce(&mut Device),
) -> Result<(), Error> {
    let mut table = table::read(store)?;
    let row = table
        .live_mut(&device.name)
        .filter(|d| d.fingerprint == device.fingerprint)
        .ok_or_else(|| Error::refused("remote.not_paired", "this key is not paired"))?;
    let had = row.compose.len();
    change(row);
    let gives = row.compose.len() > had;
    let by = exposure::from_away(&device.name);
    let mut record = Record::new(now, event);
    record.device = Some(&device.name);
    record.fingerprint = Some(&device.fingerprint);
    record.by = Some(&by);
    record.detail = Some(project);
    if gives {
        reserve::give(store, &record, || table::keep(store, &table))
    } else {
        reserve::take_away(store, &record, || table::write(store, &table))
    }
}
