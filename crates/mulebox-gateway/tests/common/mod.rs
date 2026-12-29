//! A store in a temporary folder, a device key, and codes as the owner's app would show them.

#![allow(dead_code)] // each test file uses its own part of this

pub mod entry;
pub mod fake;
pub mod relay;
pub mod serve;
pub mod tamper;
pub mod tls;

use std::path::PathBuf;
use std::sync::atomic::{AtomicU32, Ordering};

use mulebox_gateway::devices::Role;
use mulebox_gateway::pairing::{self, Begin, Finish};
use mulebox_gateway::relays::FIRST;
use mulebox_gateway::store::Store;
use mulebox_gateway::{Now, Settings, away, relay_link, totp, two_factor};
use mulebox_tls::{Algorithm, Key};
use serde_json::Value;

/// 2026-12-06 12:00:00 UTC: a fixed clock, moved by hand.
pub const T0: Now = 1_796_558_400;

pub const HOME_TOKEN: &str =
    "mbh1_0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

pub struct TempStore {
    pub dir: PathBuf,
}

impl TempStore {
    pub fn new() -> Self {
        static NEXT: AtomicU32 = AtomicU32::new(0);
        let dir = std::env::temp_dir().join(format!(
            "mulebox-gateway-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::SeqCst)
        ));
        let _ = std::fs::remove_dir_all(&dir);
        Self { dir }
    }

    pub fn open(&self) -> Store {
        Store::open(&self.dir).unwrap()
    }
}

impl Drop for TempStore {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.dir);
    }
}

/// The mode for trying it out (`request --unprotected`), where the first pairing sets 2FA up:
/// most pairing tests start from an empty store. init.rs tests the gateway's own store, where
/// only `init` makes the secret.
pub fn settings() -> Settings {
    Settings {
        setup_at_pairing: true,
        ..Settings::default()
    }
}

/// The gateway's own store: pairing never makes a secret.
pub fn protected() -> Settings {
    Settings::default()
}

pub fn device_key() -> Key {
    Key::generate(Algorithm::Ed25519).unwrap()
}

pub fn begin_ask(name: &str, key: &Key, setup_ok: bool) -> Begin {
    Begin {
        name: name.into(),
        algorithm: key.algorithm().name().into(),
        public_key: mulebox_common::hex::encode(key.public().bits()),
        projects: vec!["example-app".into()],
        role: Role::Device,
        label: "build-1".into(),
        setup_ok,
    }
}

/// The code the owner's app shows at `now`, read from the store as the app read the QR code.
pub fn app_code(store: &Store, now: Now) -> String {
    let text = store.read(two_factor::FILE).unwrap().unwrap();
    let saved: Value = serde_json::from_str(&text).unwrap();
    let secret = totp::from_base32(saved["secret"].as_str().unwrap()).unwrap();
    totp::code_at(&secret, totp::step_of(now))
}

/// A code that is not the one of `now`'s steps.
pub fn wrong_code(store: &Store, now: Now) -> String {
    let right: u32 = app_code(store, now).parse().unwrap();
    format!("{:06}", (right + 500_000) % 1_000_000)
}

/// Pairs `name` from start to end at `now`; the finish reply.
pub fn pair(store: &Store, name: &str, key: &Key, now: Now) -> Value {
    let s = settings();
    let begun = pairing::begin(store, begin_ask(name, key, true), "test", now, &s).unwrap();
    let finish = Finish {
        pairing: begun["pairing"].as_str().unwrap().into(),
        code: app_code(store, now),
    };
    pairing::finish(store, &finish, "test", now, &s).unwrap()
}

pub fn audit_events(store: &Store) -> Vec<String> {
    store
        .read("audit.jsonl")
        .unwrap()
        .unwrap_or_default()
        .lines()
        .map(|l| {
            serde_json::from_str::<Value>(l).unwrap()["event"]
                .as_str()
                .unwrap()
                .to_owned()
        })
        .collect()
}

/// The first relay's lock open for `seconds`, with a relay to have one.
pub fn open_for(store: &Store, seconds: i64, now: Now) {
    if store.read(relay_link::FILE).unwrap().is_none() {
        relay_link::set(store, "wss://m.example.com", HOME_TOKEN, "test", now).unwrap();
    }
    away::on(store, FIRST, Some(seconds), "test", now).unwrap();
}

/// What `away_status` says at `now`.
pub fn status(store: &Store, now: Now) -> Value {
    away::status(store, now, &protected()).unwrap()
}
