//! What a device may ask from away, as the gateway checks it before anything reaches the node
//! (design.md, What a device may do). The coordinator's remote entry checks the same again
//! (coordinator/principal.py, `device`): two checks, in two languages and two users, so a mistake
//! in one is not enough. `tests/coordinator/test_remote_entry.py` keeps the two lists equal.

/// The node's streams a device may open, each with how many words it takes.
pub const OPS: [(&str, usize); 8] = [
    ("rpc", 0),
    ("rpc-upload", 2),
    ("rpc-upload-plan", 1),
    ("rpc-upload-delta", 3),
    ("rpc-upload-resume", 4),
    ("rpc-upload-delta-resume", 5),
    ("rpc-download-files", 1),
    ("rpc-download-resume", 2),
];

/// The uploads that resume over several streams, with which of their words is the whole size.
pub const RESUMES: [(&str, usize); 2] = [("rpc-upload-resume", 2), ("rpc-upload-delta-resume", 3)];

/// The streams that are uploads, counted against a device's uploads at once and their bytes.
pub const UPLOADS: [&str; 4] = [
    "rpc-upload",
    "rpc-upload-delta",
    "rpc-upload-resume",
    "rpc-upload-delta-resume",
];

/// The messages a device may send over `rpc`: jobs of its projects, and reads filtered to them.
pub const MESSAGES: [&str; 15] = [
    "submit",
    "status",
    "watch",
    "logs",
    "cancel",
    "job_ok",
    "take",
    "group",
    "heartbeat",
    "queue",
    "history",
    "projects",
    "machines",
    "asks",
    "upgrade", // `release` with a code and `follow` alone (serve/upgrade.rs, M27.20)
];

/// Whether `op` is a stream a device may open with `args`; each word plain (a job id, a hex
/// digest), as the node's own command line would take it.
#[must_use]
pub fn op_allowed(op: &str, args: &[String]) -> bool {
    let plain = |w: &String| {
        (1..=128).contains(&w.len())
            && w.bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"-_.:".contains(&b))
    };
    OPS.iter().any(|(name, n)| *name == op && *n == args.len()) && args.iter().all(plain)
}

#[must_use]
pub fn message_allowed(kind: &str) -> bool {
    MESSAGES.contains(&kind)
}
