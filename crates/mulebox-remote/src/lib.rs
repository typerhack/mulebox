//! The inner protocol of remote access, `mulebox-remote/1` (docs/design.md, The gateway as
//! built), and the WebSocket to the relay it travels in. Both ends use it: the coordinator's
//! gateway (crates/mulebox-gateway) and the dev machine's link (crates/mulebox-link), so the two
//! cannot drift apart.
//!
//! - [`dial`]: a WebSocket to the relay, `wss://` through the outer TLS (the web server's), or
//!   `ws://` to a loopback address only (tests, and a relay tried out on the same machine).
//! - [`wsio`]: the inner TLS's bytes as binary WebSocket messages, each at most the relay's limit.
//! - [`frames`]: what travels inside the inner TLS: one request at a time, as the node's
//!   `mulebox rpc` streams carry it over SSH today.
//! - [`stream`]: those frames both ways, reading beside writing, and when the other side was heard.

pub mod device;
pub mod dial;
pub mod frames;
pub mod outer;
pub mod stream;
pub mod wsio;

use std::time::Duration;

/// A heartbeat inside the inner TLS this often (design.md, Speed), and the relay's control
/// connection is pinged as often.
pub const HEARTBEAT: Duration = Duration::from_secs(20);

/// A session or control connection with nothing heard for this long is taken as gone.
pub const SILENCE: Duration = Duration::from_secs(60);

/// A session ends after this long, so a fresh full handshake follows at least daily (design.md,
/// Encryption).
pub const SESSION_MAX: Duration = Duration::from_hours(24);
