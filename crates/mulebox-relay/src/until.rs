//! Away mode's end on the relay's side (design.md, Away mode, two locks): `until` in the relay's
//! state folder, the time (seconds since 1970) at which the relay stops by itself. Written by
//! `mulebox-relay --state <dir> until`, the time on stdin, which the owner's user may run as the
//! relay's user with no password (the sudo rule of `mulebox relay install`), so `mulebox away on`
//! from the dev machine sets it over SSH. With no file the relay runs until it is stopped, as when
//! the owner starts it by hand with no time (`mulebox relay on` removes the file; `relay on --for 3h`
//! writes one) or with none for good (`no end`, what "until I turn it off" says; it removes the file, and a
//! relay from before it refuses the words).
//!
//! Beside it, `nodes`: the owner lets in nodes in other places (design.md, Nodes in other places),
//! which need the relay all the time. While the mark is there no end time stops the relay. The same
//! command sets it (`nodes on`) and takes it away (`nodes off`) in place of a time, so the sudo
//! rule's line, also Docker's, stays as it is; a relay from before the mark refuses the words.
//!
//! The service checks it every few seconds and stops cleanly once the time is reached; its
//! `Restart=on-failure` leaves it stopped. A file that does not read as a time counts as ended,
//! as stopping only lowers exposure.
//!
//! Several machines may switch one relay, so every change here is made under one lock ([`lock`]),
//! and a machine that takes back its own change does so in one step with the check that it is still
//! the last one: `back <asked> <before>`, with `<before>` an end, `no end` or `off`, does nothing
//! unless the end is still `<asked>`. `off` is an end that is reached now. The relay that ends takes
//! the lock too, and keeps it until its process is gone: a change at that moment is seen by it, or
//! waits and then starts it anew. The answer to an end time says that it knows the word (`can`).

use std::fs::{self, File, OpenOptions, TryLockError};
use std::io::Write;
use std::os::unix::fs::OpenOptionsExt;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use crate::Error;

pub const FILE: &str = "until";
pub const NODES: &str = "nodes";
/// The longest away mode (7 days, as the gateway's), with an hour for clocks that differ.
pub const MAX_S: i64 = 7 * 86_400 + 3600;
const CHECK_EVERY: Duration = Duration::from_secs(5);

/// The longest wait for the lock: every holder writes one small file, or is a process that ends.
const LOCK_WAIT: Duration = Duration::from_secs(10);
const LOCK_AGAIN: Duration = Duration::from_millis(5);

/// What the command's stdin asked for, as carried out.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Told {
    /// An end, the one it replaced, and whether nodes keep the relay on whatever it says.
    Until {
        until: i64,
        was: Option<i64>,
        nodes: bool,
    },
    NoEnd,
    Nodes(bool),
    /// Whether the end was still the one asked for, and so was put back; `nodes` as above, and the
    /// end that is written now, which after another machine's change is that machine's.
    Back {
        done: bool,
        nodes: bool,
        until: Option<i64>,
    },
}

/// The state folder held for one change. The lock is on the folder itself, so there is no lock file
/// whose owner or mode could keep the relay's user out, and Docker's volume is the same folder.
#[derive(Debug)]
pub struct Lock {
    state: PathBuf,
    /// Another held it first, perhaps a relay that has just ended.
    pub waited: bool,
    _held: File,
}

/// Takes the folder's lock, waiting a few seconds for another's change.
///
/// # Errors
/// A folder that cannot be opened, or a lock not given back in time.
pub fn lock(state: &Path) -> Result<Lock, Error> {
    let started = Instant::now();
    let mut waited = false;
    loop {
        if let Some(held) = try_lock(state)? {
            return Ok(Lock { waited, ..held });
        }
        waited = true;
        if started.elapsed() >= LOCK_WAIT {
            return Err(Error::new(
                "relay.state",
                "another change of the relay's end did not finish, so nothing was changed",
            ));
        }
        std::thread::sleep(LOCK_AGAIN);
    }
}

/// The lock, or `None` while another holds it.
fn try_lock(state: &Path) -> Result<Option<Lock>, Error> {
    let folder = File::open(state)?;
    match folder.try_lock() {
        Ok(()) => Ok(Some(Lock {
            state: state.to_owned(),
            waited: false,
            _held: folder,
        })),
        Err(TryLockError::WouldBlock) => Ok(None),
        Err(TryLockError::Error(e)) => Err(e.into()),
    }
}

impl Lock {
    /// Carries out what `input` says: an end time, `no end`, `nodes on|off` or `back ...`.
    ///
    /// # Errors
    /// Not one of these, a time already past or too far ahead (`usage.invalid`), or a folder that
    /// cannot be written.
    pub fn tell(&self, input: &str, now: i64) -> Result<Told, Error> {
        let state = &self.state;
        let words: Vec<&str> = input.split_whitespace().collect();
        match words.as_slice() {
            ["nodes", "on"] => {
                write(state, NODES, "on")?;
                Ok(Told::Nodes(true))
            }
            ["nodes", "off"] => remove(state, NODES).map(|()| Told::Nodes(false)),
            ["no", "end"] => remove(state, FILE).map(|()| Told::NoEnd),
            ["back", asked, before @ ..] => {
                let asked = time(asked)?;
                let before = match before {
                    ["off"] => Some(now),
                    ["no", "end"] => None,
                    [end] => Some(time(end)?),
                    _ => return Err(Error::new("usage.invalid", "back <asked> <before>")),
                };
                let done = written(state) == Some(asked);
                match before {
                    Some(end) if done => write(state, FILE, &end.to_string())?,
                    None if done => remove(state, FILE)?,
                    _ => {}
                }
                Ok(Told::Back {
                    done,
                    nodes: nodes(state),
                    until: written(state),
                })
            }
            _ => {
                let until = time(input.trim())?;
                if until <= now || until > now + MAX_S {
                    return Err(Error::new(
                        "usage.invalid",
                        "the end time must be in the future and at most 7 days ahead",
                    ));
                }
                let was = written(state);
                write(state, FILE, &until.to_string())?;
                let nodes = nodes(state);
                Ok(Told::Until { until, was, nodes })
            }
        }
    }
}

fn time(word: &str) -> Result<i64, Error> {
    word.parse()
        .map_err(|_| Error::new("usage.invalid", "give the end time as seconds since 1970"))
}

fn remove(state: &Path, name: &str) -> Result<(), Error> {
    match fs::remove_file(state.join(name)) {
        Err(e) if e.kind() != std::io::ErrorKind::NotFound => Err(e.into()),
        _ => Ok(()),
    }
}

/// Whether nodes in other places keep the relay on, so that no end time stops it.
#[must_use]
pub fn nodes(state: &Path) -> bool {
    state.join(NODES).is_file()
}

fn write(state: &Path, name: &str, text: &str) -> Result<(), Error> {
    // A name of this process's own, so two at once never write or move each other's file.
    let temp = state.join(format!(".{name}.{}.tmp", std::process::id()));
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&temp)?;
    writeln!(file, "{text}")?;
    file.sync_all()?;
    fs::rename(&temp, state.join(name))?;
    Ok(())
}

/// When the relay stops by itself, to show: none with no time, or while nodes need the relay.
#[must_use]
pub fn end(state: &Path) -> Option<i64> {
    if nodes(state) {
        return None;
    }
    written(state)
}

/// The end in the folder, whether or not nodes keep the relay on past it.
fn written(state: &Path) -> Option<i64> {
    fs::read_to_string(state.join(FILE))
        .ok()?
        .trim()
        .parse()
        .ok()
}

/// Whether the time in the folder is reached: false with no file, or while nodes need the relay.
#[must_use]
pub fn ended(state: &Path, now: i64) -> bool {
    if nodes(state) {
        return false;
    }
    match fs::read_to_string(state.join(FILE)) {
        Ok(text) => text
            .trim()
            .parse::<i64>()
            .map_or(true, |until| now >= until),
        Err(e) => e.kind() != std::io::ErrorKind::NotFound,
    }
}

/// Returns once the time in the folder is reached (never, while there is no file), with the lock, for
/// the caller to keep until its process is gone. A lock it cannot have keeps no relay running past its
/// end: then it returns without one.
pub async fn reached(state: PathBuf) -> Option<Lock> {
    let mut since: Option<Instant> = None;
    loop {
        if !ended(&state, crate::unix_now()) {
            since = None;
            tokio::time::sleep(CHECK_EVERY).await;
            continue;
        }
        match try_lock(&state) {
            // Looked at again: the end may have been moved just before the lock was taken.
            Ok(Some(held)) if ended(&state, crate::unix_now()) => return Some(held),
            Ok(Some(_)) => {}
            Ok(None) if since.get_or_insert_with(Instant::now).elapsed() < LOCK_WAIT => {
                tokio::time::sleep(LOCK_AGAIN).await;
            }
            Ok(None) | Err(_) => return None,
        }
    }
}
