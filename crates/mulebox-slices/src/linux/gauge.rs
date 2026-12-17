//! The kernel's readings for press.rs: a slot's wait for a core from its slice's `cpu.pressure`,
//! and the node's idle cores from `/proc/stat`, between two calls.

use std::fs;
use std::path::PathBuf;
use std::time::{Duration, Instant};

use crate::names::PARENT;
use crate::press::Gauge;

const CGROUP: &str = "/sys/fs/cgroup";
const STAT: &str = "/proc/stat";
/// The shortest span idle cores are measured over: every slot's `level` comes within moments of
/// the others', each round.
const SPAN: Duration = Duration::from_secs(2);

/// Reads the real files; keeps the last `/proc/stat` sample.
#[derive(Default)]
pub struct Kernel {
    /// When, and idle and total jiffies of all CPUs, at the last sample.
    last: Option<(Instant, u64, u64)>,
    /// Idle cores between the last two samples.
    idle: Option<f64>,
}

impl Gauge for Kernel {
    fn waiting_pct(&mut self, slice: &str) -> Option<f64> {
        let path: PathBuf = [CGROUP, PARENT, slice, "cpu.pressure"].iter().collect();
        some_avg10(&fs::read_to_string(path).ok()?)
    }

    fn idle_cores(&mut self) -> Option<f64> {
        if self.last.is_some_and(|(at, _, _)| at.elapsed() < SPAN) {
            return self.idle;
        }
        let (idle, total, cpus) = jiffies(&fs::read_to_string(STAT).ok()?)?;
        let before = self.last.replace((Instant::now(), idle, total));
        self.idle = before.and_then(|(_, idle0, total0)| {
            let spent = total.checked_sub(total0).filter(|t| *t > 0)?;
            #[allow(clippy::cast_precision_loss)] // jiffies over seconds: far under 2^52
            Some(cpus as f64 * idle.saturating_sub(idle0) as f64 / spent as f64)
        });
        self.idle
    }
}

/// `some avg10=12.34 ...` of a pressure file.
#[must_use]
pub fn some_avg10(text: &str) -> Option<f64> {
    let line = text.lines().find(|l| l.starts_with("some "))?;
    let value = line
        .split_whitespace()
        .find_map(|w| w.strip_prefix("avg10="))?;
    value.parse().ok()
}

/// Idle (idle and iowait) and total jiffies of the `cpu` line, and the number of `cpuN` lines.
#[must_use]
pub fn jiffies(text: &str) -> Option<(u64, u64, usize)> {
    let mut lines = text.lines();
    let first = lines.next()?.strip_prefix("cpu ")?;
    let fields: Vec<u64> = first
        .split_whitespace()
        .map(str::parse)
        .collect::<Result<_, _>>()
        .ok()?;
    // user nice system idle iowait irq softirq steal (guest time is inside user already)
    let total = fields.iter().take(8).sum();
    let idle = fields.get(3)? + fields.get(4).copied().unwrap_or(0);
    let cpus = text
        .lines()
        .filter(|l| l.starts_with("cpu") && l.as_bytes().get(3).is_some_and(u8::is_ascii_digit))
        .count();
    Some((idle, total, cpus))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_some_avg10() {
        let text = "some avg10=44.73 avg60=12.00 avg300=3.00 total=123\n\
                    full avg10=1.00 avg60=0.00 avg300=0.00 total=4\n";
        assert_eq!(some_avg10(text), Some(44.73));
        assert_eq!(some_avg10("full avg10=1.00\n"), None);
    }

    #[test]
    fn reads_jiffies() {
        let text = "cpu  100 0 50 800 50 0 0 0 0 0\ncpu0 50 0 25 400 25 0 0 0 0 0\n\
                    cpu1 50 0 25 400 25 0 0 0 0 0\nintr 1 2\n";
        assert_eq!(jiffies(text), Some((850, 1000, 2)));
    }
}
