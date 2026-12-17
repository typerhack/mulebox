//! The audit: one line per request that changed something or was refused, on the service's
//! stderr, which systemd keeps in the journal under `SYSLOG_IDENTIFIER=mulebox-slices`.
//!
//! It names the peer's pid and uid, the request, the slot, the unit, the outcome and the code.
//! Never a command past its first word, nor anything of the environment: the job's words may
//! carry what the owner would not have in the journal.

use std::time::{Duration, Instant};

use serde_json::{Value, json};

use crate::limits::Rate;

use crate::names::{PARENT, Slot};
use crate::protocol::{Level, Request};

#[derive(Debug, Default, Clone)]
pub struct Entry<'a> {
    pub op: Option<&'a str>,
    pub slot: Option<&'a str>,
    pub unit: Option<&'a str>,
    /// A command's first word only.
    pub command: Option<&'a str>,
}

/// The line for `entry`: `done`, or `refused` with its code (a refusal of systemd's included).
#[must_use]
pub fn line(pid: i32, uid: u32, entry: &Entry<'_>, refused: Option<&str>) -> Value {
    let mut line = json!({
        "pid": pid,
        "uid": uid,
        "op": entry.op,
        "outcome": if refused.is_some() { "refused" } else { "done" },
    });
    let fields = [
        ("slot", entry.slot),
        ("unit", entry.unit),
        ("command", entry.command),
        ("code", refused),
    ];
    for (key, value) in fields {
        if let Some(value) = value {
            line[key] = json!(value);
        }
    }
    line
}

/// A line for what is not a request: a connection refused, a transport that failed, a limit.
/// `peer` is `(pid, uid)` when known.
#[must_use]
pub fn event(peer: Option<(i32, u32)>, code: &str, detail: &str) -> Value {
    let mut line = json!({"outcome": "refused", "code": code, "detail": detail});
    if let Some((pid, uid)) = peer {
        line["pid"] = json!(pid);
        line["uid"] = json!(uid);
    }
    line
}

/// Audit lines kept to a rate, so a caller cannot flood the journal: past `PER_SECOND` lines in
/// a second the rest are counted, and the next line written says how many were left out.
pub struct Auditor {
    rate: Rate,
    suppressed: u64,
}

/// The most audit lines written in a second.
pub const PER_SECOND: u32 = 20;

impl Default for Auditor {
    fn default() -> Self {
        Self {
            rate: Rate::new(PER_SECOND, Duration::from_secs(1)),
            suppressed: 0,
        }
    }
}

impl Auditor {
    /// The lines to write for `line` at `now`: none past the rate, and a count of those left
    /// out before it once the rate allows again.
    pub fn lines(&mut self, line: &Value, now: Instant) -> Vec<String> {
        if !self.rate.allow(now) {
            self.suppressed += 1;
            return Vec::new();
        }
        let mut out = Vec::new();
        if self.suppressed > 0 {
            out.push(format!("audit {}", json!({"suppressed": self.suppressed})));
            self.suppressed = 0;
        }
        out.push(format!("audit {line}"));
        out
    }

    /// Writes `line` to stderr, within the rate.
    pub fn write(&mut self, line: &Value) {
        for out in self.lines(line, Instant::now()) {
            eprintln!("{out}");
        }
    }
}

/// The audit's words for a request: its op, slot, unit and a command's first word.
#[must_use]
pub fn describe(
    request: &Request,
) -> (&'static str, Option<String>, Option<String>, Option<String>) {
    let slot = |s: &Slot| Some(s.as_str().to_owned());
    match request {
        Request::Hello => ("hello", None, None, None),
        Request::List => ("list", None, None, None),
        Request::Open { slot: s, .. } => ("open", slot(s), Some(s.slice()), None),
        Request::Level { slot: s, level } => (
            if *level == Level::Boosted {
                "level boosted"
            } else {
                "level normal"
            },
            slot(s),
            Some(s.slice()),
            None,
        ),
        Request::Share { .. } => ("share", None, Some(PARENT.into()), None),
        Request::Freeze { slot: s, on } => (
            if *on { "freeze" } else { "thaw" },
            slot(s),
            Some(s.slice()),
            None,
        ),
        Request::Close { slot: s } => ("close", slot(s), Some(s.slice()), None),
        Request::Start(start) => (
            "start",
            slot(&start.slot),
            start.slot.service(start.kind).ok(),
            start.argv.first().cloned(),
        ),
    }
}

#[cfg(test)]
mod tests {
    use std::time::{Duration, Instant};

    use serde_json::json;

    use super::{Auditor, PER_SECOND};

    #[test]
    fn a_flood_is_counted_not_written() {
        let mut auditor = Auditor::default();
        let t = Instant::now();
        let written: usize = (0..100)
            .map(|_| auditor.lines(&json!({"op": "open"}), t).len())
            .sum();
        assert_eq!(written, PER_SECOND as usize);
        let next = auditor.lines(&json!({"op": "close"}), t + Duration::from_secs(1));
        assert_eq!(next[0], r#"audit {"suppressed":80}"#);
        assert!(next[1].contains("close"));
    }
}
