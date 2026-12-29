//! The relay's own protocol, versions 1 and 2 (docs/design.md, The relay's protocol). Kept small and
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
//! - Version 2 is the same but for the control connection: the hello says when the relay stops by
//!   itself and what else it can (`features`), [`ToHome::Until`] says a new time, and both sides pass
//!   over a field or a message they do not know, so what comes later needs no version of its own. A home
//!   offers both, newest first ([`OFFER`]); an older relay picks 1 out of that, and an older home
//!   offers 1 alone, whose reader takes nothing it does not know.

use serde::{Deserialize, Serialize};

/// The one path the relay answers on.
pub const PATH: &str = "/mulebox/relay";
/// The subprotocol a client must offer; its number is this protocol's version.
pub const PROTOCOL: &str = "mulebox-relay-1";
/// The version in [`PROTOCOL`], told in the hello.
pub const VERSION: u32 = 1;
/// The version whose hello says when the relay stops, and its subprotocol.
pub const VERSION_2: u32 = 2;
pub const PROTOCOL_2: &str = "mulebox-relay-2";
/// What a home offers for its control connection.
pub const OFFER: &str = "mulebox-relay-2, mulebox-relay-1";

/// The subprotocol of `version`.
#[must_use]
pub fn protocol(version: u32) -> &'static str {
    if version == VERSION_2 {
        PROTOCOL_2
    } else {
        PROTOCOL
    }
}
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
#[serde(tag = "t", rename_all = "snake_case")]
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
        /// When the relay stops by itself; none when nothing stops it. Only in version 2, so with 1
        /// it is not known. Never sent to a home that offered 1, which refuses a field it does not know.
        #[serde(default, skip_serializing_if = "Option::is_none")]
        until: Option<i64>,
        /// What this relay can beside version 2 itself (none yet).
        #[serde(default, skip_serializing_if = "Vec::is_empty")]
        features: Vec<String>,
    },
    /// Version 2: when it stops changed while the home was connected.
    Until { until: Option<i64> },
    /// A device with one of the home's tokens is waiting: open an accept connection naming `id`
    /// within `accept_wait_s`, or send [`FromHome::Refuse`].
    Incoming {
        id: String,
        device: String,
        from: String,
    },
    /// One this program does not know yet: passed over in version 2.
    #[serde(other)]
    Unknown,
}

/// What a home's control connection tells the relay.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "t", rename_all = "snake_case")]
pub enum FromHome {
    /// The device tokens admitted from now on, in place of the last list. Live pairs of a token
    /// no longer listed are closed with [`close::REVOKED`].
    Devices { tokens: Vec<DeviceToken> },
    /// The device waiting as `id` is turned away (it gets the same 503 as a timeout).
    Refuse { id: String },
    /// One this program does not know yet: passed over in version 2.
    #[serde(other)]
    Unknown,
}

/// One device's admission token, as its SHA-256 in hex: the relay never sees it before the
/// device itself shows it. `id` is the home's own label for it, told back in `incoming`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct DeviceToken {
    pub id: String,
    pub hash: String,
}

#[cfg(test)]
mod tests {
    use super::{FromHome, ToHome};

    #[test]
    fn a_version_1_hello_has_no_field_an_older_home_refuses() {
        let hello = |until| ToHome::Hello {
            proto: 1,
            relay: "1".into(),
            max_message: 1,
            max_devices: 1,
            ping_s: 1,
            idle_s: 1,
            accept_wait_s: 1,
            from: "192.0.2.4".into(),
            until,
            features: Vec::new(),
        };
        let said = serde_json::to_value(hello(None)).unwrap();
        let fields: Vec<&String> = said.as_object().unwrap().keys().collect();
        assert_eq!(fields.len(), 9, "{fields:?}");
        assert!(said.get("until").is_none() && said.get("features").is_none());
        assert_eq!(serde_json::to_value(hello(Some(7))).unwrap()["until"], 7);
    }

    #[test]
    fn what_a_later_version_adds_is_read_past() {
        let hello = r#"{"t":"hello","proto":2,"relay":"9","max_message":1,"max_devices":1,"ping_s":1,
            "idle_s":1,"accept_wait_s":1,"from":"x","until":5,"moon":"full"}"#;
        assert!(matches!(
            serde_json::from_str(hello),
            Ok(ToHome::Hello { until: Some(5), .. })
        ));
        assert_eq!(
            serde_json::from_str::<ToHome>(r#"{"t":"weather","sun":1}"#).unwrap(),
            ToHome::Unknown
        );
        assert_eq!(
            serde_json::from_str::<FromHome>(r#"{"t":"weather"}"#).unwrap(),
            FromHome::Unknown
        );
    }
}
