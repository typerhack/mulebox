//! What a device may ask from away, as the gateway checks it before anything reaches the node
//! (design.md, What a device may do). The coordinator's remote entry checks the same again
//! (coordinator/principal.py, `device`): two checks, in two languages and two users, so a mistake
//! in one is not enough. `tests/coordinator/test_remote_entry.py` keeps the two lists equal.

use crate::devices::Role;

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

/// The streams a node in another place may open: a worker's. Which
/// job each is about, the coordinator holds to the jobs the node claimed.
pub const NODE_OPS: [(&str, usize); 4] = [
    ("rpc", 0),
    ("rpc-download", 1),
    ("rpc-upload-files", 2),
    (crate::renewal::OP, 1), // the gateway's own, never passed on
];

/// The streams that are uploads, counted against a device's uploads at once and their bytes.
pub const UPLOADS: [&str; 5] = [
    "rpc-upload-files",
    "rpc-upload",
    "rpc-upload-delta",
    "rpc-upload-resume",
    "rpc-upload-delta-resume",
];

/// The messages a device may send over `rpc`: jobs of its projects, and reads filtered to them.
pub const MESSAGES: [&str; 18] = [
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
    "queue_watch",
    "history",
    "projects",
    "machines",
    "asks",
    "board",      // its own dashboard page: only BOARD_ACTIONS
    "permission", // its own questions to the owner: only PERMISSION_ACTIONS
    "upgrade",    // `release` with a code and `follow` alone (serve/upgrade.rs, M27.20)
];

/// The messages the gateway answers itself (`remote_page.rs`, M36): a device's own remote access, read
/// and changed from away. Never passed on, so the node's user sees no code, and on none of the
/// coordinator's lists, which refuse them if they come.
pub const GATEWAY_MESSAGES: [&str; 3] = ["remote_read", "remote_change", "relays"];
/// Which relays a paired machine uses, for `relay_uses`: the one of these a node in another place may ask too.
const RELAYS: &str = "relays";

/// What every request of a dev machine says of its mulebox, beside its message's own fields.
pub const DEV_MACHINE: &str = "dev_machine";

/// What a device may ask of `board`, each a read of its projects (the coordinator checks it again).
pub const BOARD_ACTIONS: [&str; 4] = ["live", "log", "job", "history"];

/// What a device may ask of `permission`, which the coordinator checks again. None gives a
/// permission: the owner's code does, through `remote_change` or at home.
pub const PERMISSION_ACTIONS: [&str; 6] = ["ask", "read", "list", "decline", "wait", "look"];

/// The messages a node in another place may send over `rpc`: a worker's about its own jobs, none
/// of its GitHub runners' or upgrades (coordinator/principal.py, `far-worker`).
pub const NODE_MESSAGES: [&str; 9] = [
    "claim",
    "job_update",
    "log_chunk",
    "steps",
    "result",
    "heartbeat",
    "taken",
    "order_done",
    "retire", // only `current`, which the coordinator checks
];

/// Whether `op` is a stream a key of `role` may open with `args`; each word plain (a job id, a hex
/// digest), as the node's own command line would take it.
#[must_use]
pub fn op_allowed(role: Role, op: &str, args: &[String]) -> bool {
    let plain = |w: &String| {
        (1..=128).contains(&w.len())
            && w.bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"-_.:".contains(&b))
    };
    let ops: &[(&str, usize)] = match role {
        Role::Device => &OPS,
        Role::Node => &NODE_OPS,
    };
    ops.iter().any(|(name, n)| *name == op && *n == args.len()) && args.iter().all(plain)
}

/// Whether the gateway answers `kind` itself for a key of `role`.
#[must_use]
pub fn answered_here(role: Role, kind: &str) -> bool {
    kind == RELAYS || (role == Role::Device && GATEWAY_MESSAGES.contains(&kind))
}

#[must_use]
pub fn message_allowed(role: Role, kind: &str) -> bool {
    match role {
        Role::Device => MESSAGES.contains(&kind),
        Role::Node => NODE_MESSAGES.contains(&kind),
    }
}
