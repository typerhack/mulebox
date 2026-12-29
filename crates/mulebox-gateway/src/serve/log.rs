//! The requests log (design.md, Audit log): one JSON line per session and per request from away in
//! `requests.jsonl`, beside the pairing log: when, which device, which message, which project,
//! the snapshot's digest, and how it went; never a payload, a token or a key. And one line per
//! session on stderr, for the service's journal.

use std::path::Path;

use serde::Serialize;

use crate::Now;
use crate::store::append_line;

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

/// Appends `line`; a log that cannot be written is said on stderr, and the request goes on (the
/// node's own history keeps every job).
pub fn write(dir: &Path, line: &Line<'_>) {
    let text = serde_json::to_string(line).unwrap_or_default();
    if let Err(e) = append_line(dir, FILE, &text) {
        say(&format!("the requests log could not be written: {e}"));
    }
}

/// One line of the service's journal.
pub fn say(line: &str) {
    eprintln!("mulebox-gateway: {line}");
}
