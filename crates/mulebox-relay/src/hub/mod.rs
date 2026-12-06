//! What the relay knows while it runs, all in memory: which homes are connected, the device
//! tokens each listed, the devices waiting for their home, the joined pairs, and the counts its
//! limits need. One lock, never held across a wait.

use std::collections::HashMap;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};
use std::time::Instant;

use tokio::net::TcpStream;
use tokio::sync::{mpsc, oneshot, watch};
use tokio_tungstenite::WebSocketStream;

use crate::config::Settings;
use crate::http::{Answer, Upgrade};
use crate::limits::{Bucket, PerMinute};
use crate::wire::ToHome;
use crate::{homes, token, unix_now};

mod lines;
mod pairs;

pub type Ws = WebSocketStream<TcpStream>;

/// Who a request is, once its token was checked.
pub enum Admission {
    /// A home's control connection.
    Control { home: String, slot: Slot },
    /// A home answering the device waiting as `id`.
    Accept {
        home: String,
        id: String,
        slot: Slot,
    },
    /// A device asking to be joined to its home.
    Device {
        home: String,
        hash: String,
        label: String,
        slot: Slot,
    },
}

/// The home's side of a pair, handed to the waiting device.
pub struct Joined {
    pub ws: Ws,
    pub slot: Slot,
}

/// One connection counted against a token's limit (and the total), until it is dropped.
pub struct Slot {
    hub: Arc<Hub>,
    key: Option<String>,
}

impl Drop for Slot {
    fn drop(&mut self) {
        let mut state = self.hub.lock();
        state.total = state.total.saturating_sub(1);
        if let Some(key) = &self.key
            && let Some(n) = state.conns.get_mut(key)
        {
            *n = n.saturating_sub(1);
            if *n == 0 {
                state.conns.remove(key);
            }
        }
    }
}

struct Online {
    session: u64,
    since: i64,
    tx: mpsc::Sender<ToHome>,
    kill: watch::Sender<Option<u16>>,
}

struct Device {
    home: String,
    label: String,
}

struct Live {
    home: String,
    hash: String,
    kill: watch::Sender<Option<u16>>,
}

struct State {
    online: HashMap<String, Online>,
    devices: HashMap<String, Device>,
    waiting: HashMap<String, (String, oneshot::Sender<Joined>)>,
    live: HashMap<u64, Live>,
    conns: HashMap<String, usize>,
    buckets: HashMap<String, Arc<Bucket>>,
    total: usize,
    device_handshakes: PerMinute,
    home_handshakes: PerMinute,
    failed: PerMinute,
    refused: u64,
    last_refused_from: Option<String>,
}

pub struct Hub {
    pub settings: Settings,
    pub started: i64,
    state: Mutex<State>,
    homes: Mutex<homes::Cache>,
    next: AtomicU64,
}

impl Hub {
    #[must_use]
    pub fn new(settings: Settings) -> Arc<Self> {
        let state = State {
            online: HashMap::new(),
            devices: HashMap::new(),
            waiting: HashMap::new(),
            live: HashMap::new(),
            conns: HashMap::new(),
            buckets: HashMap::new(),
            total: 0,
            device_handshakes: PerMinute::new(settings.device_handshakes_per_minute),
            home_handshakes: PerMinute::new(settings.home_handshakes_per_minute),
            failed: PerMinute::new(settings.failed_per_minute),
            refused: 0,
            last_refused_from: None,
        };
        Arc::new(Self {
            homes: Mutex::new(homes::Cache::new(&settings.state)),
            settings,
            started: unix_now(),
            state: Mutex::new(state),
            next: AtomicU64::new(1),
        })
    }

    fn lock(&self) -> MutexGuard<'_, State> {
        self.state.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// A new connection, counted in the total; None past `max_connections`.
    #[must_use]
    pub fn take_total(self: &Arc<Self>) -> Option<Slot> {
        let mut state = self.lock();
        if state.total >= self.settings.max_connections {
            return None;
        }
        state.total += 1;
        Some(Slot {
            hub: self.clone(),
            key: None,
        })
    }

    /// Counts a refused request from `addr`.
    pub fn fail(&self, addr: &str) {
        let mut state = self.lock();
        state.failed.count(addr, Instant::now());
        state.refused += 1;
        state.last_refused_from = Some(addr.to_owned());
    }

    /// Who `up` is, or the answer it gets. Every refusal but a valid token's limit is a 404.
    ///
    /// # Errors
    /// The answer to give instead.
    pub fn admit(self: &Arc<Self>, up: &Upgrade, addr: &str) -> Result<Admission, Answer> {
        let now = Instant::now();
        {
            let mut state = self.lock();
            if state.failed.over(addr, now) {
                state.refused += 1; // not even looked at: a scan costs one map lookup
                return Err(Answer::NotFound);
            }
        }
        let hash = token::hash(&up.token);
        let found = match token::kind(&up.token) {
            Some(token::Kind::Home) => self
                .homes
                .lock()
                .unwrap_or_else(PoisonError::into_inner)
                .home_of(&hash)
                .map(|home| (home, None)),
            Some(token::Kind::Device) if up.accept.is_none() => {
                let state = self.lock();
                state
                    .devices
                    .get(&hash)
                    .filter(|d| state.online.contains_key(&d.home))
                    .map(|d| (d.home.clone(), Some(d.label.clone())))
            }
            _ => None,
        };
        let Some((home, label)) = found else {
            self.fail(addr);
            return Err(Answer::NotFound);
        };
        let mut state = self.lock();
        let (limit, fresh) = match label {
            None => (
                self.settings.home_connections,
                state.home_handshakes.count(&hash, now),
            ),
            Some(_) => (
                self.settings.device_connections,
                state.device_handshakes.count(&hash, now),
            ),
        };
        let open = state.conns.get(&hash).copied().unwrap_or(0);
        let waiting = state.waiting.values().filter(|(h, _)| *h == home).count();
        if !fresh || open >= limit || (label.is_some() && waiting >= self.settings.max_waiting) {
            return Err(Answer::TooMany);
        }
        *state.conns.entry(hash.clone()).or_insert(0) += 1;
        state.total += 1;
        drop(state);
        let slot = Slot {
            hub: self.clone(),
            key: Some(hash.clone()),
        };
        Ok(match (label, up.accept.clone()) {
            (Some(label), _) => Admission::Device {
                home,
                hash,
                label,
                slot,
            },
            (None, Some(id)) => Admission::Accept { home, id, slot },
            (None, None) => Admission::Control { home, slot },
        })
    }

    fn new_number(&self) -> u64 {
        self.next.fetch_add(1, Ordering::Relaxed)
    }
}
