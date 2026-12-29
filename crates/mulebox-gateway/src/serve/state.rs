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

use crate::always::{self, Always};
use crate::away::{self, Away};
use crate::devices::{self, Device, Devices, Role, State};
use crate::limits::{self, Limits};
use crate::nodes;
use crate::relay_link::{self, RelayConfig};
use crate::store::peek_json;
use crate::{Error, Now, Settings};

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Snapshot {
    pub devices: Devices,
    pub away: Option<Away>,
    /// Always connected: the lock open until it is shut.
    pub always: Option<Always>,
    pub relay: Option<RelayConfig>,
    pub limits: Limits,
    /// Worked out at the time it was read: whether away mode is on, and the keys trusted then.
    pub away_on: bool,
    /// Whether the nodes' switch is on (nodes.rs).
    pub nodes_on: bool,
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
        let (away, always) = (away::peek(dir)?, always::peek(dir)?);
        let trusted = devices
            .all()
            .filter(|d| d.state(now, settings) == State::Trusted)
            .map(|d| d.fingerprint.clone())
            .collect();
        Ok(Self {
            nodes_on: nodes::peek(dir)?,
            away_on: always.is_some() || away.as_ref().is_some_and(|a| a.on(now)),
            away,
            always,
            relay: peek_json(dir, relay_link::FILE)?,
            limits: peek_json(dir, limits::FILE)?.unwrap_or_default(),
            trusted,
            devices,
            broken: None,
        })
    }

    /// Until when the lock is open; none while it is shut or always open.
    #[must_use]
    pub fn until(&self) -> Option<Now> {
        let timed = self.away_on && self.always.is_none();
        self.away.as_ref().filter(|_| timed).map(|a| a.until)
    }

    /// Whether the service should hold a connection to the relay.
    #[must_use]
    pub fn dial(&self) -> bool {
        (self.away_on || self.nodes_on) && self.relay.is_some() && self.broken.is_none()
    }

    /// Whether the switch of `role` is on: away mode for dev machines, the nodes' for nodes.
    ///
    /// # Errors
    /// `remote.away_off` or `remote.nodes_off`.
    pub fn lets_in(&self, role: Role) -> Result<(), Error> {
        match role {
            Role::Device if !self.away_on => Err(Error::refused(
                "remote.away_off",
                "away mode is off on the node",
            )),
            Role::Node if !self.nodes_on => Err(Error::refused(
                "remote.nodes_off",
                "nodes in other places are switched off on the coordinator's node",
            )),
            _ => Ok(()),
        }
    }

    /// The device of `fingerprint`, if it is trusted now; else the refusal, by its code.
    ///
    /// # Errors
    /// `remote.not_paired`, `remote.revoked` or `remote.trust_expired`, as `Devices::admit`.
    pub fn check(&self, fingerprint: &str) -> Result<&Device, Error> {
        let device = self
            .devices
            .by_fingerprint(fingerprint)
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

    /// Whether `device` may still use its session: trusted, and its switch on.
    ///
    /// # Errors
    /// Those of [`Self::check`] and [`Self::lets_in`].
    pub fn admits(&self, device: &Device) -> Result<(), Error> {
        self.check(&device.fingerprint)?;
        self.lets_in(device.role)
    }

    /// The device tokens the relay is to admit: those of trusted devices and nodes whose switch is
    /// on, named by the device.
    #[must_use]
    pub fn tokens(&self) -> Vec<DeviceToken> {
        self.devices
            .all()
            .filter(|d| self.trusted.contains(&d.fingerprint) && self.lets_in(d.role).is_ok())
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
