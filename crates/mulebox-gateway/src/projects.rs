//! Which projects a device may use from away, or a node in another place may run, picked by the owner (design.md, Decided, 3; M27.14).
//! At home the owner reads and sets a device's list (`projects`); adding any project raises
//! exposure, so it takes the owner's 2FA code, and taking projects off takes none. From away, a
//! submit of a project not on the list is refused with `remote.code_needed`, and the same submit
//! with one code (`project_code`) adds it: on the list, it never asks again.

use serde_json::{Value, json};

use crate::audit::Record;
use crate::devices::{Devices, Role};
use crate::store::Store;
use crate::{Error, Now, Settings, exposure, pairing, reserve, table};

fn not_paired(name: &str) -> Error {
    Error::refused(
        "remote.not_paired",
        format!("no paired device is called {name:?}"),
    )
}

/// The live device `name`'s compose projects set to `wanted` (M27.8): its compose jobs from away
/// run walled. A list that adds any asks `code`; taking off asks none.
///
/// # Errors
/// As `set`.
pub fn set_compose(
    store: &Store,
    name: &str,
    wanted: Vec<String>,
    code: Option<&str>,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<Value, Error> {
    let mut wanted = pairing::checked_projects(wanted)?;
    wanted.sort();
    wanted.dedup();
    let mut table = table::read(store)?;
    let found = table.live(name).ok_or_else(|| not_paired(name))?;
    if found.role != Role::Device {
        return Err(Error::refused(
            "remote.request_invalid",
            format!("{name} is a node: compose from away is a dev machine's permission"),
        ));
    }
    let had = found.compose.clone();
    let added: Vec<&String> = wanted.iter().filter(|p| !had.contains(p)).collect();
    for name in &added {
        pairing::new_name(name)?;
    }
    if !added.is_empty() {
        let what = "letting a device send compose jobs from away";
        exposure::require_code(store, code, what, by, now, s)?;
    }
    let device = table.live_mut(name).ok_or_else(|| not_paired(name))?;
    device.compose.clone_from(&wanted);
    let fingerprint = device.fingerprint.clone();
    let detail = format!("compose from away: {}", wanted.join(", "));
    let mut record = Record::new(now, "compose_set");
    record.device = Some(name);
    record.fingerprint = Some(&fingerprint);
    record.by = Some(by);
    record.detail = Some(&detail);
    if added.is_empty() {
        reserve::take_away(store, &record, || table::write(store, &table))?;
    } else {
        reserve::give(store, &record, || table::keep(store, &table))?;
    }
    Ok(json!({"device": name, "compose": wanted, "added": added}))
}

/// The live device `name`'s projects.
///
/// # Errors
/// `remote.not_paired`, or a store that does not read.
pub fn read(store: &Store, name: &str) -> Result<Value, Error> {
    let table = table::read(store)?;
    let device = table.live(name).ok_or_else(|| not_paired(name))?;
    Ok(json!({"device": name, "projects": device.projects, "compose": device.compose}))
}

/// Sets the live device `name`'s projects to `wanted`; a list that adds any asks `code`.
///
/// # Errors
/// `remote.not_paired`, `remote.device_invalid` for a list that is not valid, or the code's
/// refusals (exposure.rs).
pub fn set(
    store: &Store,
    name: &str,
    wanted: Vec<String>,
    code: Option<&str>,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<Value, Error> {
    let mut wanted = pairing::checked_projects(wanted)?;
    wanted.sort();
    wanted.dedup();
    let mut table = table::read(store)?;
    let had = table
        .live(name)
        .ok_or_else(|| not_paired(name))?
        .projects
        .clone();
    let added: Vec<&String> = wanted.iter().filter(|p| !had.contains(p)).collect();
    for name in &added {
        pairing::new_name(name)?;
    }
    if !added.is_empty() {
        exposure::require_code(
            store,
            code,
            "letting a device or node use more projects",
            by,
            now,
            s,
        )?;
    }
    let detail = format!("projects: {}", wanted.join(", "));
    write(
        store,
        &mut table,
        name,
        wanted.clone(),
        "projects_set",
        &detail,
        by,
        now,
    )?;
    Ok(json!({"device": name, "projects": wanted, "added": added}))
}

/// Adds `project` to the list of the device of `fingerprint`, from away, with one code: the
/// list as it is then.
///
/// # Errors
/// `remote.code_needed` without a code, the code's refusals, `remote.not_paired`.
pub fn add_from_away(
    store: &Store,
    fingerprint: &str,
    project: &str,
    code: Option<&str>,
    now: Now,
    s: &Settings,
) -> Result<Vec<String>, Error> {
    let mut table = table::read(store)?;
    let device = table
        .by_fingerprint(fingerprint)
        .filter(|d| d.revoked_at.is_none() && d.role == Role::Device)
        .ok_or_else(|| Error::refused("remote.not_paired", "this key is not paired"))?;
    let (name, mut list) = (device.name.clone(), device.projects.clone());
    if list.iter().any(|p| p == project) {
        return Ok(list);
    }
    pairing::new_name(project)?; // before the code, so a wrong name does not use it up
    let by = exposure::from_away(&name);
    if code.is_none_or(|c| c.trim().is_empty()) {
        return Err(Error::refused(
            "remote.code_needed",
            format!(
                "{project:?} is not on the projects {name} may use from away: one code from \
                 your user's authenticator app adds it (`--code`), and it never asks again"
            ),
        ));
    }
    list.push(project.to_owned());
    list = pairing::checked_projects(list)?; // not too many
    list.sort();
    let what = "adding a project from away";
    exposure::require_code_from(store, device, code, what, now, s)?;
    let detail = format!("added from away: {project}");
    write(
        store,
        &mut table,
        &name,
        list.clone(),
        "project_added",
        &detail,
        &by,
        now,
    )?;
    Ok(list)
}

#[allow(clippy::too_many_arguments)]
fn write(
    store: &Store,
    table: &mut Devices,
    name: &str,
    projects: Vec<String>,
    event: &str,
    detail: &str,
    by: &str,
    now: Now,
) -> Result<(), Error> {
    let device = table.live_mut(name).ok_or_else(|| not_paired(name))?;
    // A project taken off loses its compose permission too, so adding it again (with a code)
    // never brings compose back unasked.
    device.compose.retain(|c| projects.contains(c));
    let gives = projects.iter().any(|p| !device.projects.contains(p));
    device.projects = projects;
    let fingerprint = device.fingerprint.clone();
    let mut record = Record::new(now, event);
    record.device = Some(name);
    record.fingerprint = Some(&fingerprint);
    record.by = Some(by);
    record.detail = Some(detail);
    if gives {
        reserve::give(store, &record, || table::keep(store, table))
    } else {
        reserve::take_away(store, &record, || table::write(store, table))
    }
}
