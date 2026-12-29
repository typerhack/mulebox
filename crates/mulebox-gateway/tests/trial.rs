//! Remote access turned on from the dashboard (M36.2): the probe that spends no code, and a turning-on that is
//! tried first and put back when the relay is not reached, only ever towards shut.

mod common;

use std::sync::atomic::Ordering;
use std::time::Duration;

use common::fake::{fake, nobody, said, service};
use common::{HOME_TOKEN, TempStore, app_code, audit_events, device_key, pair, status};
use mulebox_gateway::relays::FIRST;
use mulebox_gateway::{DAY, always, away, lock, now, relay_link, relay_uses, trial};
use serde_json::{Value, json};

/// A store with 2FA set up, by a code from before the ones the tests use.
fn paired() -> TempStore {
    let t = TempStore::new();
    pair(&t.open(), "alice-laptop", &device_key(), now() - 90);
    t
}

#[tokio::test(flavor = "multi_thread")]
async fn a_probe_that_fails_spends_no_code_and_opens_nothing() {
    let t = paired();
    let probe = json!({"command": "relay_probe"});
    assert_eq!(
        said(&t.dir, probe.clone()).await["error"],
        "remote.relay_unset"
    );
    let code = app_code(&t.open(), now());
    relay_link::set(&t.open(), &nobody().await, HOME_TOKEN, "test", now()).unwrap();
    let off = said(&t.dir, probe.clone()).await;
    assert_eq!(
        (&off["ok"], &off["error"]),
        (&json!(false), &json!("remote.relay_unreachable"))
    );
    assert_eq!(status(&t.open(), now())["away"], false);
    let on = json!({"command": "always_on", "code": code});
    assert_eq!(
        said(&t.dir, on).await["always"],
        true,
        "the code still works"
    );
    lock::shut(&t.open(), None, "test", now()).unwrap();

    for (proto, says) in [(1, false), (2, true)] {
        let relay = fake(proto, Some(4_000_000_000), false).await;
        relay_link::set(&t.open(), &relay.url, HOME_TOKEN, "test", now()).unwrap();
        let up = said(&t.dir, probe.clone()).await;
        assert_eq!(
            (&up["answers"], &up["relay_says"]),
            (&json!(true), &json!(says))
        );
        assert_eq!(up["relay_until"].is_i64(), says, "{up}");
        assert_eq!(relay.lines.load(Ordering::SeqCst), 1);
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn a_turning_on_that_reaches_no_relay_is_put_back_as_it_was() {
    let t = paired();
    relay_link::set(&t.open(), &nobody().await, HOME_TOKEN, "test", now()).unwrap();
    away::on(&t.open(), FIRST, Some(3600), "before", now()).unwrap();
    let before = t.open().read(away::FILE).unwrap();
    service(&t);
    let code = app_code(&t.open(), now());
    let on = json!({"command": "always_on", "code": code, "wait_s": 2});
    let failed = said(&t.dir, on.clone()).await;
    assert_eq!(
        (&failed["ok"], &failed["put_back"]),
        (&json!(false), &json!(true))
    );
    assert_eq!(t.open().read(away::FILE).unwrap(), before);
    assert!(t.open().read(always::FILE).unwrap().is_none());
    assert!(!always::settle(&t.open(), FIRST).unwrap());
    assert_eq!(said(&t.dir, on).await["error"], "remote.code_wrong", "used");
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_set_and_turned_on_in_one_go_says_when_the_relay_stops() {
    let t = paired();
    service(&t);
    let relay = fake(2, Some(4_000_000_000), false).await;
    let line = json!({"command": "relay_set", "url": relay.url, "token": HOME_TOKEN,
                      "seconds": 600, "code": app_code(&t.open(), now()), "wait_s": 10});
    let done = said(&t.dir, line).await;
    assert_eq!(
        (&done["ok"], &done["always"]),
        (&json!(true), &json!(false)),
        "{done}"
    );
    let service = &done["service"];
    assert_eq!(
        (&service["connected"], &service["relay_until"]),
        (&json!(true), &json!(4_000_000_000_i64))
    );
    // Asked while the line stands, the service answers: no second line takes its place.
    assert_eq!(
        said(&t.dir, json!({"command": "relay_probe"})).await["answers"],
        true
    );
    assert_eq!(relay.lines.load(Ordering::SeqCst), 1);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_gateway_whose_place_was_taken_waits_a_minute() {
    let t = paired();
    let relay = fake(2, None, true).await;
    relay_link::set(&t.open(), &relay.url, HOME_TOKEN, "test", now()).unwrap();
    always::on(&t.open(), FIRST, "test", now()).unwrap();
    service(&t);
    for _ in 0..100 {
        if relay.lines.load(Ordering::SeqCst) > 0 {
            break;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    // A device marked used changes the store, and is no reason to try again.
    pair(&t.open(), "bob-desktop", &device_key(), now());
    tokio::time::sleep(Duration::from_millis(3500)).await;
    assert_eq!(relay.lines.load(Ordering::SeqCst), 1);
    let status = status(&t.open(), now());
    assert_eq!(status["service"]["last_error_kind"], "replaced");
}

#[tokio::test(flavor = "multi_thread")]
async fn a_failed_turning_on_never_opens_the_lock_wider_than_was_asked() {
    // Always connected before, 5 minutes asked: putting back would give more than the code was for.
    let t = paired();
    let store = t.open();
    relay_link::set(&store, &nobody().await, HOME_TOKEN, "test", now()).unwrap();
    always::on(&store, FIRST, "test", now()).unwrap();
    let code = app_code(&store, now());
    drop(store);
    service(&t);
    let on = json!({"command": "away_on", "seconds": 300, "code": code, "wait_s": 2});
    let failed = said(&t.dir, on).await;
    assert_eq!(
        (&failed["put_back"], &failed["always"], &failed["away"]),
        (&json!(false), &json!(false), &json!(true)),
        "{failed}"
    );
    assert!(failed["until"].is_i64());
    assert!(t.open().read(always::FILE).unwrap().is_none());

    // A state another request left meanwhile stands too.
    let t = paired();
    relay_link::set(&t.open(), &nobody().await, HOME_TOKEN, "test", now()).unwrap();
    service(&t);
    let on = json!({"command": "always_on", "code": app_code(&t.open(), now()), "wait_s": 3});
    let dir = t.dir.clone();
    let trying = tokio::spawn(async move { said(&dir, on).await });
    tokio::time::sleep(Duration::from_millis(1200)).await;
    away::on(&t.open(), FIRST, Some(600), "another", now()).unwrap();
    let failed = trying.await.unwrap();
    assert_eq!(failed["put_back"], false, "{failed}");
    assert_eq!(status(&t.open(), now())["set_by"], "another");
}

#[tokio::test(flavor = "multi_thread")]
async fn a_word_the_service_said_before_the_request_is_no_success() {
    let t = paired();
    let store = t.open();
    relay_link::set(&store, &nobody().await, HOME_TOKEN, "test", now()).unwrap();
    let kept: Value = store.read_json(relay_link::FILE).unwrap().unwrap();
    // A service that was killed left this behind, and none runs.
    let line = json!({"id": FIRST, "connected": true, "relay_set_at": kept["set_at"]});
    let old = json!({"running": true, "at": now() - 30, "relays": [line]});
    store.write_json(away::STATUS, &old).unwrap();
    let on = json!({"command": "always_on", "code": app_code(&store, now()), "wait_s": 1});
    drop(store);
    let failed = said(&t.dir, on).await;
    assert_eq!(
        (&failed["error"], &failed["put_back"]),
        (&json!("remote.relay_unreachable"), &json!(true)),
        "{failed}"
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn a_success_still_says_that_it_was_always_connected() {
    let t = paired();
    let relay = fake(2, None, false).await;
    relay_link::set(&t.open(), &relay.url, HOME_TOKEN, "test", now()).unwrap();
    always::on(&t.open(), FIRST, "test", now()).unwrap();
    service(&t);
    let on = json!({"command": "away_on", "seconds": 600, "wait_s": 10,
                    "code": app_code(&t.open(), now())});
    let done = said(&t.dir, on).await;
    assert_eq!(
        (&done["ok"], &done["was_always"], &done["always"]),
        (&json!(true), &json!(true), &json!(false)),
        "{done}"
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_is_dialled_for_a_probe_once_in_ten_seconds() {
    let t = paired();
    let relay = fake(2, None, false).await;
    relay_link::set(&t.open(), &relay.url, HOME_TOKEN, "test", now()).unwrap();
    let probe = json!({"command": "relay_probe"});
    for _ in 0..5 {
        let up = said(&t.dir, probe.clone()).await;
        assert_ne!(up["error"], "remote.internal", "{up}");
    }
    assert_eq!(relay.lines.load(Ordering::SeqCst), 1);
    let probed = |events: Vec<String>| events.iter().filter(|e| *e == "relay_probed").count();
    assert_eq!(
        probed(audit_events(&t.open())),
        1,
        "one line for the one that dialled"
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_put_back_has_its_devices_tokens_again() {
    let t = TempStore::new();
    let relay = fake(2, None, false).await;
    relay_link::set(&t.open(), &relay.url, HOME_TOKEN, "test", now()).unwrap();
    pair(&t.open(), "alice-laptop", &device_key(), now() - 90);
    let tokens = || {
        let table = mulebox_gateway::table::read(&t.open()).unwrap();
        table.devices[0].relay_hash.clone()
    };
    let before = tokens();
    assert!(before.is_some());
    let line = json!({"command": "relay_set", "url": nobody().await, "seconds": 600, "wait_s": 1,
                      "token": HOME_TOKEN, "code": app_code(&t.open(), now())});
    let failed = said(&t.dir, line).await;
    assert_eq!(failed["put_back"], true, "{failed}");
    assert_eq!(tokens(), before);
    // Another relay that is kept never hears of the tokens the one before was shown.
    let url = nobody().await;
    relay_link::set(&t.open(), &url, HOME_TOKEN, "test", now()).unwrap();
    assert_eq!(tokens(), None);
}

/// Until the request in `dir` has opened the first relay's lock, and waits for the line.
async fn opened(t: &TempStore) {
    for _ in 0..100 {
        if lock::Lock::peek(&t.dir, FIRST).unwrap().on(now()) {
            return;
        }
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    panic!("the lock was not opened");
}

#[tokio::test(flavor = "multi_thread")]
async fn a_token_given_for_a_relay_that_is_not_kept_goes_with_it() {
    let t = TempStore::new();
    relay_link::set(&t.open(), "ws://127.0.0.1:9", HOME_TOKEN, "test", now()).unwrap();
    for (name, ago) in [("alice-laptop", 180), ("bob-desktop", 90)] {
        pair(&t.open(), name, &device_key(), now() - ago);
    }
    let read = || mulebox_gateway::table::read(&t.open()).unwrap().devices;
    let before = read();
    let line = json!({"command": "relay_set", "url": nobody().await, "seconds": 600, "wait_s": 2,
                      "token": HOME_TOKEN, "code": app_code(&t.open(), now())});
    let dir = t.dir.clone();
    let trying = tokio::spawn(async move { said(&dir, line).await });
    opened(&t).await;
    // Through her backup, alice's laptop asks for what it lacks; bob's machine is revoked.
    let told = relay_uses::tell(&t.open(), &before[0].fingerprint, &[], now()).unwrap();
    assert!(told["relays"][0]["token"].is_string());
    mulebox_gateway::admin::revoke(&t.open(), "bob-desktop", "test", now()).unwrap();
    let failed = trying.await.unwrap();
    assert_eq!(failed["put_back"], true, "{failed}");
    let after = read();
    assert_eq!(after[0].relay_hash, before[0].relay_hash);
    assert_eq!(after[1].relay_hash, None, "nothing comes back to it");
}

#[tokio::test(flavor = "multi_thread")]
async fn a_putting_back_that_fails_never_leaves_the_old_address_with_a_token_of_the_new_one() {
    // The devices' table cannot be written any more, or the log, which comes after it and before the address.
    for (blocks, tokens_gone) in [(".devices.json.new", false), ("audit.jsonl", true)] {
        let t = TempStore::new();
        relay_link::set(&t.open(), "ws://127.0.0.1:9", HOME_TOKEN, "test", now()).unwrap();
        let key = device_key();
        pair(&t.open(), "alice-laptop", &key, now() - 90);
        let url = nobody().await;
        let line = json!({"command": "relay_set", "url": url, "seconds": 600, "wait_s": 2,
                          "token": HOME_TOKEN, "code": app_code(&t.open(), now())});
        let dir = t.dir.clone();
        let trying = tokio::task::spawn_blocking(move || {
            trial::answer(&dir, &line.to_string(), now, &common::protected())
        });
        opened(&t).await;
        // Read without the store's lock: a second one in this thread would wait for the first for ever.
        let hers = || mulebox_gateway::table::peek(&t.dir).unwrap().devices[0].clone();
        let fingerprint = hers().fingerprint;
        relay_uses::tell(&t.open(), &fingerprint, &[], now()).unwrap();
        let given = hers().relay_hash;
        assert!(given.is_some());
        let _ = std::fs::remove_file(t.dir.join(blocks));
        std::fs::create_dir_all(t.dir.join(blocks).join("full")).unwrap();
        let ended = tokio::time::timeout(Duration::from_secs(20), trying).await;
        assert!(ended.unwrap().unwrap().is_err(), "{blocks}");
        let kept: Value = t.open().read_json(relay_link::FILE).unwrap().unwrap();
        assert!(
            kept["url"].as_str().unwrap().starts_with(&url),
            "{blocks}: {kept}"
        );
        assert_eq!(
            hers().relay_hash,
            given.filter(|_| !tokens_gone),
            "{blocks}"
        );
        assert!(!lock::Lock::peek(&t.dir, FIRST).unwrap().on(now()));
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn a_line_that_came_is_no_success_once_the_lock_was_shut() {
    for shut in [true, false] {
        let t = paired();
        relay_link::set(&t.open(), "ws://127.0.0.1:9", HOME_TOKEN, "test", now()).unwrap();
        let on = json!({"command": "always_on", "code": app_code(&t.open(), now()), "wait_s": 10});
        let dir = t.dir.clone();
        let trying = tokio::spawn(async move { said(&dir, on).await });
        opened(&t).await;
        let store = t.open();
        if shut {
            lock::shut(&store, None, "another", now()).unwrap();
        } else {
            away::on(&store, FIRST, Some(600), "another", now()).unwrap();
        }
        // The line stands all the same, as for nodes in other places.
        let kept: Value = store.read_json(relay_link::FILE).unwrap().unwrap();
        let line = json!({"id": FIRST, "connected": true, "relay_set_at": kept["set_at"]});
        let says = json!({"running": true, "at": now() + 1, "relays": [line]});
        store.write_json(away::STATUS, &says).unwrap();
        drop(store);
        let done = trying.await.unwrap();
        assert_eq!(
            (&done["ok"], &done["away"], &done["always"]),
            (&json!(!shut), &json!(!shut), &json!(false)),
            "{done}"
        );
        assert_eq!(done["until"].is_i64(), !shut);
        if shut {
            assert_eq!(
                (&done["error"], &done["put_back"]),
                (&json!("remote.away_off"), &json!(false))
            );
        }
    }
}

#[test]
fn whose_trust_ends_soon_follows_the_settings_the_gateway_has() {
    let t = TempStore::new();
    let store = t.open();
    let at = common::T0;
    pair(&store, "alice-laptop", &device_key(), at);
    let mut short = common::protected();
    short.unused_days = 5;
    let said = away::status(&store, at + DAY, &short).unwrap();
    assert_eq!(said["trust_ends_soon"][0]["name"], "alice-laptop");
    assert_eq!(status(&store, at + DAY)["trust_ends_soon"], json!([]));
}
