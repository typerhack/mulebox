//! The requests log (design.md, Audit log): one JSON line per session and per request from away in
//! `requests.jsonl`, beside the pairing log: when, which device, which message, which project,
//! the snapshot's digest, and how it went; never a payload, a token or a key. And one line per
//! session on stderr, for the service's journal.

use std::path::Path;
use std::sync::{Mutex, PoisonError};

use serde::Serialize;

use crate::store::{append_line, write_whole};
use crate::{Error, Now, audit_read};

pub const FILE: &str = "requests.jsonl";

#[derive(Serialize, Default)]
pub struct Line<'a> {
    pub at: Now,
    pub event: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub device: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub fingerprint: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub from: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub op: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub message: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub project: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub digest: Option<&'a str>,
    /// `done`, `refused` or `broken`.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub outcome: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub exit: Option<i32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<&'a str>,
    /// The relay a session came by, named once there are several.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub relay: Option<&'a str>,
}

/// The log is cut to its newest [`KEPT`] once it is longer than [`LONGEST`]: more than one answer reads of it
/// (`audit_read.rs`, `TAIL_BYTES`), and all it ever takes of the disk.
const LONGEST: u64 = 16 * 1024 * 1024;
const KEPT: u64 = 8 * 1024 * 1024;

/// One line, or one cut, at a time: a line written during a cut would be lost.
static WRITING: Mutex<()> = Mutex::new(());

/// Appends `line`, and cuts a log that grew over `longest` to its newest `kept` bytes, from a whole line on.
fn append(dir: &Path, text: &str, longest: u64, kept: u64) -> Result<(), Error> {
    let _one = WRITING.lock().unwrap_or_else(PoisonError::into_inner);
    append_line(dir, FILE, text)?;
    let path = dir.join(FILE);
    if std::fs::metadata(&path)?.len() <= longest {
        return Ok(());
    }
    let newest = audit_read::tail(&path, kept)?.unwrap_or_default();
    write_whole(dir, FILE, &newest)
}

/// Appends `line`; a log that cannot be written is said on stderr, and the request goes on (the
/// node's own history keeps every job).
pub fn write(dir: &Path, line: &Line<'_>) {
    let text = serde_json::to_string(line).unwrap_or_default();
    if let Err(e) = append(dir, &text, LONGEST, KEPT) {
        say(&format!("the requests log could not be written: {e}"));
    }
}

/// One line of the service's journal.
pub fn say(line: &str) {
    eprintln!("mulebox-gateway: {line}");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_long_log_keeps_its_newest_whole_lines() {
        let dir = std::env::temp_dir().join(format!("mulebox-log-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        for n in 0..1000 {
            append(&dir, &format!("line {n:04}"), 1000, 500).unwrap();
            assert!(std::fs::metadata(dir.join(FILE)).unwrap().len() <= 1000);
        }
        let text = std::fs::read_to_string(dir.join(FILE)).unwrap();
        assert!(text.lines().all(|l| l.len() == 9), "{text}");
        assert!(text.ends_with("line 0999\n") && text.lines().count() >= 49);
        std::fs::remove_dir_all(&dir).unwrap();
        const { assert!(KEPT >= audit_read::TAIL_BYTES) }
    }
}
