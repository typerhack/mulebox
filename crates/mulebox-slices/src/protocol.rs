//! Protocol 1: one JSON object a line, at most 1 MiB, each with `v` and `op`.
//!
//! ```text
//! {"v": 1, "op": "hello"}
//! {"v": 1, "op": "open", "slot": "<ULID or runner>", "level": "normal" | "boosted"}
//! {"v": 1, "op": "start", "slot": ..., "kind": "job" | "run" | "listen", "argv": [...],
//!  "cwd": "/abs/path", "runtime_s": 3600 | null}       with three files by SCM_RIGHTS:
//!                                                      the environment, stdout, stderr
//! {"v": 1, "op": "level", "slot": ..., "level": "normal" | "boosted"}
//! {"v": 1, "op": "share", "weight": 10..100}           mulebox.slice's own
//! {"v": 1, "op": "freeze", "slot": ..., "on": true | false}
//! {"v": 1, "op": "close", "slot": ...}
//! {"v": 1, "op": "list"}
//! ```
//!
//! Answers: `{"ok": true, ...}` or `{"ok": false, "code": "slices.<name>", "message": ...}`.
//! Names, levels and weights only from these sets: no other number or name crosses the socket.

use crate::Refusal;
use crate::error::code;
use crate::names::{Kind, Slot};
use crate::systemd::{BOOSTED, NORMAL};
use crate::wire::{Argv, Peek, Wire};
pub use crate::wire::{MAX_ARGV, MAX_ARGV_WORDS};

/// The longest request line, newline included.
pub const MAX_LINE: usize = 1024 * 1024;
/// The largest environment: bytes of the memfd, and names in it (as worker/systemd.py checks).
pub const MAX_ENV_BYTES: u64 = 512 * 1024;
pub const MAX_ENV_NAMES: usize = 512;
/// The longest runtime limit: 7 days.
pub const MAX_RUNTIME_S: u64 = 7 * 24 * 3600;
/// `mulebox.slice`'s weight: from 10 to 100 (design.md, The layout).
pub const SHARE: std::ops::RangeInclusive<u64> = 10..=100;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Level {
    Normal,
    Boosted,
}

impl Level {
    fn parse(s: &str) -> Result<Self, Refusal> {
        match s {
            "normal" => Ok(Self::Normal),
            "boosted" => Ok(Self::Boosted),
            _ => Err(Refusal::new(
                code::BAD_LEVEL,
                "a level is `normal` or `boosted`",
            )),
        }
    }

    /// The slice's cpu.weight and io.weight.
    #[must_use]
    pub fn weight(self) -> u64 {
        match self {
            Self::Normal => NORMAL,
            Self::Boosted => BOOSTED,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Start {
    pub slot: Slot,
    pub kind: Kind,
    pub argv: Vec<String>,
    pub cwd: String,
    pub runtime_s: Option<u64>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Request {
    Hello,
    Open { slot: Slot, level: Level },
    Start(Start),
    Level { slot: Slot, level: Level },
    Share { weight: u64 },
    Freeze { slot: Slot, on: bool },
    Close { slot: Slot },
    List,
}

fn invalid(message: impl Into<String>) -> Refusal {
    Refusal::new(code::REQUEST_INVALID, message)
}

/// The fields each request takes besides `v` and `op`, and those it needs.
fn fields(op: &str) -> Option<(&'static [&'static str], &'static [&'static str])> {
    Some(match op {
        "hello" | "list" => (&[], &[]),
        "open" | "level" => (&["slot", "level"], &["slot", "level"]),
        "start" => (
            &["slot", "kind", "argv", "cwd", "runtime_s"],
            &["slot", "kind", "argv", "cwd"],
        ),
        "share" => (&["weight"], &["weight"]),
        "freeze" => (&["slot", "on"], &["slot", "on"]),
        "close" => (&["slot"], &["slot"]),
        _ => return None,
    })
}

/// The request's `op` and `slot` as sent, for the audit line of a request refused before it was
/// read whole.
#[must_use]
pub fn peek(line: &str) -> (Option<String>, Option<String>) {
    let Ok(peek) = serde_json::from_str::<Peek>(line) else {
        return (None, None);
    };
    let short = |s: Option<String>| s.filter(|s| s.len() <= 64);
    (short(peek.op), short(peek.slot))
}

/// Reads one request line of a protocol in `allowed`.
///
/// # Errors
/// `slices.request_invalid` for a line too long, not JSON or not one of the requests above;
/// `slices.protocol` for a version not allowed; the checks of each request below.
pub fn parse(line: &str, allowed: &[u32]) -> Result<Request, Refusal> {
    if line.len() > MAX_LINE {
        return Err(invalid("a request is at most 1 MiB"));
    }
    let wire: Wire = serde_json::from_str(line).map_err(|e| invalid(e.to_string()))?;
    if !wire
        .v
        .is_some_and(|v| allowed.iter().any(|a| u64::from(*a) == v))
    {
        return Err(Refusal::new(
            code::PROTOCOL,
            format!("`v` must be a protocol this node speaks: {allowed:?}"),
        ));
    }
    let op = wire.op.clone().unwrap_or_default();
    let (takes, needs) = fields(&op).ok_or_else(|| invalid(format!("no request `{op:.32}`")))?;
    let present = wire.present();
    if let Some(extra) = present.iter().find(|f| !takes.contains(f)) {
        return Err(invalid(format!("`{op}` takes no `{extra}`")));
    }
    if let Some(missing) = needs.iter().find(|f| !present.contains(f)) {
        return Err(invalid(format!("`{op}` needs `{missing}`")));
    }
    let slot = || Slot::parse(wire.slot.as_deref().unwrap_or_default());
    let level = || Level::parse(wire.level.as_deref().unwrap_or_default());
    Ok(match op.as_str() {
        "hello" => Request::Hello,
        "list" => Request::List,
        "open" => Request::Open {
            slot: slot()?,
            level: level()?,
        },
        "level" => Request::Level {
            slot: slot()?,
            level: level()?,
        },
        "share" => {
            let weight = wire.weight.unwrap_or_default();
            if !SHARE.contains(&weight) {
                return Err(Refusal::new(
                    code::BAD_WEIGHT,
                    "mulebox.slice's weight is 10 to 100",
                ));
            }
            Request::Share { weight }
        }
        "freeze" => Request::Freeze {
            slot: slot()?,
            on: wire.on.unwrap_or_default(),
        },
        "close" => Request::Close { slot: slot()? },
        _ => start(wire)?,
    })
}

fn start(wire: Wire) -> Result<Request, Refusal> {
    let slot = Slot::parse(wire.slot.as_deref().unwrap_or_default())?;
    let kind = Kind::parse(wire.kind.as_deref().unwrap_or_default())?;
    slot.service(kind)?;
    let Some(Argv::Words(argv)) = wire.argv else {
        return Err(Refusal::new(
            code::ARGV_TOO_LONG,
            "`argv` is at most 256 KiB in at most 4096 words",
        ));
    };
    check_argv(&argv)?;
    let cwd = wire.cwd.unwrap_or_default();
    check_cwd(&cwd)?;
    if wire.runtime_s.is_some_and(|s| s == 0 || s > MAX_RUNTIME_S) {
        return Err(Refusal::new(
            code::RUNTIME_INVALID,
            "`runtime_s` is 1 s to 7 days, or null for none",
        ));
    }
    Ok(Request::Start(Start {
        slot,
        kind,
        argv,
        cwd,
        runtime_s: wire.runtime_s,
    }))
}

fn check_argv(argv: &[String]) -> Result<(), Refusal> {
    if argv.is_empty() || argv[0].is_empty() || argv.iter().any(|a| a.contains('\0')) {
        return Err(Refusal::new(
            code::ARGV_INVALID,
            "`argv` needs a command, and no word may hold a NUL",
        ));
    }
    if argv.iter().map(String::len).sum::<usize>() > MAX_ARGV {
        return Err(Refusal::new(
            code::ARGV_TOO_LONG,
            "`argv` is at most 256 KiB",
        ));
    }
    Ok(())
}

fn check_cwd(cwd: &str) -> Result<(), Refusal> {
    let path = std::path::Path::new(cwd);
    let parent = path
        .components()
        .any(|c| matches!(c, std::path::Component::ParentDir));
    // `%` is refused: a folder of mulebox's never has one, and no specifier can then reach
    // systemd's reading of `WorkingDirectory=` (design.md, step 2).
    if !path.is_absolute() || parent || cwd.contains(['\0', '%']) || cwd.len() > 4096 {
        return Err(Refusal::new(
            code::CWD_INVALID,
            "`cwd` is an absolute path with no `..` and no `%`",
        ));
    }
    Ok(())
}
