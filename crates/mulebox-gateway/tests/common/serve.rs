//! The whole path in this process: a relay (crates/mulebox-relay, as on the VPS) on a loopback
//! port, the gateway's service over a store with one paired device, a stand-in for the
//! coordinator's remote entry on a Unix socket, and the device's side (mulebox-remote, device.rs).

use std::path::{Path, PathBuf};
use std::sync::atomic::AtomicBool;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use mulebox_gateway::serve::{self, Config};
use mulebox_gateway::store::Store;
use mulebox_gateway::{Settings, away, now, relay_link};
use mulebox_relay::config::Settings as RelaySettings;
use mulebox_relay::hub::Hub;
use mulebox_relay::{homes, server};
use mulebox_remote::device::{self, Credentials, Session};
use mulebox_remote::dial;
use mulebox_remote::frames::{self, Exit, Frame, Kind};
use mulebox_tls::{Fingerprint, Key};
use serde_json::{Value, json};
use tokio::io::AsyncWriteExt as _;
use tokio::net::{TcpListener, UnixListener, UnixStream};
use tokio::sync::oneshot;

use super::{TempStore, device_key, pair, tls::cert};

/// What the stand-in entry was asked: each request's header, and whether its connection closed.
#[derive(Default)]
pub struct Seen {
    pub headers: Vec<Value>,
    pub closed: usize,
    /// Set: the answer to an upgrade's `release_check` waits until it is not.
    pub hold_check: bool,
}

pub struct World {
    pub store: TempStore,
    pub relay: std::net::SocketAddr,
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
        let state = short_dir(&format!("{tag}-relay"));
        std::fs::set_permissions(&state, std::os::unix::fs::PermissionsExt::from_mode(0o700))
            .unwrap();
        let home_token = homes::add(&state, "home-a", false).unwrap();
        let settings = RelaySettings {
            listen: "127.0.0.1:0".parse().unwrap(),
            state: state.clone(),
            status_file: None,
            ..RelaySettings::default()
        };
        let listener = TcpListener::bind(settings.listen).await.unwrap();
        let relay = listener.local_addr().unwrap();
        let (relay_stop, stopped) = oneshot::channel::<()>();
        tokio::spawn(server::serve(listener, Hub::new(settings), async {
            let _ = stopped.await;
        }));
        let seen_as = match stalled {
            Some(stalled) => super::tamper::line(relay, stalled).await,
            None => relay,
        };
        let url = format!("ws://{seen_as}");
        relay_link::set(&store.open(), &url, &home_token, "test", now()).unwrap();
        if away_on {
            away::on(&store.open(), Some(3600), "test", now()).unwrap();
        }
        let entry_dir = short_dir(tag);
        let entry = entry_dir.join("entry.sock");
        let seen = Arc::new(Mutex::new(Seen::default()));
        tokio::spawn(stand_in_entry(
            UnixListener::bind(&entry).unwrap(),
            seen.clone(),
        ));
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
            relay,
            seen,
            device_key: key,
            paired,
            entry,
            folders: vec![state, entry_dir],
            _stops: vec![relay_stop, gateway_stop],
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
        away::status(&self.store(), now()).unwrap()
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

/// The coordinator's remote entry, stood in for: it echoes a request's input back with the
/// header it got, except `watch`, which streams a line every 50 ms until its connection closes,
/// and `logs`, which sends as many bytes as its body's `bytes` says.
async fn stand_in_entry(listener: UnixListener, seen: Arc<Mutex<Seen>>) {
    loop {
        let Ok((stream, _)) = listener.accept().await else {
            return;
        };
        let seen = seen.clone();
        tokio::spawn(async move { answer(stream, &seen).await });
    }
}

async fn answer(mut stream: UnixStream, seen: &Mutex<Seen>) {
    let Ok(Some(open)) = frames::read(&mut stream).await else {
        return;
    };
    let header: Value = serde_json::from_slice(&open.body).unwrap();
    seen.lock().unwrap().headers.push(header.clone());
    let mut input = Vec::new();
    loop {
        match frames::read(&mut stream).await {
            Ok(Some(f)) if f.kind == Kind::Data => input.extend_from_slice(&f.body),
            Ok(Some(f)) if f.kind == Kind::End => break,
            _ => break,
        }
        if header["op"] == "rpc" && input.contains(&b'\n') {
            break;
        }
    }
    let watching =
        serde_json::from_slice::<Value>(input.split(|b| *b == b'\n').next().unwrap_or_default())
            .is_ok_and(|v| v["type"] == "watch");
    if watching {
        while frames::write(&mut stream, &Frame::new(Kind::Data, b"tick\n".to_vec()))
            .await
            .is_ok()
        {
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        seen.lock().unwrap().closed += 1;
        return;
    }
    let first = if header["op"] == "rpc" {
        input.split(|b| *b == b'\n').next().unwrap_or_default()
    } else {
        &[]
    };
    if let Some(count) = asked_bytes(first) {
        if frames::write_data(&mut stream, &vec![b'l'; count])
            .await
            .is_err()
        {
            seen.lock().unwrap().closed += 1;
            return;
        }
        let _ = frames::write(&mut stream, &Frame::json(Kind::Exit, &Exit::default())).await;
        return;
    }
    if let Some(answer) = release_check(first) {
        while seen.lock().unwrap().hold_check {
            tokio::time::sleep(Duration::from_millis(5)).await;
        }
        let _ = frames::write(&mut stream, &Frame::new(Kind::Data, answer.into_bytes())).await;
        let _ = frames::write(&mut stream, &Frame::json(Kind::Exit, &Exit::default())).await;
        return;
    }
    let reply = json!({
        "header": header,
        "input": input.len(),
        "first": String::from_utf8_lossy(first),
    })
    .to_string();
    let _ = frames::write_data(&mut stream, reply.as_bytes()).await;
    let exit = Exit {
        code: 0,
        project: Some("example-app".into()),
        ..Exit::default()
    };
    let _ = frames::write(&mut stream, &Frame::json(Kind::Exit, &exit)).await;
    let _ = stream.shutdown().await;
}

pub fn requests_log(dir: &Path) -> Vec<Value> {
    std::fs::read_to_string(dir.join("requests.jsonl"))
        .unwrap_or_default()
        .lines()
        .map(|l| serde_json::from_str(l).unwrap())
        .collect()
}

fn asked_bytes(first: &[u8]) -> Option<usize> {
    let line: Value = serde_json::from_slice(first).ok()?;
    let count = line["body"]["bytes"].as_u64()?;
    (line["type"] == "logs").then(|| usize::try_from(count).unwrap())
}

/// The coordinator's answer to an upgrade's `release_check`: it can, except for 9.9.9, which the
/// node already runs.
fn release_check(first: &[u8]) -> Option<String> {
    let line: Value = serde_json::from_slice(first).ok()?;
    if line["type"] != "upgrade" || line["body"]["action"] != "release_check" {
        return None;
    }
    let reply = if line["body"]["version"] == "9.9.9" {
        json!({"type": "error", "body": {"error_code": "upgrade.not_newer",
                                         "message": "build-1 already runs mulebox (9.9.9)"}})
    } else {
        json!({"type": "upgrade_ok", "body": {"can": true}})
    };
    Some(format!("{reply}\n"))
}
