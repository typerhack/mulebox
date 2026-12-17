//! One program's side of an upgrade (upgrade.rs): its own lock, `state.json` and version folders
//! in its lib folder, the switch of its link and the way back.
//!
//! `state.json` is `{"current": "<version>", "previous": "<version>" | null}`. No file yet, or
//! `previous` null (as the one-time install writes it for the slices service), both read.

use std::fs::{self, File};
use std::path::PathBuf;

use serde::{Deserialize, Serialize};

use crate::files;
use crate::layout::Program;
use crate::service::Service;
use crate::version::Version;

/// The version to go back to when the link was a plain file, installed by hand.
pub const BEFORE: &str = "before";

#[derive(Debug, Default, Serialize, Deserialize)]
pub struct State {
    pub current: Option<String>,
    pub previous: Option<String>,
}

/// The program's lock, held while the returned file lives; `None` when another upgrade has it.
///
/// # Errors
/// The lib folder or the lock not made.
pub fn lock(program: &Program) -> Result<Option<File>, String> {
    files::root_folder(&program.lib)?;
    let lock = File::create(program.lib.join(".lock")).map_err(|e| e.to_string())?;
    Ok(lock.try_lock().is_ok().then_some(lock))
}

/// The version in use, from `state.json`; none when nothing says.
///
/// # Errors
/// A state that cannot be read refuses, never skips the check.
pub fn current(program: &Program) -> Result<(State, Option<Version>), String> {
    let state = read_state(program)?;
    let current = state
        .current
        .as_deref()
        .map(Version::parse)
        .transpose()
        .map_err(|e| format!("{}: {e}", state_path(program).display()))?;
    Ok((state, current))
}

/// `bytes` installed as `version`, the link switched, the service restarted and watched. The
/// state names the new version only once its service holds: a run stopped before that leaves the
/// version before as current, and the next run starts again. Not held: the link back to `from`.
///
/// # Errors
/// What went wrong, with whether switching back worked.
pub fn switch(
    program: &Program,
    bytes: &[u8],
    version: Version,
    from: &str,
    service: &dyn Service,
    say: &mut dyn FnMut(&str),
) -> Result<(), String> {
    let folder = program.lib.join(version.to_string());
    let _ = fs::remove_dir_all(&folder);
    files::root_folder(&folder)?;
    files::write_whole(&folder.join(program.name), bytes, 0o755)?;
    keep_hand_installed(program)?;
    files::switch_link(&program.link, &folder.join(program.name))?;
    say(&format!(
        "installed {} {version}; restarting its service",
        program.name
    ));
    let state = State {
        current: Some(version.to_string()),
        previous: Some(from.to_owned()),
    };
    let held = service
        .restart(program.unit)
        .and_then(|()| service.steady(program.unit))
        .and_then(|()| write_state(program, &state));
    if let Err(why) = held {
        return Err(switch_back(program, service, from, &why));
    }
    prune(program, &state);
    Ok(())
}

/// The binary installed by hand before the upgrader, kept as the version to go back to.
fn keep_hand_installed(program: &Program) -> Result<(), String> {
    let Ok(meta) = fs::symlink_metadata(&program.link) else {
        return Ok(());
    };
    if !meta.is_file() {
        return Ok(());
    }
    let before = program.lib.join(BEFORE);
    files::root_folder(&before)?;
    fs::rename(&program.link, before.join(program.name)).map_err(|e| e.to_string())
}

fn switch_back(program: &Program, service: &dyn Service, from: &str, why: &str) -> String {
    let back = program.lib.join(from).join(program.name);
    let linked = files::switch_link(&program.link, &back);
    let restarted = service.restart(program.unit);
    match (linked, restarted) {
        (Ok(()), Ok(())) => format!("{why}; switched back to {from}"),
        (linked, restarted) => format!(
            "{why}; switching back to {from} failed too: {}",
            [linked.err(), restarted.err()]
                .into_iter()
                .flatten()
                .collect::<Vec<_>>()
                .join("; ")
        ),
    }
}

/// Keeps the folders of the version in use and the one before; removes the rest.
fn prune(program: &Program, state: &State) {
    let keep = [state.current.as_deref(), state.previous.as_deref()];
    let Ok(entries) = fs::read_dir(&program.lib) else {
        return;
    };
    for entry in entries.flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        if entry.path().is_dir() && !name.starts_with('.') && !keep.contains(&Some(name.as_str())) {
            let _ = fs::remove_dir_all(entry.path());
        }
    }
}

fn state_path(program: &Program) -> PathBuf {
    program.lib.join("state.json")
}

fn read_state(program: &Program) -> Result<State, String> {
    let path = state_path(program);
    match fs::read(&path) {
        Ok(bytes) => serde_json::from_slice(&bytes).map_err(|e| {
            format!(
                "{} cannot be read ({e}): the owner checks it",
                path.display()
            )
        }),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(State::default()),
        Err(e) => Err(format!("{}: {e}", path.display())),
    }
}

fn write_state(program: &Program, state: &State) -> Result<(), String> {
    let bytes = serde_json::to_vec(state).map_err(|e| e.to_string())?;
    files::write_whole(&state_path(program), &bytes, 0o644)
}
