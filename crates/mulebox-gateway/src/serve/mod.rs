//! The gateway's service (design.md, The gateway as built): `mulebox-gateway --store <dir> serve`,
//! a systemd service under the gateway's own user. While a relay's lock is open it holds the home's
//! control connection to it (control.rs), one line and one loop a relay (lines.rs); for each device a relay announces it opens an
//! accept connection and ends the inner TLS there (accept.rs, session.rs); each request is checked and passed
//! to the coordinator's remote entry, a Unix socket on the node, with the device's identity
//! (exec.rs, entry.rs). It reads its store every second (state.rs) and writes what it holds to
//! `status.json` (status.rs).

mod accept;
mod control;
mod decoys;
mod entry;
mod exec;
mod flood;
pub mod hello;
mod lines;
pub mod log;
mod own;
pub mod registry;
mod session;
pub mod state;
mod status;
mod until;
mod upgrade;

use std::path::{Path, PathBuf};
use std::sync::{Arc, RwLock};
use std::time::Duration;

use rustls::ServerConfig;
use tokio::sync::{Notify, watch};

use crate::relays::{self, FIRST};
use crate::store::Store;
use crate::{Error, Now, Settings, always, authority, reserve};
use decoys::Decoys;
use lines::Links;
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

pub struct Shared {
    pub config: Config,
    pub dir: Arc<Path>,
    pub snapshot: watch::Receiver<Arc<Snapshot>>,
    tls: RwLock<Arc<ServerConfig>>,
    pub registry: Arc<Registry>,
    /// The line to each relay.
    pub links: Links,
    /// How much each relay's refusals may cost.
    pub flood: flood::Flood,
    /// The decoys on the relays' VPSes, and their uses.
    decoys: Decoys,
    /// A line changed: the status is written at once.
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

/// Each lock as it was last said, whoever wrote it down: one that an older gateway shut, or that could not be
/// listed as every lock was shut, is shut. One relay that does not read is shut anyway, and stops no other.
fn settle(dir: &Path) -> Result<(), Error> {
    let store = Store::open(dir)?;
    reserve::keep(&store);
    for id in relays::every_place(dir)? {
        let of = if id == FIRST { "the first relay" } else { &id };
        match always::settle(&store, &id) {
            Ok(false) => {}
            Ok(true) => log::say(&format!(
                "the lock of {of} was shut, or set for a time, while its files stayed: it is as was last said"
            )),
            Err(e) if id == FIRST => return Err(e),
            Err(e) => log::say(&format!("{of} does not read, so it is shut: {e}")),
        }
    }
    Ok(())
}

/// Before the first line is dialled: the locks settled, and one that is open again after an older gateway ran is
/// said in the journal.
fn begin(dir: &Path, now: Now) -> Result<(), Error> {
    settle(dir)?;
    for line in always::open_again(dir, now)? {
        log::say(&line);
    }
    Ok(())
}

/// Serves until `stop` ends.
///
/// # Errors
/// A store with no trust root yet, or one that cannot be read.
pub async fn run(config: Config, stop: impl Future<Output = ()>) -> Result<(), Error> {
    let dir: Arc<Path> = Arc::from(config.store.as_path());
    let now = (config.clock)();
    let tls = server_config(&dir, now)?;
    begin(&dir, now)?;
    let (tx, rx) = watch::channel(Arc::new(Snapshot::load(&dir, now, &config.settings)));
    let shared = Arc::new(Shared {
        dir: dir.clone(),
        snapshot: rx,
        tls: RwLock::new(tls),
        registry: Arc::new(Registry::default()),
        links: Links::default(),
        flood: flood::Flood::default(),
        decoys: Decoys::default(),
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
        () = lines::hold_all(shared.clone()) => {}
        () = stop => {}
    }
    shared.keep_decoys(true);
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
