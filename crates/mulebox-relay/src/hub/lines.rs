//! The homes' side of the hub: control connections coming and going, their device lists, and the
//! devices waiting to be accepted.

use std::collections::HashSet;

use tokio::sync::{mpsc, oneshot, watch};

use super::{Device, Hub, Joined, Online};
use crate::wire::{DeviceToken, ToHome, close};
use crate::{token, unix_now};

impl Hub {
    /// The home's control connection is on: any earlier one is told to close, replaced, and the
    /// home's device list starts empty until it sends its own.
    pub fn go_online(
        &self,
        home: &str,
    ) -> (u64, mpsc::Receiver<ToHome>, watch::Receiver<Option<u16>>) {
        let session = self.new_number();
        let (tx, rx) = mpsc::channel(64);
        let (kill, killed) = watch::channel(None);
        let mut state = self.lock();
        if let Some(old) = state.online.insert(
            home.to_owned(),
            Online {
                session,
                since: unix_now(),
                tx,
                kill,
            },
        ) {
            let _ = old.kill.send(Some(close::REPLACED));
        }
        state.devices.retain(|_, d| d.home != home);
        (session, rx, killed)
    }

    /// The control connection `session` of `home` ended: its devices are no longer admitted and
    /// those waiting are turned away. Pairs already joined go on until either end closes them.
    pub fn go_offline(&self, home: &str, session: u64) {
        let mut state = self.lock();
        if state.online.get(home).is_none_or(|o| o.session != session) {
            return; // replaced already: the new one keeps its place
        }
        state.online.remove(home);
        state.devices.retain(|_, d| d.home != home);
        state.waiting.retain(|_, (h, _)| h != home);
    }

    /// The home's device tokens from now on; live pairs of a token no longer listed are closed.
    ///
    /// # Errors
    /// What is wrong with the list; the control connection is then closed.
    pub fn set_devices(
        &self,
        home: &str,
        session: u64,
        tokens: &[DeviceToken],
    ) -> Result<(), String> {
        if tokens.len() > self.settings.max_devices {
            return Err(format!(
                "more than {} device tokens",
                self.settings.max_devices
            ));
        }
        if let Some(bad) = tokens
            .iter()
            .find(|t| !token::is_label(&t.id) || !token::is_hash(&t.hash))
        {
            return Err(format!("a device token of the wrong shape ({:?})", bad.id));
        }
        let mut state = self.lock();
        if state.online.get(home).is_none_or(|o| o.session != session) {
            return Err("this control connection was replaced".to_owned());
        }
        if tokens
            .iter()
            .any(|t| state.devices.get(&t.hash).is_some_and(|d| d.home != home))
        {
            return Err("a device token another home listed".to_owned());
        }
        let keep: HashSet<&str> = tokens.iter().map(|t| t.hash.as_str()).collect();
        state.devices.retain(|_, d| d.home != home);
        for t in tokens {
            state.devices.insert(
                t.hash.clone(),
                Device {
                    home: home.to_owned(),
                    label: t.id.clone(),
                },
            );
        }
        for live in state.live.values() {
            if live.home == home && !keep.contains(live.hash.as_str()) {
                let _ = live.kill.send(Some(close::REVOKED));
            }
        }
        let gone: Vec<String> = state
            .buckets
            .keys()
            .filter(|h| !state.devices.contains_key(*h))
            .cloned()
            .collect();
        for hash in gone {
            state.buckets.remove(&hash);
        }
        Ok(())
    }

    /// Tells `home` a device waits, as a new id; None when the home is not connected or its
    /// control connection is too far behind to be told.
    pub fn wait_for_home(
        &self,
        home: &str,
        label: &str,
        addr: &str,
    ) -> Option<(String, oneshot::Receiver<Joined>)> {
        let id = random_id();
        let (tx, rx) = oneshot::channel();
        let mut state = self.lock();
        let incoming = ToHome::Incoming {
            id: id.clone(),
            device: label.to_owned(),
            from: addr.to_owned(),
        };
        state.online.get(home)?.tx.try_send(incoming).ok()?;
        state.waiting.insert(id.clone(), (home.to_owned(), tx));
        Some((id, rx))
    }

    /// The waiting device `id`, if it waits for `home`: taken, so only one accept joins it.
    pub fn take_waiting(&self, home: &str, id: &str) -> Option<oneshot::Sender<Joined>> {
        let mut state = self.lock();
        if state.waiting.get(id).is_none_or(|(h, _)| h != home) {
            return None;
        }
        state.waiting.remove(id).map(|(_, tx)| tx)
    }

    /// The device `id` stops waiting (its time ran out, or its home refused it).
    pub fn forget_waiting(&self, home: &str, id: &str) {
        drop(self.take_waiting(home, id));
    }
}

fn random_id() -> String {
    let mut bytes = [0u8; 16];
    aws_lc_rs::rand::fill(&mut bytes).expect("the system's random numbers");
    mulebox_common::hex::encode(&bytes)
}
