//! The devices table (design.md, Pairing, at home only; 2FA, asked once): every paired device,
//! revoked ones kept so their jobs keep a name. A device stays trusted while it is used: its
//! trust ends 30 days after it was last used or 90 days after it was paired, whichever is first,
//! and then it is paired again at home.

use serde::{Deserialize, Serialize};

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

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Device {
    pub name: String,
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

    /// When its trust runs out, if it is used no more.
    #[must_use]
    pub fn trust_ends(&self, settings: &Settings) -> Now {
        (self.last_used + settings.unused_days * DAY)
            .min(self.paired_at + settings.total_days * DAY)
            .min(self.cert_until)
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
}

impl Devices {
    /// The device that is not revoked under `name`.
    #[must_use]
    pub fn live(&self, name: &str) -> Option<&Device> {
        self.devices
            .iter()
            .find(|d| d.name == name && d.revoked_at.is_none())
    }

    #[must_use]
    pub fn by_fingerprint(&self, fingerprint: &str) -> Option<&Device> {
        self.devices.iter().find(|d| d.fingerprint == fingerprint)
    }

    /// Adds a newly paired device. One by that name already there is revoked first, as pairing
    /// again replaces it.
    pub fn add(&mut self, device: Device, now: Now) {
        self.revoke_where(&device.name, now, "paired again");
        self.devices.push(device);
    }

    /// Revokes the live device `name`; the revoked device, or None when there was none.
    pub fn revoke(&mut self, name: &str, now: Now, why: &str) -> Option<Device> {
        self.revoke_where(name, now, why)
    }

    fn revoke_where(&mut self, name: &str, now: Now, why: &str) -> Option<Device> {
        let device = self
            .devices
            .iter_mut()
            .find(|d| d.name == name && d.revoked_at.is_none())?;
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
            .devices
            .iter_mut()
            .rev() // the newest pairing of a key first
            .find(|d| d.fingerprint == fingerprint)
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
