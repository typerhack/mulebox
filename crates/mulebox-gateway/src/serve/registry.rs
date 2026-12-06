//! What each device holds at once, counted as it is taken and given back when its guard is
//! dropped: sessions, uploads and live views (design.md, Numbers; limits.rs). One count per device
//! name, as the certificate names it.

use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use crate::Now;

/// The most sessions at once, every device together.
pub const MAX_SESSIONS: usize = 64;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Count {
    Session,
    Upload,
    Watch,
}

#[derive(Default)]
struct Inner {
    held: HashMap<(Count, String), u32>,
    next: u64,
    sessions: HashMap<u64, (String, Now)>,
}

#[derive(Default)]
pub struct Registry {
    inner: Mutex<Inner>,
}

/// One thing taken; given back when dropped.
pub struct Held {
    registry: Arc<Registry>,
    count: Count,
    device: String,
    session: Option<u64>,
}

impl Registry {
    fn lock(&self) -> std::sync::MutexGuard<'_, Inner> {
        self.inner
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
    }

    /// One more of `count` for `device`, or None when it holds `limit` already (or, for a
    /// session, when [`MAX_SESSIONS`] are open).
    pub fn take(
        self: &Arc<Self>,
        count: Count,
        device: &str,
        limit: u32,
        now: Now,
    ) -> Option<Held> {
        let mut inner = self.lock();
        if count == Count::Session && inner.sessions.len() >= MAX_SESSIONS {
            return None;
        }
        let held = inner.held.entry((count, device.to_owned())).or_insert(0);
        if *held >= limit {
            return None;
        }
        *held += 1;
        let session = (count == Count::Session).then(|| {
            inner.next += 1;
            let id = inner.next;
            inner.sessions.insert(id, (device.to_owned(), now));
            id
        });
        Some(Held {
            registry: self.clone(),
            count,
            device: device.to_owned(),
            session,
        })
    }

    /// The sessions open now: each device's name and since when.
    #[must_use]
    pub fn sessions(&self) -> Vec<(String, Now)> {
        let mut rows: Vec<_> = self.lock().sessions.values().cloned().collect();
        rows.sort();
        rows
    }
}

impl Drop for Held {
    fn drop(&mut self) {
        let mut inner = self.registry.lock();
        if let Some(n) = inner.held.get_mut(&(self.count, self.device.clone())) {
            *n = n.saturating_sub(1);
        }
        if let Some(id) = self.session {
            inner.sessions.remove(&id);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Count, Registry};
    use std::sync::Arc;

    #[test]
    fn a_device_holds_up_to_its_limit_and_gets_it_back() {
        let r = Arc::new(Registry::default());
        let a = r.take(Count::Upload, "alice-laptop", 2, 0).unwrap();
        let _b = r.take(Count::Upload, "alice-laptop", 2, 0).unwrap();
        assert!(r.take(Count::Upload, "alice-laptop", 2, 0).is_none());
        assert!(r.take(Count::Upload, "build-2", 2, 0).is_some());
        drop(a);
        assert!(r.take(Count::Upload, "alice-laptop", 2, 0).is_some());
        let s = r.take(Count::Session, "alice-laptop", 1, 7).unwrap();
        assert_eq!(r.sessions(), vec![("alice-laptop".to_owned(), 7)]);
        drop(s);
        assert_eq!(r.sessions(), vec![]);
    }
}
