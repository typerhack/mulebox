//! The gateway's service (design.md, The gateway as built): `mulebox-gateway --store <dir> serve`,
//! a systemd service under the gateway's own user. While away mode is on it holds the home's
//! control connection to the relay (control.rs); for each device the relay announces it opens an
//! accept connection and ends the inner TLS there (accept.rs, session.rs); each request is checked and passed
//! to the coordinator's remote entry, a Unix socket on the node, with the device's identity
//! (exec.rs, entry.rs). It reads its store every second (state.rs) and writes what it holds to
//! `status.json` (status.rs).

mod accept;
mod control;
mod entry;
mod exec;
pub mod hello;
pub mod log;
mod own;
pub mod registry;
mod session;
pub mod state;
mod status;
mod upgrade;

use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, RwLock};
use std::time::Duration;

use rustls::ServerConfig;
use tokio::sync::{Notify, watch};

use crate::store::Store;
use crate::{Error, Now, Settings, always, authority};
use hello::Ends;
use registry::Registry;
use state::Snapshot;

/// Where the coordinator's remote entry listens, as the one-time sudo step makes its folder.
pub const ENTRY: &str = "/var/lib/mulebox-remote/entry.sock";
/// How often the gateway's own certificate is looked at, renewed when it has 30 days left.
const RENEW_EVERY: Duration = Duration::from_hours(6);

#[derive(Clone)]
pub struct Config {
    pub store: PathBuf,
    pub entry: PathBuf,
    pub settings: Settings,
    pub clock: fn() -> Now,
    /// How long a session may go with nothing heard from its device ([`mulebox_remote::SILENCE`]).
    pub silence: Duration,
}

/// The connection to the relay as the service last saw it.
#[derive(Default, Clone)]
pub struct Link {
    pub connected_since: Option<Now>,
    pub last_error: Option<String>,
    pub last_error_kind: Option<&'static str>,
    pub last_error_at: Option<Now>,
    pub listed: usize,
    /// When the relay stops by itself, while connected to one that says it.
    pub ends: Ends,
    /// Which relay this is about, by when its token was set.
    pub relay_set_at: Option<Now>,
}

pub struct Shared {
    pub config: Config,
    pub dir: Arc<Path>,
    pub snapshot: watch::Receiver<Arc<Snapshot>>,
    tls: RwLock<Arc<ServerConfig>>,
    pub registry: Arc<Registry>,
    pub link: Mutex<Link>,
    /// The link changed: the status is written at once.
    pub told: Notify,
}

impl Shared {
    #[must_use]
    pub fn now(&self) -> Now {
        (self.config.clock)()
    }

    #[must_use]
    pub fn tls(&self) -> Arc<ServerConfig> {
        self.tls
            .read()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .clone()
    }

    /// The store as it is now, where the `snapshot` is up to a second old.
    ///
    /// # Errors
    /// The read's own thread failing; a store that cannot be read admits nobody.
    pub async fn fresh(&self) -> Result<Snapshot, tokio::task::JoinError> {
        let (dir, now, settings) = (self.dir.clone(), self.now(), self.config.settings);
        tokio::task::spawn_blocking(move || Snapshot::load(&dir, now, &settings)).await
    }

    pub fn set_link(&self, change: impl FnOnce(&mut Link)) {
        change(
            &mut self
                .link
                .lock()
                .unwrap_or_else(std::sync::PoisonError::into_inner),
        );
        self.told.notify_one();
    }

    #[must_use]
    pub fn link(&self) -> Link {
        self.link
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .clone()
    }
}

fn server_config(dir: &Path, now: Now) -> Result<Arc<ServerConfig>, Error> {
    let store = Store::open(dir)?;
    let identity = authority::identity(&store, now)?;
    Ok(mulebox_tls::server_config(
        &identity.root,
        identity.cert,
        identity.key,
    )?)
}

/// Serves until `stop` ends.
///
/// # Errors
/// A store with no trust root yet, or one that cannot be read.
pub async fn run(config: Config, stop: impl Future<Output = ()>) -> Result<(), Error> {
    let dir: Arc<Path> = Arc::from(config.store.as_path());
    let now = (config.clock)();
    let tls = server_config(&dir, now)?;
    if always::settle(&Store::open(&dir)?)? {
        log::say(
            "the lock was set for a time, or shut, by an older gateway: always connected is off",
        );
    }
    let (tx, rx) = watch::channel(Arc::new(Snapshot::load(&dir, now, &config.settings)));
    let shared = Arc::new(Shared {
        dir: dir.clone(),
        snapshot: rx,
        tls: RwLock::new(tls),
        registry: Arc::new(Registry::default()),
        link: Mutex::new(Link::default()),
        told: Notify::new(),
        config,
    });
    log::say(&format!(
        "{} serves, its remote entry {}",
        mulebox_common::version_line("mulebox-gateway"),
        shared.config.entry.display()
    ));
    tokio::spawn(state::keep_reading(
        dir,
        shared.config.settings,
        shared.config.clock,
        tx,
    ));
    tokio::spawn(status::keep_writing(shared.clone()));
    tokio::spawn(renew(shared.clone()));
    tokio::select! {
        () = control::run(shared.clone()) => {}
        () = stop => {}
    }
    status::write(&shared, false);
    log::say("stopped");
    Ok(())
}

/// Looks at the gateway's certificate now and then, and serves a renewed one from then on.
async fn renew(shared: Arc<Shared>) {
    loop {
        tokio::time::sleep(RENEW_EVERY).await;
        let (dir, now) = (shared.dir.clone(), shared.now());
        match tokio::task::spawn_blocking(move || server_config(&dir, now)).await {
            Ok(Ok(fresh)) => {
                *shared
                    .tls
                    .write()
                    .unwrap_or_else(std::sync::PoisonError::into_inner) = fresh;
            }
            Ok(Err(e)) => log::say(&format!("the gateway's certificate: {e}")),
            Err(e) => log::say(&format!("the gateway's certificate: {e}")),
        }
    }
}
