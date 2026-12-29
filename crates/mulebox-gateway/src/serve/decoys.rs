//! The decoys while the service runs (decoy.rs): what of them each relay is told, and their uses counted.
//!
//! A relay may announce as many uses as it likes, true or not. Each is one more in a number: the file is
//! written once in [`EVERY`] at most, however fast they come, and the audit log and the journal get a line at once, then ever more
//! rarely while it goes on, from a minute to an hour apart.

use std::collections::{BTreeMap, BTreeSet};
use std::net::IpAddr;
use std::sync::{Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

use mulebox_relay::wire::{DeviceToken, close};

use super::state::Snapshot;
use super::{Shared, log};
use crate::audit::{self, Record};
use crate::decoy::{self, Used};
use crate::{Error, Now};

/// The status is written as often (status.rs), and then what came between.
const EVERY: Duration = Duration::from_secs(5);
const LINE_EVERY: Duration = Duration::from_mins(1);
const LINE_MOST: Duration = Duration::from_hours(1);

#[derive(Default)]
struct One {
    used: Used,
    /// The first use that is not written yet.
    fresh: Option<Now>,
    /// How many are written.
    kept: u64,
    kept_at: Option<Instant>,
    line_at: Option<Instant>,
    line_gap: Duration,
}

fn due(one: &One) -> bool {
    one.kept_at.is_none_or(|at| at.elapsed() >= EVERY)
}

#[derive(Default)]
struct Inner {
    uses: BTreeMap<String, One>,
    /// Those a relay would not take (`refused`).
    refused: BTreeSet<(String, String)>,
}

#[derive(Default)]
pub struct Decoys(Mutex<Inner>);

impl Decoys {
    fn lock(&self) -> MutexGuard<'_, Inner> {
        self.0.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// What the relay `id` is told: its devices' tokens, and its decoy, if there is one, among them.
    pub fn listed(&self, snap: &Snapshot, id: &str) -> (Vec<DeviceToken>, Option<DeviceToken>) {
        let mut tokens = snap.tokens(id);
        let decoy = self.token(snap, id, &tokens);
        tokens.extend(decoy.clone());
        (tokens, decoy)
    }

    /// None the relay refused before, nor one whose hash is a device's, which comes first.
    fn token(&self, snap: &Snapshot, id: &str, devices: &[DeviceToken]) -> Option<DeviceToken> {
        let hash = snap.relay(id)?.config.decoy.clone()?;
        let taken = devices.iter().any(|t| t.hash == hash)
            || (self.lock().refused).contains(&(id.to_owned(), hash.clone()));
        (!taken).then(|| DeviceToken {
            id: decoy::LABEL.to_owned(),
            hash,
        })
    }

    /// The relay closed the line with `code` while it had `decoy`. One that would not take the list, as when
    /// another home gave the same hash or it takes no more tokens, is told no decoy from now on: it never
    /// costs the line.
    pub fn closed(&self, id: &str, decoy: Option<&DeviceToken>, code: u16) {
        let Some(decoy) = decoy.filter(|_| code == close::POLICY) else {
            return;
        };
        let one = (id.to_owned(), decoy.hash.clone());
        self.lock().refused.insert(one);
        log::say("the relay may not have taken the decoy: it is left out until the next start");
    }
}

impl Shared {
    /// The relay `id` says that somebody at `from` showed its decoy. False when it has none.
    pub fn decoy_used(&self, id: &str, from: &str) -> bool {
        let snap = self.snapshot.borrow().clone();
        let Some(hash) = snap.relay(id).and_then(|r| r.config.decoy.as_ref()) else {
            return false;
        };
        let now = self.now();
        let mut inner = self.decoys.lock();
        let one = inner.uses.entry(id.to_owned()).or_default();
        if one.used.hash != *hash {
            let used = decoy::used(&self.dir, id, hash).unwrap_or_else(|| Used {
                hash: hash.clone(),
                ..Used::default()
            });
            *one = One {
                kept: used.count,
                used,
                ..One::default()
            };
        }
        one.used.count = one.used.count.saturating_add(1);
        one.used.last = now;
        // An address or nothing: the relay's words are not put before the owner.
        one.used.from = from.parse::<IpAddr>().ok().map(|ip| ip.to_string());
        one.fresh.get_or_insert(now);
        if due(one) {
            self.keep(id, one);
        }
        true
    }

    /// Writes the uses that are not written yet: those whose time has come, or all of them (`last`).
    pub fn keep_decoys(&self, last: bool) {
        let snap = self.snapshot.borrow().clone();
        let mut inner = self.decoys.lock();
        // A store that does not read now removes nothing.
        inner.uses.retain(|id, one| {
            let relay = snap.relay(id).and_then(|r| r.config.decoy.as_ref());
            snap.broken.is_some() || relay == Some(&one.used.hash)
        });
        for (id, one) in &mut inner.uses {
            if one.fresh.is_some() && (last || due(one)) {
                self.keep(id, one);
            }
        }
    }

    fn keep(&self, id: &str, one: &mut One) {
        one.kept_at = Some(Instant::now());
        let Some(fresh) = one.fresh else { return };
        if one.kept <= decoy::seen(&self.dir, id, &one.used.hash) {
            one.used.first = fresh;
        }
        if let Err(e) = decoy::keep(&self.dir, id, &one.used).and_then(|()| self.line(id, one)) {
            log::say(&format!("a use of the decoy could not be written: {e}"));
            return;
        }
        (one.kept, one.fresh) = (one.used.count, None);
    }

    /// The line in the audit log and the journal, when one is due.
    fn line(&self, id: &str, one: &mut One) -> Result<(), Error> {
        let since = one.line_at.map(|at| at.elapsed());
        if since.is_some_and(|since| since < one.line_gap) {
            return Ok(());
        }
        one.line_gap = if since.is_some_and(|since| since < one.line_gap * 2) {
            (one.line_gap * 2).min(LINE_MOST)
        } else {
            LINE_EVERY
        };
        one.line_at = Some(Instant::now());
        let from = one.used.from.as_deref().unwrap_or("an unknown address");
        let detail = format!("{} in all, the last from {from}", one.used.count);
        let mut record = Record::new(one.used.last, "decoy_used");
        record.detail = Some(&detail);
        record.relay = Some(id);
        let name = (self.snapshot.borrow().relay(id)).map(crate::relays::Relay::name);
        log::say(&format!(
            "the decoy token on the VPS of {} was used: {detail}",
            name.as_deref().unwrap_or("a relay")
        ));
        audit::append(&self.dir, &record)
    }
}
