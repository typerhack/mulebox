//! A relay the gateway dials out to (the first one's `relay.json`; relays.rs has the further ones), and the admission tokens (design.md, The gateway as built).
//!
//! - The **home token** (`mbh1_...`) was shown once by `mulebox-relay home add` on the VPS. The
//!   owner gives it to `mulebox-gateway --store <dir> relay set --url <url>` on the node, at a
//!   terminal with echo off or on stdin (never as an argument, which `ps` would show), or types it on
//!   the node's dashboard at home, with a 2FA code (`relay_set`, a request on stdin); it is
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
use crate::lock::{self, Lock};
use crate::relays::{self, FIRST, Relay};
use crate::store::Store;
use crate::{Error, Now, always, decoy, table};

pub const FILE: &str = "relay.json";

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct RelayConfig {
    /// The relay's address, as [`dial::parse`] gives it back.
    pub url: String,
    /// The home's admission token.
    pub home_token: String,
    pub set_at: Now,
    /// The owner's own name for it; without one it goes by its host.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub name: Option<String>,
    /// The hash of the decoy token on its VPS (decoy.rs).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub decoy: Option<String>,
    /// Which setting of a decoy this is, for its notices (decoy.rs): random, and new each time one is set, the same
    /// hash again after its relay was removed too.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub decoy_id: Option<String>,
}

impl RelayConfig {
    /// The address without the token: what may be shown and sent to a device.
    #[must_use]
    pub fn public(&self) -> Value {
        json!({"url": self.url, "set_at": self.set_at})
    }

    /// Its name as the owner reads it.
    #[must_use]
    pub fn shown(&self) -> String {
        let host = || dial::parse(&self.url).map_or_else(|_| self.url.clone(), |t| t.host);
        self.name.clone().unwrap_or_else(host)
    }

    /// Whether a line to `other` is one to this: another name is no other relay.
    #[must_use]
    pub fn same_line(&self, other: &Self) -> bool {
        (&self.url, &self.home_token, self.set_at) == (&other.url, &other.home_token, other.set_at)
    }
}

/// Keeps the first relay's address and the home's token, replacing any kept before, but not its name. At
/// another address, or where none was set, the devices' tokens must be new ones: a relay before knows theirs.
///
/// # Errors
/// An address that is not a relay's (`remote.request_invalid`), a token that is not a home's, either of
/// them another relay's already, or a store that cannot be written.
pub fn set(store: &Store, url: &str, home_token: &str, by: &str, now: Now) -> Result<Value, Error> {
    let config = to_set(store, url, home_token, now)?;
    let was: Option<RelayConfig> = store.read_json(FILE)?;
    let mut record = Record::new(now, "relay_set");
    record.by = Some(by);
    record.detail = Some(&config.url);
    record.relay = Some(FIRST);
    audit::write(store, &record)?;
    if was.is_none_or(|was| was.url != config.url) {
        forget_tokens(store)?;
    }
    store.write_json(FILE, &config)?;
    Ok(config.public())
}

/// Drops the devices' tokens for the first relay, before another takes its place: also where none was set, as one
/// that an older gateway forgot left them, and knows them. Each device asks for a new one at home.
///
/// # Errors
/// A store that cannot be written.
pub fn forget_tokens(store: &Store) -> Result<(), Error> {
    let mut table = table::read(store)?;
    let before = table.clone();
    for device in table.all_mut() {
        device.set_token_hash(FIRST, None);
    }
    if table != before {
        table::keep(store, &table)?;
    }
    Ok(())
}

/// The first relay as [`set`] would keep it, with nothing written.
///
/// # Errors
/// As [`set`].
pub fn to_set(store: &Store, url: &str, home_token: &str, now: Now) -> Result<RelayConfig, Error> {
    let mut config = checked(url, home_token, now)?;
    let all = relays::load(store.dir(), now)?;
    relays::own_alone(&config, Some(FIRST), &all)?;
    let was = all.into_iter().find(|r| r.id == FIRST).map(|r| r.config);
    if let Some(was) = was {
        config.name = was.name;
        // The same line again keeps it; a new one never has the decoy of the relay before it.
        let same_line = (&was.url, &was.home_token) == (&config.url, &config.home_token);
        if same_line && (config.decoy.is_none() || config.decoy == was.decoy) {
            (config.decoy, config.decoy_id) = (was.decoy, was.decoy_id);
        }
    }
    Ok(config)
}

/// [`set`] by the gateway's own user at a terminal: a node that had no relay is always connected from now
/// on, unless it is `for_a_time`, which leaves its lock shut whatever stood there; one that had one keeps
/// its lock as it was.
///
/// # Errors
/// As [`set`].
pub fn set_up(
    store: &Store,
    url: &str,
    home_token: &str,
    for_a_time: bool,
    by: &str,
    now: Now,
) -> Result<Value, Error> {
    let first = store.read(FILE)?.is_none();
    if first {
        to_set(store, url, home_token, now)?;
        lock::clear(store, FIRST)?; // left by a relay that an older gateway forgot
    }
    let mut kept = set(store, url, home_token, by, now)?;
    if first && !for_a_time {
        always::on(store, FIRST, by, now)?;
    }
    kept["always"] = Lock::peek(store.dir(), FIRST)?.always.is_some().into();
    Ok(kept)
}

/// That a relay the owner gives a code for can be read, and is still at the address their page or command showed
/// beside its name (`url`; an older one sends none): names can be changed with no code, so two swapped ones would
/// lead the owner's own code to the wrong relay.
///
/// # Errors
/// `remote.relay_changed`; `remote.store` for one that cannot be read.
pub fn as_shown(relay: Option<&Relay>, url: Option<&str>) -> Result<(), Error> {
    let there = relay.map(relays::readable).transpose()?;
    if url.is_none() || there.map(|r| r.config.url.as_str()) == url {
        return Ok(());
    }
    Err(Error::refused(
        "remote.relay_changed",
        there.map_or_else(
            || "the relay you were shown is not there any more".to_owned(),
            |r| {
                format!(
                    "the relay you were shown is another now: {} is at {}",
                    r.name(),
                    r.config.url
                )
            },
        ),
    ))
}

/// The relay as it is kept, its address and token checked, with nothing written: before a code is taken.
///
/// # Errors
/// As [`set`], but for the store.
pub fn checked(url: &str, home_token: &str, now: Now) -> Result<RelayConfig, Error> {
    let target = dial::parse(url.trim())
        .map_err(|e| Error::refused("remote.request_invalid", e.to_string()))?;
    let (home_token, decoy) = decoy::split(home_token.trim());
    if token::kind(home_token) != Some(Kind::Home) {
        return Err(Error::refused(
            "remote.request_invalid",
            "that is not a home's token (mbh1_ and 64 hex digits, as `mulebox-relay home add` shows it)",
        ));
    }
    Ok(RelayConfig {
        url: target.url,
        home_token: home_token.to_owned(),
        set_at: now,
        name: None,
        decoy: decoy.map(str::to_owned),
        decoy_id: decoy.map(|_| relays::new_id()).transpose()?,
    })
}

/// A new device token and the hash the store keeps of it.
#[must_use]
pub fn device_token() -> (String, String) {
    let made = token::generate(Kind::Device);
    let hash = token::hash(&made);
    (made, hash)
}
