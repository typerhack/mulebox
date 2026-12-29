//! One loop of control.rs for each relay (design.md, Several relays): begun when the relay is added, ended when
//! it is removed, and none waits for another. And what the service last saw of each line.

use std::collections::{BTreeMap, HashMap};
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};

use tokio::task::{Id, JoinSet};

use super::hello::Ends;
use super::{Shared, control, log};
use crate::Now;

/// The line to one relay as the service last saw it.
#[derive(Default, Clone)]
pub struct Link {
    pub connected_since: Option<Now>,
    pub last_error: Option<String>,
    pub last_error_kind: Option<&'static str>,
    pub last_error_at: Option<Now>,
    pub listed: usize,
    /// Whether it was told the decoy too (decoys.rs), which is no device.
    pub decoy: bool,
    /// When the relay stops by itself, while connected to one that says it.
    pub ends: Ends,
    /// Which relay this is about, by when its token was set.
    pub relay_set_at: Option<Now>,
}

/// Every line, by its relay's id.
#[derive(Default)]
pub struct Links(Mutex<BTreeMap<String, Link>>);

impl Links {
    fn lock(&self) -> MutexGuard<'_, BTreeMap<String, Link>> {
        self.0.lock().unwrap_or_else(PoisonError::into_inner)
    }

    #[must_use]
    pub fn of(&self, id: &str) -> Link {
        self.lock().get(id).cloned().unwrap_or_default()
    }
}

impl Shared {
    pub fn set_link(&self, id: &str, change: impl FnOnce(&mut Link)) {
        change(self.links.lock().entry(id.to_owned()).or_default());
        self.told.notify_one();
    }

    fn drop_link(&self, id: &str) {
        self.links.lock().remove(id);
        self.told.notify_one();
    }
}

/// Holds a line to each relay for as long as the service runs.
pub async fn hold_all(shared: Arc<Shared>) {
    let mut snapshot = shared.snapshot.clone();
    let mut loops = JoinSet::new();
    let mut running: HashMap<Id, String> = HashMap::new();
    loop {
        let snap = snapshot.borrow_and_update().clone();
        for relay in &snap.relays {
            if !running.values().any(|id| *id == relay.id) {
                let begun = loops.spawn(control::run(shared.clone(), relay.id.clone()));
                running.insert(begun.id(), relay.id.clone());
            }
        }
        tokio::select! {
            changed = snapshot.changed() => {
                if changed.is_err() {
                    return;
                }
            }
            Some(ended) = loops.join_next_with_id() => {
                let task = match &ended {
                    Ok((id, ())) => *id,
                    Err(e) => {
                        log::say(&format!("a relay's loop failed: {e}"));
                        e.id()
                    }
                };
                // Looked at again at the top: the relay may be there again already.
                if let Some(id) = running.remove(&task) {
                    shared.drop_link(&id);
                }
            }
        }
    }
}
