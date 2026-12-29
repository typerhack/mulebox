//! The whole path in this process: a relay (crates/mulebox-relay, as on the VPS) on a loopback
//! port, the gateway's service over a store with one paired device, a stand-in for the
//! coordinator's remote entry on a Unix socket, and the device's side (mulebox-remote, device.rs).

use std::path::{Path, PathBuf};
use std::sync::atomic::AtomicBool;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use mulebox_gateway::relays::FIRST;
use mulebox_gateway::serve::{self, Config};
use mulebox_gateway::store::Store;
use mulebox_gateway::{Settings, away, now, relay_link};
use mulebox_remote::device::{self, Credentials, Session};
use mulebox_remote::dial;
use mulebox_remote::frames::{self, Exit};
use mulebox_tls::{Fingerprint, Key};
use serde_json::{Value, json};
use tokio::net::UnixListener;
use tokio::sync::oneshot;

use super::entry::{Seen, stand_in};
use super::relay::Relay;
use super::{TempStore, device_key, pair, tls::cert};

pub struct World {
    pub store: TempStore,
    pub relay: std::net::SocketAddr,
    pub first: Relay,
    pub seen: Arc<Mutex<Seen>>,
    pub device_key: Key,
    pub paired: Value,
    pub entry: PathBuf,
    folders: Vec<PathBuf>,
    _stops: Vec<oneshot::Sender<()>>,
}

impl Drop for World {
    fn drop(&mut self) {
        for folder in &self.folders {
            let _ = std::fs::remove_dir_all(folder);
        }
    }
}

pub fn short_dir(tag: &str) -> PathBuf {
    let dir = PathBuf::from(format!("/tmp/mbg-{}-{tag}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

impl World {
    /// Everything up, with away mode on unless `away` is false.
    pub async fn start(tag: &str, away_on: bool) -> Self {
        Self::start_with(tag, away_on, mulebox_remote::SILENCE).await
    }

    /// The same, with away mode on and the gateway behind a line that stops once told to.
    pub async fn start_stalling(tag: &str) -> (Self, Arc<AtomicBool>) {
        let stalled = Arc::new(AtomicBool::new(false));
        let line = Some(stalled.clone());
        let world = Self::begin(tag, true, mulebox_remote::SILENCE, line).await;
        (world, stalled)
    }

    /// The same, with a gateway that takes a device silent for `silence` as gone.
    pub async fn start_with(tag: &str, away_on: bool, silence: Duration) -> Self {
        Self::begin(tag, away_on, silence, None).await
    }

    async fn begin(
        tag: &str,
        away_on: bool,
        silence: Duration,
        stalled: Option<Arc<AtomicBool>>,
    ) -> Self {
        let store = TempStore::new();
        let key = device_key();
        let paired = pair(&store.open(), "alice-laptop", &key, now());
        let relay = Relay::start(tag);
        let seen_as = match stalled {
            Some(stalled) => super::tamper::line(relay.addr, stalled).await,
            None => relay.addr,
        };
        let url = format!("ws://{seen_as}");
        relay_link::set(&store.open(), &url, &relay.home_token, "test", now()).unwrap();
        if away_on {
            away::on(&store.open(), FIRST, Some(3600), "test", now()).unwrap();
        }
        let entry_dir = short_dir(tag);
        let entry = entry_dir.join("entry.sock");
        let seen = Arc::new(Mutex::new(Seen::default()));
        tokio::spawn(stand_in(UnixListener::bind(&entry).unwrap(), seen.clone()));
        let (gateway_stop, stopped) = oneshot::channel::<()>();
        let config = Config {
            store: store.dir.clone(),
            entry: entry.clone(),
            settings: Settings::default(),
            clock: now,
            silence,
        };
        tokio::spawn(serve::run(config, async {
            let _ = stopped.await;
        }));
        let world = Self {
            store,
            relay: relay.addr,
            first: relay,
            seen,
            device_key: key,
            paired,
            entry,
            folders: vec![entry_dir],
            _stops: vec![gateway_stop],
        };
        if away_on {
            world.wait_connected().await;
        }
        world
    }

    pub fn store(&self) -> Store {
        self.store.open()
    }

    pub fn status(&self) -> Value {
        super::status(&self.store(), now())
    }

    /// Until the service wrote that it holds the relay's connection (it writes every 5 s).
    pub async fn wait_connected(&self) {
        for _ in 0..200 {
            if self.status()["service"]["connected"] == true {
                return;
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        panic!("the gateway did not connect: {}", self.status());
    }

    pub fn credentials(&self, relay: std::net::SocketAddr) -> Credentials {
        let pin = self.paired["gateway_pin"].as_str().unwrap();
        let pin = mulebox_common::hex::decode(pin.strip_prefix("sha256:").unwrap()).unwrap();
        Credentials {
            root: cert(self.paired["root_certificate"].as_str().unwrap()),
            gateway_pin: Fingerprint(pin.try_into().unwrap()),
            cert: cert(self.paired["certificate"].as_str().unwrap()),
            key: self.device_key.der(),
            relay: dial::parse(&format!("ws://{relay}")).unwrap(),
            token: self.paired["relay_token"].as_str().unwrap().to_owned(),
        }
    }

    pub async fn session(&self) -> Session {
        device::connect(self.credentials(self.relay)).await.unwrap()
    }
}

/// Runs one request with `input`; its output and exit.
pub async fn call(session: &mut Session, op: &str, args: &[&str], input: &[u8]) -> (Vec<u8>, Exit) {
    let open = frames::Open {
        op: op.into(),
        args: args.iter().map(|a| (*a).into()).collect(),
    };
    let mut out = Vec::new();
    let exit = session
        .call(&open, input, &mut out, tokio::io::sink())
        .await
        .unwrap();
    (out, exit)
}

pub fn rpc_line(kind: &str, body: &Value) -> Vec<u8> {
    let mut line =
        serde_json::to_vec(&json!({"v": 1, "type": kind, "request_id": "req-1", "body": body}))
            .unwrap();
    line.push(b'\n');
    line
}

pub fn requests_log(dir: &Path) -> Vec<Value> {
    std::fs::read_to_string(dir.join("requests.jsonl"))
        .unwrap_or_default()
        .lines()
        .map(|l| serde_json::from_str(l).unwrap())
        .collect()
}
