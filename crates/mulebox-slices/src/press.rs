//! Holding the others back while a boosted slot is short of CPU (M16.14, design.md, A boost that
//! reaches every part of a job, Others yield).
//!
//! The idle weight of a yielding slot (systemd.rs, `YIELD_CPU`) runs it only on time no other
//! slice wants, but a job that never sleeps fills every gap a boosted job leaves while it starts
//! short processes: on a real node a boosted `date` loop got 2.7 cores against 3.8 for a yielding
//! busy loop, waiting for a core 44% of the time. So while the boosted slot waits for a core, the
//! others are also capped (`CPUQuotaPerSecUSec`, the slice's `cpu.max`) to `CAP_US` each; once it
//! no longer waits and a core sits idle, the cap lifts, so cores are never left idle for long.
//!
//! The service decides on each `level` request (the worker sends every slot's level each round),
//! from the kernel's readings (`Gauge`, linux/gauge.rs), never from the caller's words.

/// A yielding slot's cap while pressed: one core (`CPUQuotaPerSecUSec`).
pub const CAP_US: u64 = 1_000_000;
/// No cap (`CPUQuotaPerSecUSec=infinity`).
pub const NO_CAP: u64 = u64::MAX;
/// The boosted slot's wait for a core, in percent of the last 10 s, from which the others are
/// capped: as `common/boost_use.py`'s `WAITING_FEW_PCT`, under which a job gets what it asks.
pub const WAITING_PCT: f64 = 10.0;
/// Idle cores on the node from which a cap no longer needed is lifted.
pub const IDLE_CORES: f64 = 1.0;

/// What the kernel says, read when asked.
pub trait Gauge {
    /// How much of the last 10 s a task of `slice` waited for a core (`cpu.pressure`'s `some
    /// avg10`); `None` when not read.
    fn waiting_pct(&mut self, slice: &str) -> Option<f64>;
    /// Cores idle on the node over the last few seconds; `None` before two readings or when not
    /// read.
    fn idle_cores(&mut self) -> Option<f64>;
}

/// A gauge that reads nothing: the others are never capped (tests, and a node without
/// pressure information).
pub struct Blind;

impl Gauge for Blind {
    fn waiting_pct(&mut self, _slice: &str) -> Option<f64> {
        None
    }

    fn idle_cores(&mut self) -> Option<f64> {
        None
    }
}

/// Whether the others are capped now, given whether they were, the boosted slots' longest wait
/// for a core, and the node's idle cores. Capped as soon as the boosted one waits; lifted only
/// once it waits no more and a core is idle (while capped it rarely waits, so its wait alone
/// would lift the cap every other round). Nothing read lifts it: a cap is never kept blind.
#[must_use]
pub fn decide(capped: bool, waiting: Option<f64>, idle: Option<f64>) -> bool {
    let short = waiting.is_some_and(|w| w >= WAITING_PCT);
    if !capped {
        return short;
    }
    let spare = idle.is_some_and(|i| i >= IDLE_CORES);
    short || (!spare && waiting.is_some())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn capped_once_the_boosted_slot_waits() {
        assert!(!decide(false, Some(9.9), Some(0.0)));
        assert!(decide(false, Some(10.0), Some(3.0)));
        assert!(!decide(false, None, None), "nothing read: never capped");
    }

    #[test]
    fn lifted_only_when_it_waits_no_more_and_a_core_is_idle() {
        assert!(
            decide(true, Some(2.0), Some(0.4)),
            "no core idle: it may still want them"
        );
        assert!(decide(true, Some(30.0), Some(4.0)), "still waiting");
        assert!(!decide(true, Some(0.5), Some(1.5)), "quiet and a core idle");
        assert!(!decide(true, None, Some(0.0)), "its wait not read: lifted");
    }
}
