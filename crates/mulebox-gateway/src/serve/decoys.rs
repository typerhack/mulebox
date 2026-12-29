//! The decoys while the service runs (decoy.rs): what of them each relay is told, and their uses counted.
//!
//! A relay may announce as many uses as it likes, true or not. Each is one more in a number: the file is
//! written once in [`EVERY`] at most, however fast they come, and the audit log and the journal get a line at once, then ever more
//! rarely, from a minute to an hour apart, until nothing came for an hour ([`Pace`]).

use std::collections::{BTreeMap, BTreeSet};
use std::net::IpAddr;
use std::sync::{Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

use mulebox_relay::wire::{DeviceToken, FromHome, MAX_CONTROL, close};

use super::state::Snapshot;
use super::{Shared, log};
use crate::audit::{self, Record};
use crate::decoy::{self, Used};
use crate::{Error, Now};

/// The status is written as often (status.rs), and then what came between.
const EVERY: Duration = Duration::from_secs(5);
const LINE_EVERY: Duration = Duration::from_mins(1);
const LINE_MOST: Duration = Duration::from_hours(1);

/// When the next line is due: at once, then each gap twice the one before. Only an hour with no use at all begins
/// anew, or a relay that stops now and then would fill the logs.
#[derive(Default)]
struct Pace {
    heard: Option<Instant>,
    line: Option<Instant>,
    gap: Duration,
}

impl Pace {
    fn heard(&mut self, now: Instant) {
        let quiet = self.heard.is_none_or(|at| now - at >= LINE_MOST);
        if quiet {
            (self.line, self.gap) = (None, Duration::ZERO);
        }
        self.heard = Some(now);
    }

    fn due(&mut self, now: Instant) -> bool {
        if self.line.is_some_and(|at| now - at < self.gap) {
            return false;
        }
        self.gap = (self.gap * 2).clamp(LINE_EVERY, LINE_MOST);
        self.line = Some(now);
        true
    }
}

#[derive(Default)]
struct One {
    used: Used,
    /// The first use that is not written yet.
    fresh: Option<Now>,
    /// How many are written.
    kept: u64,
    kept_at: Option<Instant>,
    pace: Pace,
}

fn due(one: &One) -> bool {
    one.kept_at.is_none_or(|at| at.elapsed() >= EVERY)
}

/// Whether the message with the list of `devices` and `decoy` is one a relay takes (mulebox-relay, control.rs).
fn fits(devices: &[DeviceToken], decoy: &DeviceToken) -> bool {
    let tokens = devices.iter().chain([decoy]).cloned().collect();
    let text = serde_json::to_string(&FromHome::Devices { tokens });
    text.is_ok_and(|text| text.len() <= MAX_CONTROL)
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

    /// Whether the relay `id` has a decoy that it is not told ([`Decoys::closed`]).
    pub fn left_out(&self, snap: &Snapshot, id: &str) -> bool {
        let has = snap.relay(id).is_some_and(|r| r.config.decoy.is_some());
        has && self.token(snap, id, &snap.tokens(id)).is_none()
    }

    /// None the relay refused before, nor one whose hash is a device's, which comes first, nor one that would make
    /// the list longer than a relay takes: it closes that line each time.
    fn token(&self, snap: &Snapshot, id: &str, devices: &[DeviceToken]) -> Option<DeviceToken> {
        let hash = snap.relay(id)?.config.decoy.clone()?;
        let taken = devices.iter().any(|t| t.hash == hash)
            || (self.lock().refused).contains(&(id.to_owned(), hash.clone()));
        let decoy = DeviceToken {
            id: decoy::LABEL.to_owned(),
            hash,
        };
        (!taken && fits(devices, &decoy)).then_some(decoy)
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
        one.pace.heard(Instant::now());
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
        for relay in &snap.relays {
            let _ = decoy::note(&self.dir, relay); // tried again in a moment
        }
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
        if !one.pace.due(Instant::now()) {
            return Ok(());
        }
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

#[cfg(test)]
mod tests {
    use super::{Decoys, Duration, FromHome, Instant, MAX_CONTROL, Pace, Snapshot};
    use crate::devices::Device;
    use crate::lock::Lock;
    use crate::relay_link::RelayConfig;
    use crate::relays::{FIRST, Relay};

    /// An open relay with a decoy, and `count` trusted devices with names of 59 characters.
    fn many(count: usize) -> Snapshot {
        let mut snap = Snapshot::default();
        for n in 0..count {
            let key = format!("{n:0>64}");
            let device: Device = serde_json::from_value(serde_json::json!({
                "name": format!("{n:0>59}"), "fingerprint": key, "algorithm": "ed25519", "projects": [],
                "paired_at": 0, "last_used": 0, "cert_until": 0, "revoked_at": null, "revoked_why": null,
                "relay_hash": key}))
            .unwrap();
            snap.trusted.insert(key);
            snap.devices.devices.push(device);
        }
        snap.relays.push(Relay {
            id: FIRST.to_owned(),
            config: RelayConfig {
                decoy: Some("d".repeat(64)),
                ..RelayConfig::default()
            },
            lock: Lock::default(),
            open: true,
            broken: None,
        });
        snap
    }

    #[test]
    fn a_list_with_no_room_left_goes_without_the_decoy() {
        let decoys = Decoys::default();
        let length = |snap: &Snapshot| {
            let (tokens, decoy) = decoys.listed(snap, FIRST);
            let text = serde_json::to_string(&FromHome::Devices { tokens }).unwrap();
            (text.len(), decoy.is_some())
        };
        let (full, less) = (many(458), many(457));
        let (long, told) = length(&full);
        assert!((MAX_CONTROL - 100..=MAX_CONTROL).contains(&long), "{long}");
        assert!(!told && decoys.left_out(&full, FIRST), "and says so");
        let (long, told) = length(&less);
        assert!(long <= MAX_CONTROL && told && !decoys.left_out(&less, FIRST));
    }

    /// The lines that uses `every` so often give over a day.
    fn lines(every: Duration) -> usize {
        let (begin, mut pace) = (Instant::now(), Pace::default());
        let uses = (0..).map(|n| every * n);
        uses.take_while(|at| *at < Duration::from_hours(24))
            .filter(|at| {
                pace.heard(begin + *at);
                pace.due(begin + *at)
            })
            .count()
    }

    #[test]
    fn no_rhythm_of_uses_gives_more_than_about_a_line_an_hour() {
        for minutes in [1, 3, 9, 30, 59, 61] {
            let lines = lines(Duration::from_mins(minutes));
            assert!((12..=30).contains(&lines), "{minutes} min: {lines}");
        }
    }

    #[test]
    fn after_a_quiet_hour_it_begins_anew() {
        let (at, mut pace) = (Instant::now(), Pace::default());
        let mut said = |minutes| {
            let now = at + Duration::from_mins(minutes);
            pace.heard(now);
            pace.due(now)
        };
        let all = [0, 1, 2, 3, 63, 64].map(&mut said);
        assert_eq!(all, [true, true, false, true, true, true]);
    }
}
