//! What `mulebox-gateway-upgrade` does (docs/design.md, Upgrading the gateway with no password).
//!
//! From the node user's upgrade folder, which a job could change: the manifest, its signature and
//! the plain binaries, each read whole into memory (files.rs), so what is checked is what is
//! installed. Then:
//!
//! 1. One upgrade at a time (a lock in the root folder).
//! 2. The signature, with the keys compiled in; the manifest's version, never an argument's.
//! 3. Newer than the version installed, or nothing happens; older is refused.
//! 4. The gateway's entry for this target, and the binary's SHA-256 against it.
//! 5. The binary into `<lib>/<version>/`, the link switched in one rename, the service restarted
//!    and watched; if it does not run steadily, the link goes back to the version before.
//! 6. The upgrader's own entry, if the release has one, the same way into its own place.
//!
//! The first run finds the link as a plain file (installed by hand before this): kept as
//! `<lib>/before/`, the version to go back to.

use std::fs::{self, File};
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

use crate::files::{self, BINARY_MOST};
use crate::keys::TrustedKey;
use crate::layout::Layout;
use crate::manifest::{self, Manifest};
use crate::service::Service;
use crate::signature;
use crate::version::Version;

pub const GATEWAY: &str = "mulebox-gateway";
pub const UPGRADER: &str = "mulebox-gateway-upgrade";
pub const MANIFEST: &str = "manifest.json";
pub const SIGNATURE: &str = "manifest.sig";
const BEFORE: &str = "before";

#[derive(Debug, PartialEq, Eq)]
pub enum Outcome {
    Upgraded { from: String, to: String },
    Already(String),
}

/// Why nothing was upgraded: `refused` (exit 4) when what was staged is not to be installed,
/// else it failed (exit 1), the version before back in place.
#[derive(Debug)]
pub struct Failure {
    pub refused: bool,
    pub message: String,
}

fn refused(message: impl Into<String>) -> Failure {
    Failure {
        refused: true,
        message: message.into(),
    }
}

fn failed(message: impl Into<String>) -> Failure {
    Failure {
        refused: false,
        message: message.into(),
    }
}

#[derive(Debug, Default, Serialize, Deserialize)]
struct State {
    current: Option<String>,
    previous: Option<String>,
}

/// Upgrades from `staged` (module docstring). `floor` is the oldest version it may install: its
/// own, as it is upgraded with the gateway, so no first run can go back past it.
///
/// # Errors
/// Refused, or failed with the version before back in place.
pub fn run(
    layout: &Layout,
    staged: &Path,
    keys: &[TrustedKey],
    target: &str,
    floor: Version,
    service: &dyn Service,
    say: &mut dyn FnMut(&str),
) -> Result<Outcome, Failure> {
    files::root_folder(&layout.lib).map_err(failed)?;
    let lock = File::create(layout.lib.join(".lock")).map_err(|e| failed(e.to_string()))?;
    if lock.try_lock().is_err() {
        return Err(refused("another upgrade is running"));
    }
    let manifest = verified(staged, keys)?;
    let new = manifest.version().map_err(refused)?;
    let state = read_state(layout).map_err(refused)?;
    let current = state
        .current
        .as_deref()
        .map(Version::parse)
        .transpose()
        .map_err(|e| refused(format!("state.json: {e}")))?;
    let lowest = current.map_or(floor, |c| c.max(floor));
    if new < lowest {
        return Err(refused(format!(
            "{new} is older than {lowest}: going back needs the owner's password"
        )));
    }
    // Both binaries checked before anything changes.
    let gateway = staged_binary(staged, &manifest, GATEWAY, target)?;
    let upgrader = match manifest.entry(UPGRADER, target) {
        Some(_) => Some(staged_binary(staged, &manifest, UPGRADER, target)?),
        None => None,
    };
    if current == Some(new) {
        // An earlier run may have stopped before upgrading itself.
        install_self(layout, upgrader.as_deref(), new, say).map_err(failed)?;
        return Ok(Outcome::Already(new.to_string()));
    }
    if current.is_none() && fs::symlink_metadata(&layout.link).is_err() {
        return Err(refused(
            "no gateway is installed here to upgrade: install it once (install.md, The gateway's own user)",
        ));
    }
    let from = state.current.clone().unwrap_or_else(|| BEFORE.to_owned());
    let folder = layout.lib.join(new.to_string());
    let _ = fs::remove_dir_all(&folder);
    files::root_folder(&folder).map_err(failed)?;
    files::write_whole(&folder.join(GATEWAY), &gateway, 0o755).map_err(failed)?;
    keep_hand_installed(layout).map_err(failed)?;
    files::switch_link(&layout.link, &folder.join(GATEWAY)).map_err(failed)?;
    say(&format!(
        "installed {GATEWAY} {new}; restarting its service"
    ));
    // The state names the new version only once its service holds: a run stopped before that
    // (killed, a full disk) leaves the version before as current, and the next run starts again.
    let state = State {
        current: Some(new.to_string()),
        previous: Some(from.clone()),
    };
    let held = service
        .restart()
        .and_then(|()| service.steady())
        .and_then(|()| write_state(layout, &state));
    if let Err(why) = held {
        return Err(switch_back(layout, service, &from, &why));
    }
    prune(layout, &state);
    install_self(layout, upgrader.as_deref(), new, say).map_err(failed)?;
    Ok(Outcome::Upgraded {
        from,
        to: new.to_string(),
    })
}

/// The manifest, once its signature is one of `keys`'.
fn verified(staged: &Path, keys: &[TrustedKey]) -> Result<Manifest, Failure> {
    let bytes =
        files::read_staged(&staged.join(MANIFEST), manifest::MOST_BYTES as u64).map_err(refused)?;
    let sig = files::read_staged(&staged.join(SIGNATURE), 4096).map_err(refused)?;
    let sig = String::from_utf8(sig).map_err(|_| refused("the signature is not text"))?;
    signature::verify(&bytes, &sig, keys).map_err(refused)?;
    Manifest::parse(&bytes).map_err(refused)
}

/// The staged `program`, if the manifest names it for `target` and its SHA-256 matches.
fn staged_binary(
    staged: &Path,
    manifest: &Manifest,
    program: &str,
    target: &str,
) -> Result<Vec<u8>, Failure> {
    let entry = manifest.entry(program, target).ok_or_else(|| {
        refused(format!(
            "release {} has no {program} for {target}",
            manifest.version
        ))
    })?;
    let bytes = files::read_staged(&staged.join(program), BINARY_MOST).map_err(refused)?;
    if crate::sha256_hex(&bytes) != entry.sha256 {
        return Err(refused(format!(
            "the staged {program} is not the one release {} names",
            manifest.version
        )));
    }
    Ok(bytes)
}

/// The gateway installed by hand before the upgrader, kept as the version to go back to.
fn keep_hand_installed(layout: &Layout) -> Result<(), String> {
    let Ok(meta) = fs::symlink_metadata(&layout.link) else {
        return Ok(());
    };
    if !meta.is_file() {
        return Ok(());
    }
    let before = layout.lib.join(BEFORE);
    files::root_folder(&before)?;
    fs::rename(&layout.link, before.join(GATEWAY)).map_err(|e| e.to_string())
}

fn switch_back(layout: &Layout, service: &dyn Service, from: &str, why: &str) -> Failure {
    let back = layout.lib.join(from).join(GATEWAY);
    let linked = files::switch_link(&layout.link, &back);
    let restarted = service.restart();
    match (linked, restarted) {
        (Ok(()), Ok(())) => failed(format!("{why}; switched back to {from}")),
        (linked, restarted) => failed(format!(
            "{why}; switching back to {from} failed too: {}",
            [linked.err(), restarted.err()]
                .into_iter()
                .flatten()
                .collect::<Vec<_>>()
                .join("; ")
        )),
    }
}

/// Keeps the folders of the version in use and the one before; removes the rest.
fn prune(layout: &Layout, state: &State) {
    let keep = [state.current.as_deref(), state.previous.as_deref()];
    let Ok(entries) = fs::read_dir(&layout.lib) else {
        return;
    };
    for entry in entries.flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        if entry.path().is_dir() && !name.starts_with('.') && !keep.contains(&Some(name.as_str())) {
            let _ = fs::remove_dir_all(entry.path());
        }
    }
}

/// The upgrader replaced by the release's, if it has one and it differs.
fn install_self(
    layout: &Layout,
    upgrader: Option<&[u8]>,
    version: Version,
    say: &mut dyn FnMut(&str),
) -> Result<(), String> {
    let Some(bytes) = upgrader else {
        return Ok(());
    };
    let now = fs::read(&layout.upgrader).unwrap_or_default();
    if crate::sha256_hex(&now) != crate::sha256_hex(bytes) {
        files::write_whole(&layout.upgrader, bytes, 0o755)?;
        say(&format!("upgraded {UPGRADER} to {version}"));
    }
    Ok(())
}

fn state_path(layout: &Layout) -> PathBuf {
    layout.lib.join("state.json")
}

/// No state yet is the default; a state that cannot be read refuses, never skips the check.
fn read_state(layout: &Layout) -> Result<State, String> {
    match fs::read(state_path(layout)) {
        Ok(bytes) => serde_json::from_slice(&bytes).map_err(|e| {
            format!(
                "{} cannot be read ({e}): the owner checks it",
                state_path(layout).display()
            )
        }),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(State::default()),
        Err(e) => Err(format!("{}: {e}", state_path(layout).display())),
    }
}

fn write_state(layout: &Layout, state: &State) -> Result<(), String> {
    let bytes = serde_json::to_vec(state).map_err(|e| e.to_string())?;
    files::write_whole(&state_path(layout), &bytes, 0o644)
}
