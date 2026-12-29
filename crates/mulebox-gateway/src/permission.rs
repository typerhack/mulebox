//! A permission asked for where the person is (design.md, M36.5): what the node's dashboard needs of
//! the gateway to show a dev machine's question and pass on the owner's answer.
//!
//! The question is the coordinator's; here is only the truth. `allow` gives one permission to the
//! device of one fingerprint, with the owner's code, whatever a question says; `take` takes one
//! back, with none. `news` is what each dev machine may do now, and what was changed from away or
//! locked lately, read from the audit log.
//!
//! ```text
//! {"command": "allow", "by": "...", "fingerprint": ..., "kind": "compose" | "project", "project": ..., "code": ...}
//! {"command": "take", "by": "...", "fingerprint": ..., "kind": ..., "project": ...}
//! {"command": "news"}
//! ```

use std::collections::HashSet;
use std::path::Path;

use serde::Deserialize;
use serde_json::{Value, json};

use crate::devices::{self, Device, Devices, State};
use crate::store::Store;
use crate::{DAY, Error, Now, Settings, audit, audit_read, own_row, projects};

/// Named in `away_status` and in the entry's header, where a device's questions reach the owner.
pub const FEATURE: &str = "asks-v1";
/// How long a change from away or a lock-out stays news, and how many are given at most besides the
/// permissions that still hold.
pub const NEWS_DAYS: i64 = 14;
pub const MOST: usize = 50;

#[derive(Deserialize)]
pub struct Ask {
    fingerprint: String,
    kind: String,
    project: String,
    #[serde(default)]
    code: Option<String>,
}

/// The live device of the ask, and whether it has the permission now.
fn found(store: &Store, ask: &Ask) -> Result<(Device, bool), Error> {
    let device = own_row::load(store, &ask.fingerprint)?;
    let list = match ask.kind.as_str() {
        "compose" => &device.compose,
        "project" => &device.projects,
        other => {
            return Err(Error::refused(
                "remote.request_invalid",
                format!("no permission is called {other:?}"),
            ));
        }
    };
    let has = list.contains(&ask.project);
    Ok((device, has))
}

/// Gives the permission, with the owner's code; one that holds already uses none up.
///
/// # Errors
/// `remote.not_paired`, `remote.project_not_allowed` for compose jobs of a project not on the
/// device's list, and the code's refusals (exposure.rs).
pub fn allow(store: &Store, ask: &Ask, by: &str, now: Now, s: &Settings) -> Result<Value, Error> {
    let (device, has) = found(store, ask)?;
    if has {
        return Ok(json!({"changed": false}));
    }
    let (name, code) = (device.name.as_str(), ask.code.as_deref());
    if ask.kind == "compose" {
        if !device.projects.contains(&ask.project) {
            return Err(Error::refused(
                "remote.project_not_allowed",
                format!(
                    "{:?} is not on the projects {name} may use from away: add it first",
                    ask.project
                ),
            ));
        }
        let mut list = device.compose.clone();
        list.push(ask.project.clone());
        projects::set_compose(store, name, list, code, by, now, s)?;
    } else {
        let mut list = device.projects.clone();
        list.push(ask.project.clone());
        projects::set(store, name, list, code, by, now, s)?;
    }
    Ok(json!({"changed": true}))
}

/// Takes the permission back; a project's takes its compose jobs with it.
///
/// # Errors
/// `remote.not_paired`, or a store that cannot be written.
pub fn take(store: &Store, ask: &Ask, by: &str, now: Now, s: &Settings) -> Result<Value, Error> {
    let (device, has) = found(store, ask)?;
    if !has {
        return Ok(json!({"changed": false}));
    }
    let without = |list: &[String]| {
        list.iter()
            .filter(|p| **p != ask.project)
            .cloned()
            .collect()
    };
    if ask.kind == "compose" {
        let left = without(&device.compose);
        projects::set_compose(store, &device.name, left, None, by, now, s)?;
    } else {
        projects::set(
            store,
            &device.name,
            without(&device.projects),
            None,
            by,
            now,
            s,
        )?;
    }
    Ok(json!({"changed": true}))
}

/// A mark that moves with every change of a permission and every lock-out: the audit log's size.
#[must_use]
pub fn mark(dir: &Path) -> u64 {
    std::fs::symlink_metadata(dir.join(audit::FILE)).map_or(0, |m| m.len())
}

/// Every trusted dev machine with what it may do now, and what was given or revoked from away and
/// which codes were locked lately, newest first.
///
/// # Errors
/// A store that does not read.
pub fn news(store: &Store, now: Now, s: &Settings) -> Result<Value, Error> {
    let table: Devices = store.read_json(devices::FILE)?.unwrap_or_default();
    let trusted: Vec<Value> = (table.devices.iter())
        .filter(|d| d.state(now, s) == State::Trusted)
        .map(|d| {
            json!({"name": d.name, "fingerprint": d.fingerprint,
                   "projects": d.projects, "compose": d.compose})
        })
        .collect();
    let rows = (audit_read::recent(store.dir(), now - NEWS_DAYS * DAY)?.iter())
        .filter_map(said)
        .collect();
    let rows = thinned(rows, &table);
    Ok(json!({"devices": trusted, "news": rows, "mark": mark(store.dir())}))
}

/// `rows`, newest first, with the newest alone of each permission and of each machine's lock-outs, and
/// [`MOST`] at most; a permission that still holds always stays, as its Take back is there.
fn thinned(rows: Vec<Value>, table: &Devices) -> Vec<Value> {
    let holds = |row: &Value| {
        let (Some(key), Some(project)) = (row["fingerprint"].as_str(), row["project"].as_str())
        else {
            return false;
        };
        table.by_fingerprint(key).is_some_and(|d| {
            let list = if row["what"] == "compose" {
                &d.compose
            } else {
                &d.projects
            };
            d.revoked_at.is_none() && list.iter().any(|p| p == project)
        })
    };
    let (mut told, mut others) = (HashSet::new(), 0);
    rows.into_iter()
        .filter(|row| {
            let whose = (["fingerprint", "device", "by"].iter())
                .find_map(|key| row[*key].as_str())
                .unwrap_or_default();
            let about = format!("{} {whose} {}", row["what"], row["project"]);
            if !told.insert(about) {
                return false;
            }
            if holds(row) {
                return true;
            }
            others += 1;
            others <= MOST
        })
        .collect()
}

/// One line of the audit log as news, None when it is none.
fn said(row: &Value) -> Option<Value> {
    let detail = row["detail"].as_str().unwrap_or_default();
    let away = row["by"]
        .as_str()
        .is_some_and(|by| by.ends_with(" from away"));
    let (what, project) = match row["event"].as_str()? {
        "compose_added" => ("compose", Some(detail)),
        "project_added" => ("project", Some(detail.strip_prefix("added from away: ")?)),
        "revoked" if away => ("revoked", None),
        "locked_out" => ("locked", None),
        _ => return None,
    };
    Some(
        json!({"at": row["at"], "what": what, "project": project, "device": row["device"],
                "fingerprint": row["fingerprint"], "by": row["by"], "away": away}),
    )
}
