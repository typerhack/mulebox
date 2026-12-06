//! Pairing from start to end on a store in a temporary folder, with the clock moved by hand.

use mulebox_gateway::Error;
use mulebox_gateway::admin;
use mulebox_gateway::pairing::{self, Finish};
use mulebox_gateway::store::Store;
use mulebox_tls::{Algorithm, Key, client_config, server_config};
use serde_json::Value;

mod common;
use common::tls::{cert, handshake, now};
use common::{
    T0, TempStore, app_code, audit_events, begin_ask, device_key, pair, settings, wrong_code,
};

fn code_of<T>(result: Result<T, Error>) -> &'static str {
    match result {
        Ok(_) => "ok",
        Err(e) => e.code(),
    }
}

fn finish(store: &Store, begun: &Value, code: String, now: i64) -> Result<Value, Error> {
    let ask = Finish {
        pairing: begun["pairing"].as_str().unwrap().into(),
        code,
    };
    pairing::finish(store, &ask, "test", now, &settings())
}

#[test]
fn the_first_pairing_makes_the_root_and_sets_up_2fa() {
    let temp = TempStore::new();
    let store = temp.open();
    let key = device_key();
    let begun = pairing::begin(
        &store,
        begin_ask("alice-laptop", &key, true),
        "test",
        T0,
        &settings(),
    )
    .unwrap();
    assert_eq!(begun["needs"], "setup");
    assert!(
        begun["otpauth"]
            .as_str()
            .unwrap()
            .starts_with("otpauth://totp/mulebox:build-1?")
    );
    assert_eq!(begun["fingerprint"], key.fingerprint().text());
    assert_eq!(begun["short"], key.fingerprint().short());
    let done = finish(&store, &begun, app_code(&store, T0), T0).unwrap();
    assert_eq!(done["gateway_pin"], begun["gateway_pin"]);
    assert_eq!(done["projects"][0], "example-app");
    assert_eq!(done["trust_ends"], T0 + 30 * 86_400);
    assert_eq!(
        audit_events(&store),
        ["root_made", "pairing_begun", "paired"]
    );
    let listed = admin::list(&store, T0, &settings()).unwrap();
    assert_eq!(listed["two_factor"], "set");
    assert_eq!(listed["devices"][0]["state"], "trusted");
}

#[test]
fn the_certificate_logs_in_to_the_gateway_with_the_pinned_key() {
    let temp = TempStore::new();
    let store = temp.open();
    let key = device_key();
    let done = pair(&store, "alice-laptop", &key, now());
    let root = cert(done["root_certificate"].as_str().unwrap());
    let device_cert = cert(done["certificate"].as_str().unwrap());
    let gateway_key = Key::from_pem(
        &store.read("gateway.key").unwrap().unwrap(),
        Algorithm::Ed25519,
    )
    .unwrap();
    let gateway_cert = cert(&store.read("gateway.crt").unwrap().unwrap());
    assert_eq!(gateway_key.fingerprint().text(), done["gateway_pin"]);
    let client = client_config(&root, gateway_key.fingerprint(), device_cert, key.der()).unwrap();
    let server = server_config(&root, gateway_cert, gateway_key.der()).unwrap();
    let (_, s) = handshake(client, server);
    let seen = mulebox_tls::peer_fingerprint(&s).unwrap();
    assert_eq!(seen, key.fingerprint());
    let mut table = store
        .read_json::<mulebox_gateway::devices::Devices>("devices.json")
        .unwrap()
        .unwrap();
    assert!(table.admit(&seen.text(), now(), &settings()).is_ok());
}

#[test]
fn with_no_person_at_a_screen_no_secret_is_made() {
    let temp = TempStore::new();
    let store = temp.open();
    let ask = begin_ask("alice-laptop", &device_key(), false);
    assert_eq!(
        code_of(pairing::begin(&store, ask, "test", T0, &settings())),
        "remote.code_needed"
    );
    assert!(store.read("two_factor.json").unwrap().is_none());
}

#[test]
fn another_device_needs_a_code_from_the_same_app() {
    let temp = TempStore::new();
    let store = temp.open();
    pair(&store, "alice-laptop", &device_key(), T0);
    let later = T0 + 120;
    let begun = pairing::begin(
        &store,
        begin_ask("alice-desktop", &device_key(), false),
        "test",
        later,
        &settings(),
    )
    .unwrap();
    assert_eq!(begun["needs"], "code");
    assert!(begun.get("otpauth").is_none() && begun.get("secret").is_none());
    assert_eq!(
        code_of(finish(&store, &begun, wrong_code(&store, later), later)),
        "remote.code_wrong"
    );
    assert!(finish(&store, &begun, app_code(&store, later), later).is_ok());
    assert_eq!(
        admin::list(&store, later, &settings()).unwrap()["devices"]
            .as_array()
            .unwrap()
            .len(),
        2
    );
}

#[test]
fn a_code_used_for_one_pairing_does_not_pair_another() {
    let temp = TempStore::new();
    let store = temp.open();
    pair(&store, "alice-laptop", &device_key(), T0);
    let begun = pairing::begin(
        &store,
        begin_ask("alice-desktop", &device_key(), true),
        "test",
        T0 + 5,
        &settings(),
    )
    .unwrap();
    let used = app_code(&store, T0);
    let refused = finish(&store, &begun, used, T0 + 5).unwrap_err();
    assert_eq!(refused.code(), "remote.code_wrong");
    assert!(refused.to_string().contains("used already"), "{refused}");
}

#[test]
fn five_wrong_codes_lock_pairing_for_fifteen_minutes_and_are_recorded() {
    let temp = TempStore::new();
    let store = temp.open();
    pair(&store, "alice-laptop", &device_key(), T0);
    let mut now = T0 + 60;
    // A new key for every try buys no more tries: the count is home's.
    for _ in 0..4 {
        let begun = pairing::begin(
            &store,
            begin_ask("mallory", &device_key(), false),
            "test",
            now,
            &settings(),
        )
        .unwrap();
        assert_eq!(
            code_of(finish(&store, &begun, wrong_code(&store, now), now)),
            "remote.code_wrong"
        );
    }
    let begun = pairing::begin(
        &store,
        begin_ask("mallory", &device_key(), false),
        "test",
        now,
        &settings(),
    )
    .unwrap();
    assert_eq!(
        code_of(finish(&store, &begun, wrong_code(&store, now), now)),
        "remote.code_locked"
    );
    now += 14 * 60;
    let begun = pairing::begin(
        &store,
        begin_ask("alice-desktop", &device_key(), false),
        "test",
        now,
        &settings(),
    )
    .unwrap();
    assert_eq!(
        code_of(finish(&store, &begun, app_code(&store, now), now)),
        "remote.code_locked"
    );
    let events = audit_events(&store);
    assert_eq!(events.iter().filter(|e| *e == "code_wrong").count(), 4);
    assert!(events.contains(&"locked_out".to_owned()));
    assert!(events.contains(&"code_while_locked".to_owned()));
    now = T0 + 60 + 15 * 60;
    let begun = pairing::begin(
        &store,
        begin_ask("alice-desktop", &device_key(), false),
        "test",
        now,
        &settings(),
    )
    .unwrap();
    assert!(finish(&store, &begun, app_code(&store, now), now).is_ok());
}

#[test]
fn a_pairing_waits_ten_minutes_for_its_code() {
    let temp = TempStore::new();
    let store = temp.open();
    let begun = pairing::begin(
        &store,
        begin_ask("alice-laptop", &device_key(), true),
        "test",
        T0,
        &settings(),
    )
    .unwrap();
    let late = T0 + 10 * 60;
    assert_eq!(
        code_of(finish(&store, &begun, app_code(&store, late), late)),
        "remote.pairing_expired"
    );
    let other = serde_json::json!({"pairing": "0".repeat(32)});
    assert_eq!(
        code_of(finish(&store, &other, app_code(&store, T0), T0)),
        "remote.pairing_expired"
    );
}

#[test]
fn a_key_paired_under_one_name_is_not_paired_under_another() {
    let temp = TempStore::new();
    let store = temp.open();
    let key = device_key();
    pair(&store, "alice-laptop", &key, T0);
    let again = pairing::begin(
        &store,
        begin_ask("someone-else", &key, true),
        "test",
        T0 + 60,
        &settings(),
    );
    assert_eq!(code_of(again), "remote.device_invalid");
}

#[test]
fn a_bad_name_or_key_is_refused() {
    let temp = TempStore::new();
    let store = temp.open();
    let key = device_key();
    let mut ask = begin_ask("a b", &key, true);
    assert_eq!(
        code_of(pairing::begin(&store, ask, "t", T0, &settings())),
        "remote.device_invalid"
    );
    ask = begin_ask("alice-laptop", &key, true);
    ask.public_key = "abcd".into();
    assert_eq!(
        code_of(pairing::begin(&store, ask, "t", T0, &settings())),
        "remote.device_invalid"
    );
    ask = begin_ask("alice-laptop", &key, true);
    ask.algorithm = "rsa".into();
    assert_eq!(
        code_of(pairing::begin(&store, ask, "t", T0, &settings())),
        "remote.device_invalid"
    );
}
