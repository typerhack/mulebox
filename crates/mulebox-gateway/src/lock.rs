//! The gateway's lock, one for each relay (design.md, Always connected; Several relays): shut, open for a
//! time (away.rs) or open until it is shut (always.rs). Shutting comes first and is recorded after: a disk
//! with no room left must never keep a lock open.

use std::path::Path;

use serde_json::Value;

use crate::always::{self, Always};
use crate::audit::{self, Record};
use crate::away::{self, Away};
use crate::relays::{self, file};
use crate::store::{Store, peek_json};
use crate::{Error, Now};

/// The word in the audit log for a lock that was shut.
pub const SHUT: &str = "away_off";

/// The two files of one relay's lock.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Lock {
    pub away: Option<Away>,
    pub always: Option<Always>,
}

impl Lock {
    /// The lock of the relay `id`, read without the store's own lock.
    ///
    /// # Errors
    /// A file that does not read.
    pub fn peek(dir: &Path, id: &str) -> Result<Self, Error> {
        Ok(Self {
            away: peek_json(dir, &file(id, away::FILE))?,
            always: peek_json(dir, &file(id, always::FILE))?,
        })
    }

    #[must_use]
    pub fn on(&self, now: Now) -> bool {
        self.always.is_some() || self.away.as_ref().is_some_and(|a| a.on(now))
    }

    /// Until when it is open; none while it is shut or always open.
    #[must_use]
    pub fn until(&self, now: Now) -> Option<Now> {
        let timed = self.always.is_none() && self.on(now);
        self.away.as_ref().filter(|_| timed).map(|a| a.until)
    }

    /// Puts how it stands at `now` into an answer about its relay.
    pub fn tell(&self, said: &mut Value, now: Now) {
        said["away"] = self.on(now).into();
        said["always"] = self.always.is_some().into();
        said["until"] = self.until(now).into();
    }

    /// How far it is open at `now`, to compare two: 0 while shut, `Now::MAX` with no end.
    #[must_use]
    pub fn reach(&self, now: Now) -> Now {
        if self.always.is_some() {
            Now::MAX
        } else {
            self.until(now).unwrap_or(0)
        }
    }
}

/// Takes both files of the relay `id`'s lock away. Always first, as it is the one with no end.
///
/// # Errors
/// A file that is there and cannot be removed; both are tried.
pub fn clear(store: &Store, id: &str) -> Result<(), Error> {
    let always = store.remove(&file(id, always::FILE));
    let away = store.remove(&file(id, away::FILE));
    always.and(away)
}

/// Shuts the lock of the relay `id`, or of every relay when None: every file first, then the line. Where the
/// further relays cannot be listed, the first's and those that were found are shut before that is said.
///
/// # Errors
/// [`Error::Unrecorded`] when it is shut and the audit log could not be written; a file that cannot be
/// removed or a folder that cannot be read, after all the others were tried.
pub fn shut(store: &Store, id: Option<&str>, by: &str, now: Now) -> Result<(), Error> {
    let (all, mut done) = match id {
        Some(id) => (vec![id.to_owned()], Ok(())),
        None => relays::places(store.dir()),
    };
    for one in &all {
        done = done.and(clear(store, one));
    }
    let mut record = Record::new(now, SHUT);
    record.by = Some(by);
    record.relay = id;
    let said = recorded(store, &record);
    done.and(said) // one that stands open is told before a line that is missing
}

/// Writes the line of what was taken away already.
///
/// # Errors
/// [`Error::Unrecorded`].
pub fn recorded(store: &Store, record: &Record<'_>) -> Result<(), Error> {
    audit::write(store, record).map_err(|e| Error::Unrecorded(e.to_string()))
}
