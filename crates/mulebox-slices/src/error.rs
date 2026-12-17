//! What the service refuses, each with its `slices.*` code, so the worker can tell the cases
//! apart and say the fix.

use std::fmt;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Refusal {
    pub code: &'static str,
    pub message: String,
}

impl Refusal {
    pub fn new(code: &'static str, message: impl Into<String>) -> Self {
        Self {
            code,
            message: message.into(),
        }
    }
}

impl fmt::Display for Refusal {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} [{}]", self.message, self.code)
    }
}

impl std::error::Error for Refusal {}

/// The codes, in one place: the worker's translation and errors.md follow this list (step 4).
pub mod code {
    pub const NOT_OWNER: &str = "slices.not_owner";
    pub const REQUEST_INVALID: &str = "slices.request_invalid";
    pub const PROTOCOL: &str = "slices.protocol";
    pub const BAD_SLOT: &str = "slices.bad_slot";
    pub const BAD_KIND: &str = "slices.bad_kind";
    pub const BAD_LEVEL: &str = "slices.bad_level";
    pub const BAD_WEIGHT: &str = "slices.bad_weight";
    pub const ARGV_INVALID: &str = "slices.argv_invalid";
    pub const ARGV_TOO_LONG: &str = "slices.argv_too_long";
    pub const CWD_INVALID: &str = "slices.cwd_invalid";
    pub const RUNTIME_INVALID: &str = "slices.runtime_invalid";
    pub const FILES_MISSING: &str = "slices.files_missing";
    pub const ENV_TOO_LARGE: &str = "slices.env_too_large";
    pub const ENV_NOT_SEALED: &str = "slices.env_not_sealed";
    pub const TOO_MANY: &str = "slices.too_many";
    pub const NO_SLOT: &str = "slices.no_slot";
    pub const SYSTEMD: &str = "slices.systemd";
    pub const BAD_FD: &str = "slices.bad_fd";
    pub const BUSY: &str = "slices.busy";
    pub const RATE_LIMITED: &str = "slices.rate_limited";
    pub const TRANSPORT: &str = "slices.transport";
}
