//! The service's bounds that are not one request's: how many take a share at once (a `Gate`,
//! whose `Pass` gives its place back when dropped, on every path, a panic's unwinding included)
//! and how often (a `Rate`, a fixed window).

use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, Instant};

/// At most `max` holders at once.
#[derive(Clone)]
pub struct Gate {
    taken: Arc<AtomicUsize>,
    max: usize,
}

/// A place taken in a `Gate`, given back when dropped.
pub struct Pass(Arc<AtomicUsize>);

impl Gate {
    #[must_use]
    pub fn new(max: usize) -> Self {
        Self {
            taken: Arc::new(AtomicUsize::new(0)),
            max,
        }
    }

    /// A place, or `None` when all are taken.
    #[must_use]
    pub fn try_take(&self) -> Option<Pass> {
        let max = self.max;
        self.taken
            .try_update(Ordering::SeqCst, Ordering::SeqCst, |n| {
                (n < max).then_some(n + 1)
            })
            .ok()
            .map(|_| Pass(Arc::clone(&self.taken)))
    }

    /// Places taken now.
    #[must_use]
    pub fn taken(&self) -> usize {
        self.taken.load(Ordering::SeqCst)
    }
}

impl Drop for Pass {
    fn drop(&mut self) {
        self.0.fetch_sub(1, Ordering::SeqCst);
    }
}

/// At most `most` events in each `window`.
pub struct Rate {
    most: u32,
    window: Duration,
    start: Option<Instant>,
    used: u32,
}

impl Rate {
    #[must_use]
    pub fn new(most: u32, window: Duration) -> Self {
        Self {
            most,
            window,
            start: None,
            used: 0,
        }
    }

    /// Whether one more event at `now` is within the rate; counts it if so.
    pub fn allow(&mut self, now: Instant) -> bool {
        if self
            .start
            .is_none_or(|s| now.saturating_duration_since(s) >= self.window)
        {
            self.start = Some(now);
            self.used = 0;
        }
        if self.used < self.most {
            self.used += 1;
            true
        } else {
            false
        }
    }
}

#[cfg(test)]
mod tests {
    use std::time::{Duration, Instant};

    use super::{Gate, Rate};

    #[test]
    fn a_gate_gives_its_place_back_on_every_path() {
        let gate = Gate::new(2);
        let a = gate.try_take().unwrap();
        let _b = gate.try_take().unwrap();
        assert!(gate.try_take().is_none());
        drop(a);
        assert_eq!(gate.taken(), 1);
        let inner = gate.clone();
        let panicked = std::thread::spawn(move || {
            let _held = inner.try_take().unwrap();
            panic!("a connection that panics");
        })
        .join();
        assert!(panicked.is_err());
        assert_eq!(gate.taken(), 1, "the panicking holder gave its place back");
    }

    #[test]
    fn a_rate_allows_its_most_per_window() {
        let mut rate = Rate::new(3, Duration::from_secs(1));
        let t = Instant::now();
        assert_eq!((0..5).map(|_| rate.allow(t)).filter(|a| *a).count(), 3);
        assert!(rate.allow(t + Duration::from_secs(1)));
    }
}
