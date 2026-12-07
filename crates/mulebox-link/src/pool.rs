//! The sessions `mulebox-link hold` keeps warm (design.md, Speed, One held session): each idle one
//! in a task of its own that pings the gateway every [`HEARTBEAT`] and reads its pongs, so the
//! gateway keeps it; a session that breaks or that the gateway ends (a revoked device, away mode
//! off, its day over) is dropped, never handed out. A call takes one, or connects a new one, and
//! the pool starts connecting the next at once, so calls one after another find one ready.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex, PoisonError};
use std::time::{Duration, SystemTime};

use mulebox_remote::HEARTBEAT;
use mulebox_remote::device::{self, CallError, Remote};
use mulebox_remote::frames::{Frame, Kind};
use tokio::sync::oneshot;
use tokio::task::JoinHandle;

use crate::call;

/// Sessions kept ready, and the most kept idle.
const WARM: usize = 1;
const MOST_IDLE: usize = 2;
/// An idle session with no pong for this long is dropped: the network went quiet under it.
const PONG_WAIT: Duration = Duration::from_secs(10);

/// A session and the pairing it was made with ([`Pool::take`], [`Pool::give`]).
pub struct Taken {
    pub session: Remote,
    generation: u64,
}

struct Idle {
    take: oneshot::Sender<()>,
    task: JoinHandle<Option<Remote>>,
}

pub struct Pool {
    dir: PathBuf,
    idle: Mutex<Vec<Idle>>,
    /// The pairing the idle sessions were made with: a new pairing drops them, and a session
    /// made with an older one (in a call, or connecting then) is never kept.
    pairing: Mutex<Option<SystemTime>>,
    generation: AtomicU64,
}

impl Pool {
    pub fn new(dir: &Path) -> Arc<Self> {
        Arc::new(Self {
            dir: dir.to_owned(),
            idle: Mutex::new(Vec::new()),
            pairing: Mutex::new(None),
            generation: AtomicU64::new(0),
        })
    }

    /// A session for one call: a warm one, else a new one. Starts warming the next.
    ///
    /// # Errors
    /// The pairing not readable (exit code and words), or connecting failing.
    pub async fn take(self: &Arc<Self>) -> Result<Taken, (u8, String, CallError)> {
        self.forget_if_paired_again();
        let generation = self.generation.load(Ordering::SeqCst);
        let found = self.take_idle().await;
        self.warm();
        let session = match found {
            Some(session) => session,
            None => self.connect().await?,
        };
        Ok(Taken {
            session,
            generation,
        })
    }

    /// A session whose call ended cleanly, kept for the next if its pairing is still the one.
    pub fn give(&self, taken: Taken) {
        if taken.generation != self.generation.load(Ordering::SeqCst) {
            return;
        }
        let mut idle = self.idle.lock().unwrap_or_else(PoisonError::into_inner);
        if idle.len() < MOST_IDLE {
            idle.push(keep(taken.session));
        }
    }

    async fn take_idle(&self) -> Option<Remote> {
        loop {
            let next = self
                .idle
                .lock()
                .unwrap_or_else(PoisonError::into_inner)
                .pop()?;
            let _ = next.take.send(());
            if let Ok(Some(session)) = next.task.await {
                return Some(session);
            }
        }
    }

    fn warm(self: &Arc<Self>) {
        let count = self
            .idle
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .len();
        if count >= WARM {
            return;
        }
        let pool = Arc::clone(self);
        let generation = self.generation.load(Ordering::SeqCst);
        tokio::spawn(async move {
            if let Ok(session) = pool.connect().await {
                pool.give(Taken {
                    session,
                    generation,
                });
            }
        });
    }

    async fn connect(&self) -> Result<Remote, (u8, String, CallError)> {
        let creds = call::credentials(&self.dir)
            .map_err(|(code, why)| (code, why.clone(), CallError::Broken(why)))?;
        device::connect(creds).await.map_err(|e| {
            let (code, why) = call::said(&e);
            (code, why, e)
        })
    }

    fn forget_if_paired_again(&self) {
        let now = std::fs::metadata(self.dir.join("pairing.json"))
            .and_then(|m| m.modified())
            .ok();
        let mut seen = self.pairing.lock().unwrap_or_else(PoisonError::into_inner);
        if *seen != now {
            *seen = now;
            self.generation.fetch_add(1, Ordering::SeqCst);
            self.idle
                .lock()
                .unwrap_or_else(PoisonError::into_inner)
                .clear(); // their tasks end when `take` is dropped
        }
    }
}

/// Keeps `session` alive until it is taken: pings, reads pongs, drops it on anything else or on
/// a ping left unanswered for [`PONG_WAIT`].
fn keep(mut session: Remote) -> Idle {
    let (take, mut taken) = oneshot::channel();
    let task = tokio::spawn(async move {
        let mut tick = tokio::time::interval(HEARTBEAT);
        let mut buf = vec![0u8; 16 * 1024];
        let mut waiting: Option<tokio::time::Instant> = None; // since the ping not yet answered
        loop {
            let deadline = waiting.map(|since| since + PONG_WAIT);
            tokio::select! {
                asked = &mut taken => return asked.is_ok().then_some(session),
                _ = tick.tick() => {
                    session.send(&Frame::new(Kind::Ping, Vec::new())).await.ok()?;
                    waiting.get_or_insert_with(tokio::time::Instant::now);
                }
                () = tokio::time::sleep_until(deadline.unwrap_or_else(far)), if deadline.is_some() => {
                    return None;
                }
                got = session.read_frame(&mut buf) => match got {
                    Ok(Some(frame)) if frame.kind == Kind::Pong => waiting = None,
                    _ => return None,
                },
            }
        }
    });
    Idle { take, task }
}

fn far() -> tokio::time::Instant {
    tokio::time::Instant::now() + Duration::from_hours(1)
}
