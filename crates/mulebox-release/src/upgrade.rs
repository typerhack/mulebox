//! What `mulebox-gateway-upgrade` does (docs/design.md, Upgrading the gateway with no password;
//! A boost that reaches every part of a job, Upgrades).
//!
//! It keeps two programs up to date, each with its own service (layout.rs): the gateway and the
//! slices service (M16.14). A program is upgraded when it is installed (its link exists); a node
//! with only one of them is upgraded in that one, and with neither the run is refused.
//!
//! From the node user's upgrade folder, which a job could change: the manifest, its signature and
//! the plain binaries, each read whole into memory (files.rs), so what is checked is what is
//! installed. Then:
//!
//! 1. One upgrade at a time: each installed program's lock, in its own lib folder.
//! 2. The signature, with the keys compiled in; the manifest's version, never an argument's.
//! 3. For every installed program, newer than its version installed, or nothing happens; older
//!    is refused before anything changes.
//! 4. Each installed program's entry for this target, and the binary's SHA-256 against it, all
//!    checked before anything changes. A program the release does not have is left as it is, and
//!    said; when the release has none of them, the run is refused.
//! 5. Program by program, the gateway first (program.rs): the binary into `<lib>/<version>/`,
//!    the link switched in one rename, its service restarted and watched 30 s; if it does not run
//!    steadily, its link goes back to its version before. Each program goes back alone: the
//!    slices service not steady leaves an upgraded gateway in place, and the other way round, as
//!    the two speak versioned messages to nobody but the worker.
//! 6. Only when no program failed, the upgrader's own entry, if the release has one, into its
//!    own place.
//!
//! The first run finds a link as a plain file (installed by hand before this): kept as
//! `<lib>/before/`, the version to go back to.

use std::fs::{self, File};
use std::path::Path;

use crate::files::{self, BINARY_MOST};
use crate::keys::TrustedKey;
use crate::layout::{Layout, Program};
use crate::manifest::{self, Manifest};
use crate::program::{self, BEFORE};
use crate::report::phrase;
pub use crate::report::{Outcome, Report};
use crate::service::Service;
use crate::signature;
use crate::version::Version;

pub const GATEWAY: &str = "mulebox-gateway";
pub const SLICES: &str = "mulebox-slices";
pub const UPGRADER: &str = "mulebox-gateway-upgrade";
pub const MANIFEST: &str = "manifest.json";
pub const SIGNATURE: &str = "manifest.sig";

/// Why nothing was upgraded: `refused` (exit 4) when what was staged is not to be installed,
/// else it failed (exit 1): a program's version before back in place, said with what the others
/// became.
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

/// What to do with one installed program, decided before anything changes.
enum Plan<'a> {
    Install {
        program: &'a Program,
        bytes: Vec<u8>,
        from: String,
    },
    Done(&'static str, Outcome),
}

/// Upgrades from `staged` (module docstring). `floor` is the oldest version it may install: its
/// own, as it is upgraded with the programs, so no first run can go back past it.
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
) -> Result<Report, Failure> {
    let installed: Vec<&Program> = layout
        .programs()
        .into_iter()
        .filter(|p| p.installed())
        .collect();
    if installed.is_empty() {
        return Err(refused(
            "no gateway is installed here to upgrade, nor mulebox-slices: install one \
             once (docs/install.md)",
        ));
    }
    let mut locks: Vec<File> = Vec::new();
    for p in &installed {
        match program::lock(p).map_err(failed)? {
            Some(lock) => locks.push(lock),
            None => return Err(refused("another upgrade is running")),
        }
    }
    let manifest = verified(staged, keys)?;
    let new = manifest.version().map_err(refused)?;
    let plans = plan(&installed, staged, &manifest, target, new, floor)?;
    let upgrader = match manifest.entry(UPGRADER, target) {
        Some(_) => Some(staged_binary(staged, &manifest, UPGRADER, target)?),
        None => None,
    };
    let mut report = Report::default();
    let mut failures = Vec::new();
    for step in plans {
        match step {
            Plan::Done(name, outcome) => {
                if let Outcome::NotInRelease { .. } = &outcome {
                    say(&phrase(name, &outcome));
                }
                report.0.push((name, outcome));
            }
            Plan::Install {
                program,
                bytes,
                from,
            } => match program::switch(program, &bytes, new, &from, service, say) {
                Ok(()) => report.0.push((
                    program.name,
                    Outcome::Upgraded {
                        from,
                        to: new.to_string(),
                    },
                )),
                Err(why) => failures.push(format!("{}: {why}", program.name)),
            },
        }
    }
    if !failures.is_empty() {
        let mut words: Vec<String> = report.0.iter().map(|(n, o)| phrase(n, o)).collect();
        words.extend(failures);
        return Err(failed(words.join("; ")));
    }
    install_self(layout, upgrader.as_deref(), new, say).map_err(failed)?;
    drop(locks);
    Ok(report)
}

/// For each installed program: older refused, its binary checked, or why it is left. Refused
/// when the release has none of them.
fn plan<'a>(
    installed: &[&'a Program],
    staged: &Path,
    manifest: &Manifest,
    target: &str,
    new: Version,
    floor: Version,
) -> Result<Vec<Plan<'a>>, Failure> {
    let mut plans = Vec::new();
    for p in installed {
        let (state, current) = program::current(p).map_err(refused)?;
        let lowest = current.map_or(floor, |c| c.max(floor));
        if new < lowest {
            return Err(refused(format!(
                "{new} is older than {lowest} ({}): going back needs the owner's password",
                p.name
            )));
        }
        if manifest.entry(p.name, target).is_none() {
            plans.push(Plan::Done(
                p.name,
                Outcome::NotInRelease {
                    current: state.current,
                },
            ));
        } else if current == Some(new) {
            // Checked all the same: an earlier run may have stopped before upgrading itself.
            staged_binary(staged, manifest, p.name, target)?;
            plans.push(Plan::Done(p.name, Outcome::Already(new.to_string())));
        } else {
            plans.push(Plan::Install {
                program: p,
                bytes: staged_binary(staged, manifest, p.name, target)?,
                from: state.current.unwrap_or_else(|| BEFORE.to_owned()),
            });
        }
    }
    if plans
        .iter()
        .all(|p| matches!(p, Plan::Done(_, Outcome::NotInRelease { .. })))
    {
        return Err(refused(format!(
            "release {} has no {} for {target}",
            manifest.version, installed[0].name
        )));
    }
    Ok(plans)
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
