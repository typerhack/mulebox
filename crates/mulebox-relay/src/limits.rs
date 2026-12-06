//! The relay's limits: counts per minute (new connections per token, refusals per address) and a
//! byte budget per device token (design.md, The relay, Limits per token).

use std::collections::HashMap;
use std::sync::Mutex;
use std::time::{Duration, Instant};

const MINUTE: Duration = Duration::from_mins(1);
/// Past this many keys, those whose minute is over are dropped, so a scan cannot grow the map.
const PRUNE_AT: usize = 4096;

/// Counts per key in fixed one-minute windows.
pub struct PerMinute {
    limit: u32,
    seen: HashMap<String, (Instant, u32)>,
}

impl PerMinute {
    #[must_use]
    pub fn new(limit: u32) -> Self {
        Self {
            limit,
            seen: HashMap::new(),
        }
    }

    /// Counts one for `key`; false once its minute's limit is passed.
    pub fn count(&mut self, key: &str, now: Instant) -> bool {
        if self.seen.len() >= PRUNE_AT {
            self.seen
                .retain(|_, (start, _)| now.duration_since(*start) < MINUTE);
        }
        let entry = self.seen.entry(key.to_owned()).or_insert((now, 0));
        if now.duration_since(entry.0) >= MINUTE {
            *entry = (now, 0);
        }
        entry.1 = entry.1.saturating_add(1);
        entry.1 <= self.limit
    }

    /// Whether `key` has passed its minute's limit, without counting.
    #[must_use]
    pub fn over(&self, key: &str, now: Instant) -> bool {
        self.seen
            .get(key)
            .is_some_and(|(start, n)| now.duration_since(*start) < MINUTE && *n > self.limit)
    }
}

/// A byte budget: `rate` bytes a second, up to one second's worth saved up. Taking more than
/// there is borrows from the future; the taker then waits until the debt is paid.
pub struct Bucket {
    rate: f64,
    state: Mutex<(f64, Instant)>,
}

impl Bucket {
    #[must_use]
    pub fn new(rate: u64, now: Instant) -> Self {
        #[allow(clippy::cast_precision_loss)] // a byte rate is far below 2^52
        let rate = rate.max(1) as f64;
        Self {
            rate,
            state: Mutex::new((rate, now)),
        }
    }

    /// Takes `bytes` at `now` and says how long to wait before passing them on.
    pub fn take(&self, bytes: usize, now: Instant) -> Duration {
        let mut state = self
            .state
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        let (ref mut level, ref mut last) = *state;
        let since = now.saturating_duration_since(*last).as_secs_f64();
        *last = now.max(*last);
        #[allow(clippy::cast_precision_loss)]
        let wanted = bytes as f64;
        *level = (*level + since * self.rate).min(self.rate) - wanted;
        if *level >= 0.0 {
            Duration::ZERO
        } else {
            Duration::from_secs_f64(-*level / self.rate)
        }
    }

    /// Takes `bytes` and waits as long as the budget asks.
    pub async fn spend(&self, bytes: usize) {
        let wait = self.take(bytes, Instant::now());
        if !wait.is_zero() {
            tokio::time::sleep(wait).await;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Bucket, MINUTE, PerMinute};
    use std::time::{Duration, Instant};

    #[test]
    fn a_minute_holds_its_limit_then_starts_again() {
        let mut book = PerMinute::new(2);
        let t = Instant::now();
        assert!(book.count("a", t));
        assert!(book.count("a", t));
        assert!(!book.count("a", t));
        assert!(book.over("a", t));
        assert!(book.count("b", t));
        assert!(book.count("a", t + MINUTE));
        assert!(!book.over("a", t + MINUTE));
    }

    #[test]
    fn a_bucket_lets_a_second_through_then_paces() {
        let t = Instant::now();
        let bucket = Bucket::new(1000, t);
        assert_eq!(bucket.take(1000, t), Duration::ZERO);
        let wait = bucket.take(500, t);
        assert!((wait.as_secs_f64() - 0.5).abs() < 1e-6, "{wait:?}");
        // after a full second the debt of 500 is paid and 500 more are there
        assert_eq!(bucket.take(500, t + Duration::from_secs(1)), Duration::ZERO);
        // saving up stops at one second's worth
        let later = t + Duration::from_secs(60);
        assert_eq!(bucket.take(1000, later), Duration::ZERO);
        assert!(bucket.take(1, later) > Duration::ZERO);
    }
}
