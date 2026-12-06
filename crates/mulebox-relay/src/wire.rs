//! The relay's own protocol, version 1 (docs/design.md, The relay's protocol). Kept small and
//! versioned apart from mulebox, so the relay rarely needs an upgrade: what travels through a
//! joined pair is the inner TLS, which the relay never reads.
//!
//! - One address: `GET /mulebox/relay`, a WebSocket upgrade offering the subprotocol
//!   `mulebox-relay-1`, the admission token in `Authorization: Bearer <token>`.
//! - A home's token (`mbh1_...`) opens its control connection; with `Mulebox-Accept: <id>` it
//!   answers one waiting device instead. A device's token (`mbd1_...`) asks to be joined to its
//!   home. Anything else is answered 404, as is a device whose home is not connected.
//! - The control connection carries JSON text messages, one per WebSocket message:
//!   [`ToHome`] from the relay, [`FromHome`] from the home.
//! - A joined pair carries binary messages only, each at most [`MAX_MESSAGE`] bytes, passed on
//!   whole and in order.

use serde::{Deserialize, Serialize};

/// The one path the relay answers on.
pub const PATH: &str = "/mulebox/relay";
/// The subprotocol a client must offer; its number is this protocol's version.
pub const PROTOCOL: &str = "mulebox-relay-1";
/// The version in [`PROTOCOL`], told in the hello.
pub const VERSION: u32 = 1;
/// The header a home's accept connection names the waiting device's id in.
pub const ACCEPT_HEADER: &str = "mulebox-accept";
/// The largest binary message: one 256 KB frame of the inner stream (design.md, Speed).
pub const MAX_MESSAGE: usize = 256 * 1024;
/// The largest control message, a full list of device tokens included.
pub const MAX_CONTROL: usize = 64 * 1024;

/// Close codes the relay sends (RFC 6455 keeps 4000 to 4999 for applications).
pub mod close {
    /// Another control connection of the same home took this one's place.
    pub const REPLACED: u16 = 4001;
    /// The device's token is no longer in its home's list: revoked.
    pub const REVOKED: u16 = 4002;
    /// The other end of the pair went away without a code of its own.
    pub const PEER_GONE: u16 = 4003;
    /// Nothing came for longer than the idle limit.
    pub const IDLE: u16 = 4004;
    /// A message of the wrong kind or shape (RFC 6455's policy violation).
    pub const POLICY: u16 = 1008;
    /// A message over the size limit.
    pub const TOO_BIG: u16 = 1009;
    /// The relay is stopping.
    pub const GOING_AWAY: u16 = 1001;
}

/// What the relay tells a home's control connection.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "t", rename_all = "snake_case", deny_unknown_fields)]
pub enum ToHome {
    /// First message after admission: what this relay speaks and its limits.
    Hello {
        proto: u32,
        relay: String,
        max_message: usize,
        max_devices: usize,
        ping_s: u64,
        idle_s: u64,
        accept_wait_s: u64,
        /// The address the relay sees this connection from: the client's, once the web server
        /// in front passed it on (`mulebox relay check` compares it with its own).
        from: String,
    },
    /// A device with one of the home's tokens is waiting: open an accept connection naming `id`
    /// within `accept_wait_s`, or send [`FromHome::Refuse`].
    Incoming {
        id: String,
        device: String,
        from: String,
    },
}

/// What a home's control connection tells the relay.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "t", rename_all = "snake_case", deny_unknown_fields)]
pub enum FromHome {
    /// The device tokens admitted from now on, in place of the last list. Live pairs of a token
    /// no longer listed are closed with [`close::REVOKED`].
    Devices { tokens: Vec<DeviceToken> },
    /// The device waiting as `id` is turned away (it gets the same 503 as a timeout).
    Refuse { id: String },
}

/// One device's admission token, as its SHA-256 in hex: the relay never sees it before the
/// device itself shows it. `id` is the home's own label for it, told back in `incoming`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct DeviceToken {
    pub id: String,
    pub hash: String,
}
