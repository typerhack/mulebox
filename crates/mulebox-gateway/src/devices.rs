//! The devices table (design.md, Pairing, at home only; 2FA, asked once): every paired device,
//! revoked ones kept so their jobs keep a name. A device stays trusted while it is used: its
//! trust ends 30 days after it was last used or 90 days after it was paired, whichever is first,
//! and then it is paired again at home.
//!
//! The owner's own nodes in other places (design.md, Nodes in other places) are in the same file
//! under a key of their own, `nodes`: a gateway from before them reads `devices` alone, so one put
//! back by a failed upgrade knows no such key and refuses it, never taking a node for a device.

use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

use crate::relays::FIRST;
use crate::{DAY, Error, Now, Settings};

pub const FILE: &str = "devices.json";

/// A name as device key lines take it: letters, digits, dots, dashes, underscores, at most 63,
/// not starting with a dot or dash.
#[must_use]
pub fn valid_name(name: &str) -> bool {
    !name.is_empty()
        && name.len() <= 63
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
        && !name.starts_with(['.', '-'])
}

/// What a paired key is: it decides what it may ask (allow.rs) and which switch lets it in.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Role {
    /// A dev machine away from home, let in by away mode.
    #[default]
    Device,
    /// A node of the owner's in another place, let in by the nodes' switch (nodes.rs).
    Node,
}

impl Role {
    #[must_use]
    pub fn name(self) -> &'static str {
        match self {
            Self::Device => "device",
            Self::Node => "node",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Device {
    pub name: String,
    #[serde(default)]
    pub role: Role,
    /// `sha256:<hex>` of the device key's public key info.
    pub fingerprint: String,
    pub algorithm: String,
    /// The projects it may use from away: those it ran at home before (Decided, 3).
    pub projects: Vec<String>,
    pub paired_at: Now,
    pub last_used: Now,
    /// When its certificate ends: at most 90 days, so never after its trust.
    pub cert_until: Now,
    pub revoked_at: Option<Now>,
    pub revoked_why: Option<String>,
    /// The SHA-256 of the device's relay admission token, made at pairing (since 1.70.0; none for
    /// a device paired before, which pairs again for remote access). The gateway lists it to the
    /// relay; the token itself only the device keeps. It admits to the relay only: everything in
    /// mulebox rests on the device's certificate.
    #[serde(default)]
    pub relay_hash: Option<String>,
    /// The projects whose compose jobs it may send from away, walled (M27.8): off until the
    /// owner gives one with a code (projects.rs); none for a device paired before 1.94.0.
    #[serde(default)]
    pub compose: Vec<String>,
    /// A node's public key, in hex, to renew its certificate for (renewal.rs).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub public_key: Option<String>,
    /// The relays it uses, by id (relays.rs), as the owner picked them: its own, then perhaps a backup.
    /// None is the first relay, as every device was before M36.4.
    /// Kept apart with the next one (table.rs); read here only as mulebox 1.219.0 wrote it.
    #[serde(default, skip_serializing)]
    pub relays: Option<Vec<String>>,
    /// The hash of its token at each further relay, by id; `relay_hash` is the first one's.
    #[serde(default, skip_serializing)]
    pub relay_hashes: BTreeMap<String, String>,
}

/// Whether a device may connect now.
#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum State {
    Trusted,
    Revoked,
    Expired,
}

impl State {
    #[must_use]
    pub fn name(self) -> &'static str {
        match self {
            Self::Trusted => "trusted",
            Self::Revoked => "revoked",
            Self::Expired => "expired",
        }
    }
}

impl Device {
    /// The relays it uses, its own first.
    #[must_use]
    pub fn picked(&self) -> Vec<&str> {
        match &self.relays {
            None => vec![FIRST],
            Some(ids) => ids.iter().map(String::as_str).collect(),
        }
    }

    #[must_use]
    pub fn uses(&self, relay: &str) -> bool {
        self.picked().contains(&relay)
    }

    /// The hash of its token at `relay`.
    #[must_use]
    pub fn token_hash(&self, relay: &str) -> Option<&String> {
        if relay == FIRST {
            self.relay_hash.as_ref()
        } else {
            self.relay_hashes.get(relay)
        }
    }

    pub fn set_token_hash(&mut self, relay: &str, hash: Option<String>) {
        if relay == FIRST {
            self.relay_hash = hash;
        } else if let Some(hash) = hash {
            self.relay_hashes.insert(relay.to_owned(), hash);
        } else {
            self.relay_hashes.remove(relay);
        }
    }

    /// Picks `relays`, and drops the token of every other one.
    pub fn pick(&mut self, relays: &[String]) {
        for gone in self
            .picked()
            .into_iter()
            .map(str::to_owned)
            .collect::<Vec<_>>()
        {
            if !relays.contains(&gone) {
                self.set_token_hash(&gone, None);
            }
        }
        self.relays = (relays != [FIRST]).then(|| relays.to_vec());
    }

    /// Takes `relay` off its list, its token with it.
    pub fn forget_relay(&mut self, relay: &str) {
        self.set_token_hash(relay, None);
        if self.uses(relay) {
            let left: Vec<String> = (self.picked().into_iter())
                .filter(|id| *id != relay)
                .map(str::to_owned)
                .collect();
            self.pick(&left);
        }
    }

    /// The fingerprint's short form, as shown at pairing.
    #[must_use]
    pub fn short(&self) -> String {
        let hex = self.fingerprint.get(7..23).unwrap_or_default();
        hex.as_bytes()
            .chunks(4)
            .map(|c| String::from_utf8_lossy(c).into_owned())
            .collect::<Vec<_>>()
            .join(" ")
    }

    /// When its trust runs out, if it is used no more. A node's has no end while it is used, as
    /// no one is there to pair it again; its certificate is renewed (renewal.rs).
    #[must_use]
    pub fn trust_ends(&self, settings: &Settings) -> Now {
        let unused = (self.last_used + settings.unused_days * DAY).min(self.cert_until);
        match self.role {
            Role::Device => unused.min(self.paired_at + settings.total_days * DAY),
            Role::Node => unused,
        }
    }

    #[must_use]
    pub fn state(&self, now: Now, settings: &Settings) -> State {
        if self.revoked_at.is_some() {
            State::Revoked
        } else if now >= self.trust_ends(settings) {
            State::Expired
        } else {
            State::Trusted
        }
    }
}

#[derive(Default, Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Devices {
    pub devices: Vec<Device>,
    #[serde(default)]
    pub nodes: Vec<Device>,
}

impl Devices {
    /// Every paired key, devices then nodes, each list oldest first.
    pub fn all(&self) -> impl DoubleEndedIterator<Item = &Device> {
        self.devices.iter().chain(&self.nodes)
    }

    pub fn all_mut(&mut self) -> impl DoubleEndedIterator<Item = &mut Device> {
        self.devices.iter_mut().chain(&mut self.nodes)
    }

    /// The device or node that is not revoked under `name`: a name is one of them, never both.
    #[must_use]
    pub fn live(&self, name: &str) -> Option<&Device> {
        self.all()
            .find(|d| d.name == name && d.revoked_at.is_none())
    }

    pub fn live_mut(&mut self, name: &str) -> Option<&mut Device> {
        self.all_mut()
            .find(|d| d.name == name && d.revoked_at.is_none())
    }

    /// The pairing a key stands for: the one not revoked, else its newest.
    #[must_use]
    pub fn by_fingerprint(&self, fingerprint: &str) -> Option<&Device> {
        self.all()
            .filter(|d| d.fingerprint == fingerprint)
            .max_by_key(|d| (d.revoked_at.is_none(), d.paired_at))
    }

    /// Adds a newly paired device or node. One by that name already there is revoked first, as
    /// pairing again replaces it.
    pub fn add(&mut self, device: Device, now: Now) {
        self.revoke_where(&device.name, now, "paired again");
        match device.role {
            Role::Device => self.devices.push(device),
            Role::Node => self.nodes.push(device),
        }
    }

    /// Revokes the live device `name`; the revoked device, or None when there was none.
    pub fn revoke(&mut self, name: &str, now: Now, why: &str) -> Option<Device> {
        self.revoke_where(name, now, why)
    }

    fn revoke_where(&mut self, name: &str, now: Now, why: &str) -> Option<Device> {
        let device = self.live_mut(name)?;
        device.revoked_at = Some(now);
        device.revoked_why = Some(why.to_owned());
        Some(device.clone())
    }

    /// The device a connection's key belongs to, if it may connect now; marks it used. What the
    /// gateway asks on every connection and request (M27.6), after the TLS check.
    ///
    /// # Errors
    /// `remote.not_paired`, `remote.revoked` or `remote.trust_expired`.
    pub fn admit(
        &mut self,
        fingerprint: &str,
        now: Now,
        settings: &Settings,
    ) -> Result<&Device, Error> {
        let device = self
            .all_mut()
            .filter(|d| d.fingerprint == fingerprint)
            .max_by_key(|d| (d.revoked_at.is_none(), d.paired_at)) // as `by_fingerprint`
            .ok_or_else(|| Error::refused("remote.not_paired", "this key is not paired"))?;
        match device.state(now, settings) {
            State::Revoked => Err(Error::refused(
                "remote.revoked",
                format!("{} was revoked", device.name),
            )),
            State::Expired => Err(Error::refused(
                "remote.trust_expired",
                format!("the trust of {} ran out", device.name),
            )),
            State::Trusted => {
                device.last_used = now;
                Ok(device)
            }
        }
    }
}
