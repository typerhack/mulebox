//! The pairs' side of the hub: joined pairs, their byte budgets, and the status snapshot.

use std::sync::Arc;
use std::time::Instant;

use tokio::sync::watch;

use super::{Hub, Live};
use crate::limits::Bucket;
use crate::unix_now;
use crate::wire::close;

impl Hub {
    /// A pair of `home` with the device token `hash` is joined: its number, and the signal that
    /// closes it when the token is no longer listed.
    pub fn pair_started(&self, home: &str, hash: &str) -> (u64, watch::Receiver<Option<u16>>) {
        let number = self.new_number();
        let (kill, killed) = watch::channel(None);
        let mut state = self.lock();
        if !state.devices.contains_key(hash) {
            let _ = kill.send(Some(close::REVOKED)); // listed out while it was being joined
        }
        state.live.insert(
            number,
            Live {
                home: home.to_owned(),
                hash: hash.to_owned(),
                kill,
            },
        );
        (number, killed)
    }

    pub fn pair_ended(&self, number: u64) {
        self.lock().live.remove(&number);
    }

    /// The byte budget of a device token, shared by all its connections.
    pub fn bucket(&self, hash: &str) -> Arc<Bucket> {
        let rate = self.settings.device_bytes_per_second;
        self.lock()
            .buckets
            .entry(hash.to_owned())
            .or_insert_with(|| Arc::new(Bucket::new(rate, Instant::now())))
            .clone()
    }

    /// What is connected now, for the status file: names and counts, never a token or a hash.
    #[must_use]
    pub fn snapshot(&self) -> serde_json::Value {
        let state = self.lock();
        let mut homes: Vec<serde_json::Value> = state
            .online
            .iter()
            .map(|(name, online)| {
                serde_json::json!({
                    "name": name,
                    "online_since": online.since,
                    "devices_listed": state.devices.values().filter(|d| &d.home == name).count(),
                    "pairs": state.live.values().filter(|l| &l.home == name).count(),
                })
            })
            .collect();
        homes.sort_by(|a, b| a["name"].as_str().cmp(&b["name"].as_str()));
        serde_json::json!({
            "relay": mulebox_common::VERSION,
            "protocol": crate::wire::PROTOCOL,
            "started": self.started,
            "written": unix_now(),
            "connections": state.total,
            "homes_online": homes,
            "refused": state.refused,
            // where the last refused request came from as the relay saw it: `mulebox relay
            // check` sends one from outside and looks that the web server passed its address
            "last_refused_from": state.last_refused_from,
        })
    }
}
