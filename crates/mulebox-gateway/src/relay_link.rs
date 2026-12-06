//! The relay the gateway dials out to, and the admission tokens (design.md, The gateway as built).
//!
//! - The **home token** (`mbh1_...`) was shown once by `mulebox-relay home add` on the VPS. The
//!   owner gives it to `mulebox-gateway --store <dir> relay set --url <url>` on the node, at a
//!   terminal with echo off or on stdin (never as an argument, which `ps` would show), and it is
//!   kept in `relay.json` (0600, the gateway's user), never logged or printed again.
//! - A **device token** (`mbd1_...`) is made at pairing: the device gets it once, over the SSH it
//!   pairs over; the store keeps only its SHA-256, which the gateway lists to the relay. A token
//!   admits to the relay only. The relay sees each token when it is shown, so it could pose as a
//!   device or a home at its own layer, and gains nothing by it: the inner TLS ends at the gateway
//!   and the device, with keys the relay never sees.

use mulebox_relay::token::{self, Kind};
use mulebox_remote::dial;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::store::Store;
use crate::{Error, Now};

pub const FILE: &str = "relay.json";

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct RelayConfig {
    /// The relay's address, as [`dial::parse`] gives it back.
    pub url: String,
    /// The home's admission token.
    pub home_token: String,
    pub set_at: Now,
}

impl RelayConfig {
    /// The address without the token: what may be shown and sent to a device.
    #[must_use]
    pub fn public(&self) -> Value {
        json!({"url": self.url, "set_at": self.set_at})
    }
}

/// Keeps the relay's address and the home's token, replacing any kept before.
///
/// # Errors
/// An address that is not a relay's (`remote.request_invalid`), a token that is not a home's, or
/// a store that cannot be written.
pub fn set(store: &Store, url: &str, home_token: &str, by: &str, now: Now) -> Result<Value, Error> {
    let target = dial::parse(url.trim())
        .map_err(|e| Error::refused("remote.request_invalid", e.to_string()))?;
    let home_token = home_token.trim();
    if token::kind(home_token) != Some(Kind::Home) {
        return Err(Error::refused(
            "remote.request_invalid",
            "that is not a home's token (mbh1_ and 64 hex digits, as `mulebox-relay home add` shows it)",
        ));
    }
    let config = RelayConfig {
        url: target.url,
        home_token: home_token.to_owned(),
        set_at: now,
    };
    let mut record = Record::new(now, "relay_set");
    record.by = Some(by);
    record.detail = Some(&config.url);
    audit::write(store, &record)?;
    store.write_json(FILE, &config)?;
    Ok(config.public())
}

/// Forgets the relay: the gateway stops dialing out.
///
/// # Errors
/// A store that cannot be written.
pub fn forget(store: &Store, by: &str, now: Now) -> Result<Value, Error> {
    let mut record = Record::new(now, "relay_forgotten");
    record.by = Some(by);
    audit::write(store, &record)?;
    store.remove(FILE)?;
    Ok(json!({"relay": Value::Null}))
}

/// A new device token and the hash the store keeps of it.
#[must_use]
pub fn device_token() -> (String, String) {
    let made = token::generate(Kind::Device);
    let hash = token::hash(&made);
    (made, hash)
}
