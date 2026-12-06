//! The gateway's side of remote access (docs/design.md, Remote access through a relay): what it
//! keeps where no job can read it, under a system user of its own on the coordinator's node.
//!
//! This part (M27.4) is pairing: mulebox's trust root and the owner's one 2FA secret (TOTP), both
//! made by `init` in the one-time sudo step; the devices table with each device's trust;
//! revocation; and an audit record of each of them. The gateway's service (M27.6) reads the same store to admit a device
//! on every request ([`devices::Devices::admit`]).

pub mod admin;
pub mod audit;
pub mod authority;
pub mod devices;
pub mod error;
pub mod pairing;
pub mod request;
pub mod setup;
pub mod store;
pub mod totp;
pub mod two_factor;

pub use error::Error;

/// Seconds since the Unix epoch: every time the gateway keeps or compares. Passed in, never read
/// inside, so the tests can move the clock.
pub type Now = i64;

pub const DAY: i64 = 86_400;

/// The numbers of design.md, Numbers: the owner can change them later (M27.10); these are the
/// defaults.
#[derive(Clone, Copy, Debug)]
pub struct Settings {
    /// A device's trust ends after this many days unused...
    pub unused_days: i64,
    /// ...or this many days after it was paired, whichever comes first.
    pub total_days: i64,
    /// Wrong 2FA codes in a row before the asker is locked out...
    pub wrong_codes: u32,
    /// ...for this many minutes.
    pub lock_minutes: i64,
    /// How long a pairing begun waits for its code.
    pub pairing_minutes: i64,
    /// Whether a pairing may set up 2FA itself: only in the mode for trying it out, the store
    /// under the node's own user (`request --unprotected`). Else only `init` makes the secret,
    /// run by the owner as the gateway's user, so nothing running as the node's user, a job
    /// included, can set it up first.
    pub setup_at_pairing: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            unused_days: 30,
            total_days: 90,
            wrong_codes: 5,
            lock_minutes: 15,
            pairing_minutes: 10,
            setup_at_pairing: false,
        }
    }
}
