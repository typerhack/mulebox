//! The inner TLS of remote access (docs/design.md, Remote access through a relay, Encryption and
//! Post-quantum): mulebox's own trust root, the certificates it issues, and TLS 1.3 settings that
//! are fixed rather than negotiated. The gateway (M27.6) and the dev machine's link (M27.7) both
//! build on it, so the two ends cannot drift apart.

mod check;
mod client;
mod error;
mod key;
mod provider;
mod root;
mod server;

pub use check::{check_session, peer_fingerprint};
pub use client::client_config;
pub use error::Error;
pub use key::{Algorithm, Fingerprint, Key, PublicKey};
pub use provider::provider;
pub use root::{Role, TrustRoot};
pub use server::server_config;

/// The protocol named in the handshake: its version is the inner protocol's (design.md, Versions).
pub const ALPN: &[u8] = b"mulebox-remote/1";

/// The name in the gateway's certificate. Never looked up: the dev machine checks it beside the
/// gateway's pinned key, so a certificate the root issued to a device cannot pass for the gateway.
pub const GATEWAY_NAME: &str = "gateway.mulebox.invalid";

/// How often a session's keys are renewed (TLS `KeyUpdate`), by whichever end holds the session.
pub const KEY_REFRESH: std::time::Duration = std::time::Duration::from_hours(1);

/// The longest a device's, node's or the gateway's certificate is valid, in days.
pub const MAX_LEAF_DAYS: u32 = 90;
