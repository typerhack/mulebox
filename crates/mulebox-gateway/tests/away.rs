//! Away mode, the relay's settings, the limits, a device's relay token and the gateway's own
//! certificate, as the store keeps them (M27.6).

mod common;

use common::{T0, TempStore, app_code, device_key, pair};
use mulebox_gateway::{DAY, authority, away, devices, limits, relay_link, request};
use serde_json::{Value, json};

const HOME_TOKEN: &str = "mbh1_0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

fn ask(store: &mulebox_gateway::store::Store, line: &Value, now: i64) -> Value {
    request::answer(store, &line.to_string(), now, &common::settings())
}

#[test]
fn away_mode_is_on_for_its_time_and_ends_by_itself() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60); // sets 2FA up
    assert_eq!(away::status(&store, T0).unwrap()["away"], false);
    let on = ask(
        &store,
        &json!({"command": "away_on", "by": "home", "seconds": 7200, "code": app_code(&store, T0)}),
        T0,
    );
    assert_eq!(
        (on["ok"].clone(), on["away"].clone(), on["until"].clone()),
        (json!(true), json!(true), json!(T0 + 7200))
    );
    assert_eq!(away::status(&store, T0 + 7200).unwrap()["away"], false);
    for (i, seconds) in [0, 30, 8 * DAY].into_iter().enumerate() {
        let at = T0 + 30 * (i64::try_from(i).unwrap() + 1);
        let refused = ask(
            &store,
            &json!({"command": "away_on", "seconds": seconds, "code": app_code(&store, at)}),
            at,
        );
        assert_eq!(refused["error"], "remote.request_invalid", "{seconds}");
    }
    let at = T0 + 120;
    let default = ask(
        &store,
        &json!({"command": "away_on", "code": app_code(&store, at)}),
        at,
    );
    assert_eq!(default["until"], at + away::DEFAULT_S);
    let off = ask(
        &store,
        &json!({"command": "away_off", "by": "home"}),
        at + 1,
    );
    assert_eq!(off["away"], false);
    let audit = store.read("audit.jsonl").unwrap().unwrap();
    assert!(audit.contains("away_on") && audit.contains("away_off"));
}

#[test]
fn the_relay_is_kept_without_its_token_showing() {
    let t = TempStore::new();
    let store = t.open();
    assert!(relay_link::set(&store, "ws://m.example.com", HOME_TOKEN, "test", T0).is_err());
    assert!(relay_link::set(&store, "wss://m.example.com", "mbd1_00", "test", T0).is_err());
    let kept = relay_link::set(&store, "wss://m.example.com", HOME_TOKEN, "test", T0).unwrap();
    assert_eq!(kept["url"], "wss://m.example.com:443/mulebox/relay");
    let status = away::status(&store, T0).unwrap().to_string();
    let listed = ask(&store, &json!({"command": "list"}), T0).to_string();
    let audit = store.read("audit.jsonl").unwrap().unwrap();
    for text in [&status, &listed, &audit] {
        assert!(!text.contains(HOME_TOKEN));
    }
    assert!(status.contains("m.example.com"));
    ask(&store, &json!({"command": "relay_forget"}), T0);
    assert_eq!(away::status(&store, T0).unwrap()["relay"], Value::Null);
}

#[test]
fn limits_change_one_at_a_time_and_stay_limits() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60); // sets 2FA up
    let read = ask(&store, &json!({"command": "limits"}), T0);
    assert_eq!(read["limits"]["uploads"], 2);
    assert_eq!(read["limits"]["queued_jobs"], 20);
    let set = ask(
        &store,
        &json!({"command": "limits", "set": {"uploads": 3}, "code": app_code(&store, T0)}),
        T0,
    );
    assert_eq!(
        (
            set["limits"]["uploads"].clone(),
            set["limits"]["watches"].clone()
        ),
        (json!(3), json!(8))
    );
    for bad in [
        json!({"uploads": 0}),
        json!({"watches": 10_000}),
        json!({"shells": 1}),
    ] {
        let refused = ask(
            &store,
            &json!({"command": "limits", "set": bad, "code": app_code(&store, T0 + 30)}),
            T0 + 30,
        );
        assert_eq!(refused["error"], "remote.request_invalid");
    }
    assert_eq!(limits::load(&store).unwrap().uploads, 3);
}

#[test]
fn a_device_gets_its_relay_token_once_and_the_store_its_hash() {
    let t = TempStore::new();
    let store = t.open();
    relay_link::set(&store, "wss://m.example.com", HOME_TOKEN, "test", T0).unwrap();
    let done = pair(&store, "alice-laptop", &device_key(), T0);
    let token = done["relay_token"].as_str().unwrap();
    assert!(token.starts_with("mbd1_"));
    assert_eq!(done["relay"], "wss://m.example.com:443/mulebox/relay");
    let table: devices::Devices = store.read_json(devices::FILE).unwrap().unwrap();
    assert_eq!(
        table.devices[0].relay_hash.as_deref(),
        Some(mulebox_relay::token::hash(token).as_str())
    );
    let everything = std::fs::read_dir(&t.dir)
        .unwrap()
        .map(|e| std::fs::read_to_string(e.unwrap().path()).unwrap_or_default())
        .collect::<String>();
    assert!(
        !everything.contains(token),
        "the token itself is kept nowhere on the node"
    );
}

#[test]
fn the_gateways_certificate_is_renewed_for_the_same_key_before_it_ends() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0);
    let first = authority::identity(&store, T0).unwrap();
    let again = authority::identity(&store, T0 + 30 * DAY).unwrap();
    assert_eq!(first.cert, again.cert, "60 days left: kept");
    let renewed = authority::identity(&store, T0 + 70 * DAY).unwrap();
    assert_ne!(first.cert, renewed.cert);
    assert_eq!(renewed.cert_until, T0 + 70 * DAY - 300 + 90 * DAY);
    let pin = authority::load(&store).unwrap().unwrap().gateway_pin;
    assert_eq!(
        pin,
        mulebox_tls::Fingerprint::of_spki(webpki_spki(&renewed.cert).as_slice())
    );
}

fn webpki_spki(cert: &rustls::pki_types::CertificateDer<'_>) -> Vec<u8> {
    let parsed = rustls::server::ParsedCertificate::try_from(cert).unwrap();
    parsed.subject_public_key_info().to_vec()
}
