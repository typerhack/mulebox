//! Away mode's end on the relay's side (design.md, Away mode, two locks): `until` in the relay's
//! state folder, the time (seconds since 1970) at which the relay stops by itself. Written by
//! `mulebox-relay --state <dir> until`, the time on stdin, which the owner's user may run as the
//! relay's user with no password (the sudo rule of `mulebox relay install`), so `mulebox away on`
//! from the dev machine sets it over SSH. With no file the relay runs until it is stopped, as when
//! the owner starts it by hand (`mulebox relay on` removes the file).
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
/// The longest away mode (7 days, as the gateway's), with an hour for clocks that differ.
pub const MAX_S: i64 = 7 * 86_400 + 3600;
const CHECK_EVERY: Duration = Duration::from_secs(5);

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
    let path = state.join(FILE);
    // A name of this process's own, so two at once never write or move each other's file.
    let temp = state.join(format!(".{FILE}.{}.tmp", std::process::id()));
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&temp)?;
    writeln!(file, "{until}")?;
    file.sync_all()?;
    fs::rename(&temp, path)?;
    Ok(until)
}

/// Whether the time in the folder is reached: false with no file.
#[must_use]
pub fn ended(state: &Path, now: i64) -> bool {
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
    }

    #[test]
    fn a_time_set_ends_then() {
        let d = dir();
        assert_eq!(set(d.path(), "1000\n", 900).unwrap(), 1000);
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
    fn a_file_that_does_not_read_counts_as_ended() {
        let d = dir();
        fs::write(d.path().join(FILE), "x").unwrap();
        assert!(ended(d.path(), 0));
    }
}
