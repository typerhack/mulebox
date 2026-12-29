//! What a relay that makes things up may cost (design.md, Several relays, What a security review added). Whatever it
//! announces is refused before a certificate is seen, but each refusal is a line on the disk and in the journal:
//! of one kind and one relay there is a line in [`EVERY`] at most, with how many it stands for. A relay with
//! [`MOST`] failed connections in [`WITHIN`] is not listened to for [`REST`], and no other relay is touched.

use std::collections::HashMap;
use std::sync::{Mutex, PoisonError};
use std::time::{Duration, Instant};

pub const EVERY: Duration = Duration::from_secs(10);
const WITHIN: Duration = Duration::from_mins(1);
/// Well over what a machine on a bad network gives: it waits longer after each try.
pub const MOST: u32 = 30;
const REST: Duration = Duration::from_mins(1);
const DAY: Duration = Duration::from_hours(24);
pub const TOKENS: u32 = 24;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Kind {
    /// An accept connection that ended with no certificate that may come in.
    Failed,
    /// An announcement that was refused at once.
    Announced,
}

#[derive(Default)]
struct Told {
    last: Option<Instant>,
    /// Those since, not told yet.
    more: u32,
}

#[derive(Default)]
struct Failing {
    since: Option<Instant>,
    count: u32,
    rests: Option<Instant>,
}

#[derive(Default)]
struct Inner {
    told: HashMap<(Kind, String), Told>,
    failing: HashMap<String, Failing>,
    /// By device: since when, and how many relay tokens it was given.
    given: HashMap<String, (Instant, u32)>,
}

#[derive(Default)]
pub struct Flood(Mutex<Inner>);

impl Flood {
    fn with<T>(&self, what: impl FnOnce(&mut Inner) -> T) -> T {
        what(&mut self.0.lock().unwrap_or_else(PoisonError::into_inner))
    }

    /// Whether a line of `kind` about `whom` may be written now, and for how many it stands. The others are
    /// counted, and told with the next one, or with this one when it is told whatever came before (`always`).
    pub fn line(&self, kind: Kind, whom: &str, always: bool, now: Instant) -> Option<u32> {
        self.with(|inner| {
            let told = inner.told.entry((kind, whom.to_owned())).or_default();
            told.more = told.more.saturating_add(1);
            if !always && told.last.is_some_and(|at| now - at < EVERY) {
                return None;
            }
            told.last = Some(now);
            Some(std::mem::take(&mut told.more))
        })
    }

    /// One more failed connection of `relay`. Whether it is not listened to from now on.
    pub fn failed(&self, relay: &str, now: Instant) -> bool {
        self.with(|inner| {
            let of = inner.failing.entry(relay.to_owned()).or_default();
            if of.since.is_none_or(|at| now - at >= WITHIN) {
                (of.since, of.count) = (Some(now), 0);
            }
            of.count += 1;
            if of.count < MOST {
                return false;
            }
            (of.since, of.count, of.rests) = (None, 0, Some(now + REST));
            true
        })
    }

    /// Whether `device` may be given `count` new relay tokens from away, all or none: each writes a line in the audit
    /// log, which is never cut, so a paired machine that asks for ever gets [`TOKENS`] a day. Counted anew when the
    /// service starts, which no device can bring about by asking.
    pub fn may_give(&self, device: &str, count: u32, now: Instant) -> bool {
        self.with(|inner| {
            let given = inner.given.entry(device.to_owned()).or_insert((now, 0));
            if now - given.0 >= DAY {
                *given = (now, 0);
            }
            let all = given.1.saturating_add(count);
            if all > TOKENS {
                return false;
            }
            given.1 = all;
            true
        })
    }

    #[must_use]
    pub fn rests(&self, relay: &str, now: Instant) -> bool {
        self.with(|inner| {
            let of = inner.failing.get(relay);
            of.and_then(|of| of.rests).is_some_and(|end| now < end)
        })
    }
}

/// `why`, with how many it stands for.
#[must_use]
pub fn counted(why: &str, count: u32) -> String {
    if count > 1 {
        format!("{why} (the last of {count} since the line before)")
    } else {
        why.to_owned()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_relay_has_one_line_in_ten_seconds_with_a_count() {
        let (flood, mut now) = (Flood::default(), Instant::now());
        assert_eq!(flood.line(Kind::Failed, "a", false, now), Some(1));
        for _ in 0..500 {
            assert_eq!(flood.line(Kind::Failed, "a", false, now), None);
        }
        assert_eq!(
            flood.line(Kind::Failed, "b", false, now),
            Some(1),
            "another relay"
        );
        now += EVERY;
        assert_eq!(flood.line(Kind::Failed, "a", false, now), Some(501));
    }

    #[test]
    fn one_that_fails_too_often_rests_and_is_heard_again() {
        let (flood, mut now) = (Flood::default(), Instant::now());
        for _ in 1..MOST {
            assert!(!flood.failed("a", now));
        }
        assert!(!flood.rests("a", now));
        assert!(flood.failed("a", now));
        assert!(flood.rests("a", now) && !flood.rests("b", now));
        now += REST;
        assert!(!flood.rests("a", now));
        // Now and then, as a bad network gives, never adds up.
        for _ in 0..200 {
            assert!(!flood.failed("b", now));
            now += Duration::from_secs(5);
        }
    }

    #[test]
    fn new_tokens_from_away_are_so_many_a_day() {
        let (flood, mut now) = (Flood::default(), Instant::now());
        assert!((1..TOKENS).all(|_| flood.may_give("alice-laptop", 1, now)));
        assert!(!flood.may_give("alice-laptop", 2, now), "one is left");
        assert!(flood.may_give("alice-laptop", 1, now));
        assert!(!flood.may_give("alice-laptop", 1, now) && flood.may_give("bob-desktop", 2, now));
        now += DAY;
        assert!(flood.may_give("alice-laptop", 2, now));
    }
}
