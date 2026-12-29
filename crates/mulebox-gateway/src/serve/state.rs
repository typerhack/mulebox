//! What the service knows of its store, read again every second without the store's lock (every
//! file is written whole): the devices table, away mode, the relay and the limits. A change, or a
//! device's trust or away mode running out, is published to every task at once, so a revocation
//! made by `mulebox remote revoke` ends that device's sessions within a second.

use std::collections::BTreeSet;
use std::path::Path;
use std::sync::Arc;
use std::time::{Duration, Instant};

use mulebox_relay::wire::DeviceToken;
use tokio::sync::watch;

use crate::devices::{Device, Devices, Role, State};
use crate::limits::{self, Limits};
use crate::nodes;
use crate::relays::{self, Relay};
use crate::store::peek_json;
use crate::{Error, Now, Settings, always, table};

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Snapshot {
    pub devices: Devices,
    /// Each relay with its lock, and whether that was open at the time it was read.
    pub relays: Vec<Relay>,
    pub limits: Limits,
    /// Whether the nodes' switch is on (nodes.rs).
    pub nodes_on: bool,
    /// The keys trusted at the time it was read.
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
            Err(e) => Self::unreadable(&e),
        }
    }

    fn unreadable(why: &Error) -> Self {
        Self {
            broken: Some(why.to_string()),
            ..Self::default()
        }
    }

    /// What did not read: each relay by its id, or the store itself, as "".
    fn unread(&self) -> impl Iterator<Item = &str> {
        let relays = self.relays.iter().filter(|r| r.broken.is_some());
        (self.broken.iter().map(|_| "")).chain(relays.map(|r| r.id.as_str()))
    }

    fn read(dir: &Path, now: Now, settings: &Settings) -> Result<Self, Error> {
        let devices = table::peek(dir)?;
        let trusted = devices
            .all()
            .filter(|d| d.state(now, settings) == State::Trusted)
            .map(|d| d.fingerprint.clone())
            .collect();
        Ok(Self {
            nodes_on: nodes::peek(dir)?,
            relays: relays::load(dir, now)?,
            limits: peek_json(dir, limits::FILE)?.unwrap_or_default(),
            trusted,
            devices,
            broken: None,
        })
    }

    #[must_use]
    pub fn relay(&self, id: &str) -> Option<&Relay> {
        self.relays.iter().find(|r| r.id == id)
    }

    /// Whether dev machines are let in by any relay.
    #[must_use]
    pub fn any_open(&self) -> bool {
        self.relays.iter().any(|r| r.open)
    }

    /// Whether the service should hold a line to the relay `id`: its lock is open, or the nodes' switch is
    /// on and a node uses it. The first is held for that switch while no node is paired yet, too, as one
    /// is about to be.
    #[must_use]
    pub fn dial(&self, id: &str) -> bool {
        let trusted = |d: &&Device| self.trusted.contains(&d.fingerprint);
        let mut nodes = self.devices.nodes.iter().filter(trusted).peekable();
        let first = self.relays.first().is_some_and(|r| r.id == id);
        let for_nodes =
            self.nodes_on && ((first && nodes.peek().is_none()) || nodes.any(|d| d.uses(id)));
        let relay = self.relay(id).filter(|r| r.broken.is_none());
        self.broken.is_none() && relay.is_some_and(|r| r.open || for_nodes)
    }

    /// Whether the switch of `role` is on: the lock of the relay `id` for dev machines, the nodes' for nodes.
    ///
    /// # Errors
    /// `remote.away_off` or `remote.nodes_off`.
    pub fn lets_in(&self, role: Role, id: &str) -> Result<(), Error> {
        let relay = self.relay(id);
        match role {
            _ if relay.is_none_or(|r| r.broken.is_some()) => Err(Error::refused(
                "remote.away_off",
                "this relay was removed on the node, or cannot be read there",
            )),
            Role::Device if !relay.is_some_and(|r| r.open) => Err(Error::refused(
                "remote.away_off",
                if self.relays.len() > 1 {
                    "remote access through this relay is off on the node"
                } else {
                    "away mode is off on the node"
                },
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

    /// Whether `device` may use a session that came by the relay `id`: trusted, given that relay by the owner,
    /// and its switch on.
    ///
    /// # Errors
    /// Those of [`Self::check`] and [`Self::lets_in`]; `remote.relay_not_given`.
    pub fn admits(&self, device: &Device, id: &str) -> Result<(), Error> {
        let now = self.check(&device.fingerprint)?;
        self.lets_in(now.role, id)?;
        if now.uses(id) {
            Ok(())
        } else {
            Err(Error::refused(
                "remote.relay_not_given",
                format!("the owner has not given {} this relay", now.name),
            ))
        }
    }

    /// The device tokens the relay `id` is to admit, and the only ones it is ever told: those of trusted
    /// devices and nodes that use it, while their switch is on, named by the device.
    #[must_use]
    pub fn tokens(&self, id: &str) -> Vec<DeviceToken> {
        self.devices
            .all()
            .filter(|d| self.trusted.contains(&d.fingerprint) && d.uses(id))
            .filter(|d| d.revoked_at.is_none()) // paired again with the same key
            .filter(|d| self.lets_in(d.role, id).is_ok())
            .filter_map(|d| {
                d.token_hash(id).map(|hash| DeviceToken {
                    id: d.name.clone(),
                    hash: hash.clone(),
                })
            })
            .collect()
    }

    /// Whether `label`, as the relay `id` announces it, is a device or node that uses that relay; one revoked
    /// a moment ago too, so that it is told why.
    #[must_use]
    pub fn known_at(&self, label: &str, id: &str) -> bool {
        (self.devices.all()).any(|d| d.name == label && d.uses(id))
    }
}

/// How often a lock that could not be settled is tried again: each try reads the whole audit log.
const SETTLE_EVERY: Duration = Duration::from_secs(5);

/// Reads the store every second and publishes it when it changed.
pub async fn keep_reading(
    dir: Arc<Path>,
    settings: Settings,
    clock: fn() -> Now,
    tx: watch::Sender<Arc<Snapshot>>,
) {
    let mut tick = tokio::time::interval(Duration::from_secs(1));
    let mut settled = Instant::now();
    loop {
        tick.tick().await;
        let again = settled.elapsed() >= SETTLE_EVERY;
        if again {
            settled = Instant::now();
        }
        let (dir, now, was) = (dir.clone(), clock(), tx.borrow().clone());
        let Ok(fresh) = tokio::task::spawn_blocking(move || {
            let fresh = Snapshot::load(&dir, now, &settings);
            let waits = again && !always::unsettled(&dir).is_ok_and(|ids| ids.is_empty());
            let mut unread = was.unread();
            if !waits && unread.all(|id| fresh.unread().any(|still| still == id)) {
                return fresh;
            }
            // What reads again may have been shut meanwhile, with its files out of reach (lock.rs).
            match super::settle(&dir) {
                Ok(()) => Snapshot::load(&dir, now, &settings),
                Err(e) => Snapshot::unreadable(&e),
            }
        })
        .await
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
