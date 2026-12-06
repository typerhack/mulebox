//! What the service knows of its store, read again every second without the store's lock (every
//! file is written whole): the devices table, away mode, the relay and the limits. A change, or a
//! device's trust or away mode running out, is published to every task at once, so a revocation
//! made by `mulebox remote revoke` ends that device's sessions within a second.

use std::collections::BTreeSet;
use std::path::Path;
use std::sync::Arc;
use std::time::Duration;

use mulebox_relay::wire::DeviceToken;
use tokio::sync::watch;

use crate::away::{self, Away};
use crate::devices::{self, Device, Devices, State};
use crate::limits::{self, Limits};
use crate::relay_link::{self, RelayConfig};
use crate::store::peek_json;
use crate::{Error, Now, Settings};

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Snapshot {
    pub devices: Devices,
    pub away: Option<Away>,
    pub relay: Option<RelayConfig>,
    pub limits: Limits,
    /// Worked out at the time it was read: whether away mode is on, and the keys trusted then.
    pub away_on: bool,
    pub trusted: BTreeSet<String>,
    /// Why the store did not read, if it did not: the service then holds no connection.
    pub broken: Option<String>,
}

impl Snapshot {
    /// The store at `dir` as it is at `now`.
    #[must_use]
    pub fn load(dir: &Path, now: Now, settings: &Settings) -> Self {
        match Self::read(dir, now, settings) {
            Ok(s) => s,
            Err(e) => Self {
                broken: Some(e.to_string()),
                ..Self::default()
            },
        }
    }

    fn read(dir: &Path, now: Now, settings: &Settings) -> Result<Self, Error> {
        let devices: Devices = peek_json(dir, devices::FILE)?.unwrap_or_default();
        let away = away::peek(dir)?;
        let trusted = devices
            .devices
            .iter()
            .filter(|d| d.state(now, settings) == State::Trusted)
            .map(|d| d.fingerprint.clone())
            .collect();
        Ok(Self {
            away_on: away.as_ref().is_some_and(|a| a.on(now)),
            away,
            relay: peek_json(dir, relay_link::FILE)?,
            limits: peek_json(dir, limits::FILE)?.unwrap_or_default(),
            trusted,
            devices,
            broken: None,
        })
    }

    /// Whether the service should hold a connection to the relay.
    #[must_use]
    pub fn dial(&self) -> bool {
        self.away_on && self.relay.is_some() && self.broken.is_none()
    }

    /// The device of `fingerprint`, if it is trusted now; else the refusal, by its code.
    ///
    /// # Errors
    /// `remote.not_paired`, `remote.revoked` or `remote.trust_expired`, as `Devices::admit`.
    pub fn check(&self, fingerprint: &str) -> Result<&Device, Error> {
        let device = self
            .devices
            .devices
            .iter()
            .rev()
            .find(|d| d.fingerprint == fingerprint)
            .ok_or_else(|| Error::refused("remote.not_paired", "this key is not paired"))?;
        if self.trusted.contains(fingerprint) {
            Ok(device)
        } else if device.revoked_at.is_some() {
            Err(Error::refused(
                "remote.revoked",
                format!("{} was revoked", device.name),
            ))
        } else {
            Err(Error::refused(
                "remote.trust_expired",
                format!("the trust of {} ran out", device.name),
            ))
        }
    }

    /// The device tokens the relay is to admit: those of trusted devices, named by the device.
    #[must_use]
    pub fn tokens(&self) -> Vec<DeviceToken> {
        self.devices
            .devices
            .iter()
            .filter(|d| self.trusted.contains(&d.fingerprint))
            .filter_map(|d| {
                d.relay_hash.as_ref().map(|hash| DeviceToken {
                    id: d.name.clone(),
                    hash: hash.clone(),
                })
            })
            .collect()
    }
}

/// Reads the store every second and publishes it when it changed.
pub async fn keep_reading(
    dir: Arc<Path>,
    settings: Settings,
    clock: fn() -> Now,
    tx: watch::Sender<Arc<Snapshot>>,
) {
    let mut tick = tokio::time::interval(Duration::from_secs(1));
    loop {
        tick.tick().await;
        let (dir, now) = (dir.clone(), clock());
        let Ok(fresh) =
            tokio::task::spawn_blocking(move || Snapshot::load(&dir, now, &settings)).await
        else {
            continue;
        };
        tx.send_if_modified(|old| {
            let changed = **old != fresh;
            if changed {
                *old = Arc::new(fresh);
            }
            changed
        });
        if tx.is_closed() {
            return;
        }
    }
}
