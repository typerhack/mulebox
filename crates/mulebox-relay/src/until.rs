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

use std::fs::{self, OpenOptions};
use std::io::Write;
use std::os::unix::fs::OpenOptionsExt;
use std::path::{Path, PathBuf};
use std::time::Duration;

use crate::Error;

pub const FILE: &str = "until";
pub const NODES: &str = "nodes";
/// The longest away mode (7 days, as the gateway's), with an hour for clocks that differ.
pub const MAX_S: i64 = 7 * 86_400 + 3600;
const CHECK_EVERY: Duration = Duration::from_secs(5);

/// What the command's stdin asked for.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Told {
    Until(i64),
    NoEnd,
    Nodes(bool),
}

/// Carries out what `input` says: an end time, `no end`, `nodes on` or `nodes off`.
///
/// # Errors
/// As [`set`], or a mark that cannot be written or removed.
pub fn tell(state: &Path, input: &str, now: i64) -> Result<Told, Error> {
    match input.trim() {
        "nodes on" => {
            write(state, NODES, "on")?;
            Ok(Told::Nodes(true))
        }
        "nodes off" => remove(state, NODES).map(|()| Told::Nodes(false)),
        "no end" => remove(state, FILE).map(|()| Told::NoEnd),
        _ => set(state, input, now).map(Told::Until),
    }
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

/// Takes the end time from `input` and writes it whole; the time kept.
///
/// # Errors
/// Not a time, one already past or too far ahead (`usage.invalid`), or a folder that cannot be
/// written.
pub fn set(state: &Path, input: &str, now: i64) -> Result<i64, Error> {
    let until: i64 = input
        .trim()
        .parse()
        .map_err(|_| Error::new("usage.invalid", "give the end time as seconds since 1970"))?;
    if until <= now || until > now + MAX_S {
        return Err(Error::new(
            "usage.invalid",
            "the end time must be in the future and at most 7 days ahead",
        ));
    }
    write(state, FILE, &until.to_string())?;
    Ok(until)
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

/// Returns once the time in the folder is reached (never, while there is no file).
pub async fn reached(state: PathBuf) {
    loop {
        if ended(&state, crate::unix_now()) {
            return;
        }
        tokio::time::sleep(CHECK_EVERY).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Dir(PathBuf);

    impl Dir {
        fn path(&self) -> &Path {
            &self.0
        }
    }

    impl Drop for Dir {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    fn dir() -> Dir {
        use std::sync::atomic::{AtomicU32, Ordering};
        static N: AtomicU32 = AtomicU32::new(0);
        let n = N.fetch_add(1, Ordering::Relaxed);
        let path = std::env::temp_dir().join(format!("mulebox-until-{}-{n}", std::process::id()));
        let _ = fs::remove_dir_all(&path);
        fs::create_dir_all(&path).unwrap();
        Dir(path)
    }

    #[test]
    fn no_file_never_ends() {
        let d = dir();
        assert!(!ended(d.path(), i64::MAX));
        assert_eq!(end(d.path()), None);
    }

    #[test]
    fn a_time_set_ends_then() {
        let d = dir();
        assert_eq!(set(d.path(), "1000\n", 900).unwrap(), 1000);
        assert_eq!(end(d.path()), Some(1000));
        assert!(!ended(d.path(), 999));
        assert!(ended(d.path(), 1000));
    }

    #[test]
    fn refuses_past_far_and_garbage() {
        let d = dir();
        assert!(set(d.path(), "900", 900).is_err());
        assert!(set(d.path(), &(900 + MAX_S + 1).to_string(), 900).is_err());
        assert!(set(d.path(), "soon", 900).is_err());
        assert!(!d.path().join(FILE).exists());
    }

    #[test]
    fn nodes_keep_it_past_the_end_until_they_are_switched_off() {
        let d = dir();
        set(d.path(), "1000", 900).unwrap();
        assert_eq!(
            tell(d.path(), "nodes on\n", 900).unwrap(),
            Told::Nodes(true)
        );
        assert!(!ended(d.path(), 1000));
        assert_eq!(tell(d.path(), "1100", 1000).unwrap(), Told::Until(1100));
        assert!(
            !ended(d.path(), 5000),
            "a time set meanwhile does not end it"
        );
        for _ in 0..2 {
            assert_eq!(
                tell(d.path(), "nodes off", 5000).unwrap(),
                Told::Nodes(false)
            );
        }
        assert!(ended(d.path(), 5000), "away mode's end counts again");
        assert!(tell(d.path(), "nodes maybe", 900).is_err());
    }

    #[test]
    fn no_end_takes_the_time_away_and_leaves_the_nodes_mark() {
        let d = dir();
        tell(d.path(), "nodes on", 900).unwrap();
        for _ in 0..2 {
            set(d.path(), "1000", 900).unwrap();
            assert_eq!(tell(d.path(), "no end\n", 900).unwrap(), Told::NoEnd);
            assert_eq!(tell(d.path(), "no end", 900).unwrap(), Told::NoEnd);
            assert!(!d.path().join(FILE).exists());
        }
        assert!(nodes(d.path()));
        assert!(!ended(d.path(), i64::MAX));
    }

    #[test]
    fn a_file_that_does_not_read_counts_as_ended() {
        let d = dir();
        fs::write(d.path().join(FILE), "x").unwrap();
        assert!(ended(d.path(), 0));
    }
}
