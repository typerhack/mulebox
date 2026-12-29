//! When a relay stops by itself, as it says while the line stands. Each word taken is a write of the status, so
//! a relay that says it all the time is heard now and then.

use std::time::Duration;

use super::hello::Ends;

/// How often a relay's word is passed on at most.
pub const UNTIL_EVERY: Duration = Duration::from_secs(5);

/// What the relay says of its end, passed on when it changed and no more often than [`UNTIL_EVERY`].
pub struct Until {
    told: Ends,
    last: Ends,
    from: tokio::time::Instant,
    every: Duration,
}

impl Until {
    #[must_use]
    pub fn new(ends: Ends, every: Duration) -> Self {
        Self {
            told: ends,
            last: ends,
            from: tokio::time::Instant::now(),
            every,
        }
    }

    pub fn heard(&mut self, ends: Ends) {
        self.last = ends;
    }

    /// Waits until there is something new to tell, and gives it. Safe to cancel.
    pub async fn due(&mut self) -> Ends {
        if self.last == self.told {
            return std::future::pending().await;
        }
        tokio::time::sleep_until(self.from).await;
        self.told = self.last;
        self.from = tokio::time::Instant::now() + self.every;
        self.told
    }
}

#[cfg(test)]
mod tests {
    use super::{Ends, Until};
    use std::time::Duration;

    #[tokio::test]
    async fn a_relay_that_talks_of_its_end_all_the_time_is_heard_now_and_then() {
        let every = Duration::from_millis(200);
        let mut until = Until::new(Ends::Never, every);
        let (mut told, begun) = (0, tokio::time::Instant::now());
        for n in 0..100 {
            until.heard(Ends::At(n));
            let wait = Duration::from_millis(10);
            if tokio::time::timeout(wait, until.due()).await.is_ok() {
                told += 1;
            }
        }
        let most = begun.elapsed().as_millis() / every.as_millis() + 1;
        assert!((2..=most).contains(&told), "{told} of {most}");
        // The last word is told in the end, and the same one again is not.
        until.heard(Ends::At(700));
        assert_eq!(until.due().await, Ends::At(700));
        until.heard(Ends::At(700));
        assert!(tokio::time::timeout(every * 2, until.due()).await.is_err());
    }
}
