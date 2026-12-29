//! Always connected, and remote access turned on from the dashboard (M36.2): one lock with two files,
//! and what an older gateway makes of it. trial.rs has the probe and a turning-on that fails.

mod common;

use common::{
    HOME_TOKEN, T0, TempStore, app_code, device_key, pair, protected, status, wrong_code,
};
use mulebox_gateway::relays::FIRST;
use mulebox_gateway::store::Store;
use mulebox_gateway::{DAY, Now, always, away, lock, relay_link, request};
use serde_json::{Value, json};

fn ask(store: &Store, line: &Value, now: Now) -> Value {
    request::answer(store, &line.to_string(), now, &protected())
}

/// A store with 2FA set up, by the app's codes of `at`.
fn paired(at: Now) -> TempStore {
    let t = TempStore::new();
    pair(&t.open(), "alice-laptop", &device_key(), at - 90);
    t
}

#[test]
fn a_wrong_or_used_code_opens_nothing() {
    let t = paired(T0);
    let store = t.open();
    let on = |code: &str| json!({"command": "always_on", "by": "home", "code": code});
    for (line, error) in [
        (json!({"command": "always_on"}), "remote.code_needed"),
        (on(&wrong_code(&store, T0)), "remote.code_wrong"),
    ] {
        assert_eq!(ask(&store, &line, T0)["error"], error);
        assert_eq!(status(&store, T0)["away"], false);
    }
    let code = app_code(&store, T0);
    let said = ask(&store, &on(&code), T0);
    assert_eq!(
        (
            &said["away"],
            &said["always"],
            &said["until"],
            &said["since"]
        ),
        (&json!(true), &json!(true), &Value::Null, &json!(T0))
    );
    assert_eq!(status(&store, T0 + 400 * DAY)["away"], true);
    assert_eq!(
        ask(&store, &json!({"command": "away_off"}), T0)["away"],
        false
    );
    assert_eq!(ask(&store, &on(&code), T0)["error"], "remote.code_wrong");
    assert_eq!(status(&store, T0)["away"], false);
}

#[test]
fn the_last_word_wins_and_an_older_gateway_finds_the_lock_shut() {
    let t = TempStore::new();
    let store = t.open();
    away::on(&store, FIRST, Some(3600), "test", T0).unwrap();
    always::on(&store, FIRST, "test", T0).unwrap();
    // An older gateway reads this file alone: no time, so shut.
    assert!(store.read(away::FILE).unwrap().is_none());
    let said = away::on(&store, FIRST, Some(3600), "test", T0).unwrap();
    assert!(said, "it was always connected");
    assert!(store.read(always::FILE).unwrap().is_none());
    assert_eq!(status(&store, T0 + 3600)["away"], false);
}

#[test]
fn always_stays_over_a_restart_unless_an_older_gateway_said_otherwise() {
    let t = TempStore::new();
    let store = t.open();
    assert!(!always::settle(&store, FIRST).unwrap());
    always::on(&store, FIRST, "test", T0).unwrap();
    assert!(!always::settle(&store, FIRST).unwrap());
    assert_eq!(status(&store, T0 + DAY)["always"], true);
    // The older one shuts what it knows and writes its line; the file of always it never saw.
    store
        .append_line("audit.jsonl", r#"{"at":1,"event":"away_off","by":"home"}"#)
        .unwrap();
    assert!(always::settle(&store, FIRST).unwrap());
    assert_eq!(status(&store, T0)["away"], false);
}

#[test]
fn a_first_relay_is_always_connected_and_a_later_one_leaves_the_lock() {
    let set = |store: &Store, for_a_time: bool| {
        let url = "wss://m.example.com";
        relay_link::set_up(store, url, HOME_TOKEN, for_a_time, "test", T0).unwrap()
    };
    let t = TempStore::new();
    let store = t.open();
    assert_eq!(set(&store, false)["always"], true);
    lock::shut(&store, None, "test", T0).unwrap();
    assert_eq!(
        set(&store, false)["always"],
        false,
        "it had one: kept as it was"
    );
    always::on(&store, FIRST, "test", T0).unwrap();
    assert_eq!(
        ask(&store, &json!({"command": "relay_forget"}), T0)["ok"],
        true
    );
    assert_eq!(status(&store, T0)["away"], false);
    assert_eq!(set(&store, true)["always"], false);
}

#[test]
fn the_home_token_is_in_no_answer_and_no_log() {
    let t = paired(T0);
    let store = t.open();
    let ask_with = |fields: Value| {
        let mut line = json!({"command": "relay_set", "by": "dashboard", "token": HOME_TOKEN,
                              "url": "wss://m.example.com", "always": true});
        for (key, value) in fields.as_object().unwrap() {
            line[key] = value.clone();
        }
        ask(&store, &line, T0)
    };
    let mut said = vec![
        ask_with(json!({"code": wrong_code(&store, T0)})),
        ask_with(json!({"url": {"a": 1}})),
        ask_with(json!({"url": "http://m.example.com"})),
        ask_with(json!({"seconds": 600})),
        ask_with(json!({"token": format!("{HOME_TOKEN}0")})),
    ];
    assert!(said.iter().all(|s| s["ok"] == false), "{said:?}");
    assert!(store.read(relay_link::FILE).unwrap().is_none());
    // None of the refused shapes used the code up.
    let done = ask_with(json!({"code": app_code(&store, T0)}));
    assert_eq!((&done["ok"], &done["always"]), (&json!(true), &json!(true)));
    said.push(done);
    said.push(ask(&store, &json!({"command": "audit"}), T0));
    let log = store.read("audit.jsonl").unwrap().unwrap();
    for text in said.iter().map(Value::to_string).chain([log]) {
        assert!(!text.contains("0123456789abcdef0123456789abcdef"), "{text}");
    }
}

#[test]
fn trust_is_said_two_weeks_before_it_ends() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0);
    let soon = |at| status(&store, at)["trust_ends_soon"].clone();
    assert_eq!(soon(T0 + 15 * DAY), json!([]));
    let said = soon(T0 + 17 * DAY);
    assert_eq!(
        (&said[0]["name"], &said[0]["unused"]),
        (&json!("alice-laptop"), &json!(true))
    );
    assert_eq!(soon(T0 + 31 * DAY), json!([]), "over: the list says so");
}

#[test]
fn a_relay_an_older_gateway_forgot_takes_the_lock_with_it() {
    let t = TempStore::new();
    let store = t.open();
    common::open_for(&store, 3600, T0);
    always::on(&store, FIRST, "test", T0).unwrap();
    // That gateway removed what it knew of, `relay.json`, and wrote its line.
    store.remove(relay_link::FILE).unwrap();
    let line = r#"{"at":1,"event":"relay_forgotten","by":"home"}"#;
    store.append_line("audit.jsonl", line).unwrap();
    assert!(always::settle(&store, FIRST).unwrap());
    // And one set for a time is shut, whatever was left in its place.
    always::on(&store, FIRST, "test", T0).unwrap();
    away::on(&store, FIRST, Some(3600), "test", T0).unwrap();
    let left = always::Always {
        since: T0,
        by: "x".into(),
    };
    store.write_json(always::FILE, &left).unwrap();
    let url = "wss://m.example.com";
    let kept = relay_link::set_up(&store, url, HOME_TOKEN, true, "test", T0).unwrap();
    assert_eq!(kept["always"], false);
    assert_eq!(status(&store, T0)["away"], false);
}

#[test]
fn a_disk_with_no_room_for_the_log_still_shuts_the_lock_and_says_so() {
    for command in ["away_off", "relay_forget"] {
        let t = TempStore::new();
        let store = t.open();
        common::open_for(&store, 3600, T0);
        always::on(&store, FIRST, "test", T0).unwrap();
        // Nothing can be written to the log any more.
        std::fs::remove_file(t.dir.join("audit.jsonl")).unwrap();
        std::fs::create_dir(t.dir.join("audit.jsonl")).unwrap();
        let said = ask(&store, &json!({"command": command}), T0);
        assert_eq!(
            (&said["ok"], &said["shut"]),
            (&json!(false), &json!(true)),
            "{command}: {said}"
        );
        assert!(
            !lock::Lock::peek(&t.dir, FIRST).unwrap().on(T0),
            "{command}"
        );
    }
}

#[test]
fn a_lock_open_again_after_an_older_gateway_ran_is_said() {
    let t = TempStore::new();
    let store = t.open();
    common::open_for(&store, 3600, T0);
    always::on(&store, FIRST, "test", T0).unwrap();
    let ran = |status: Value| store.write_json(away::STATUS, &status).unwrap();
    ran(json!({"always": true, "relays": [{"id": FIRST}]}));
    assert_eq!(
        always::open_again(&t.dir, T0).unwrap(),
        Vec::<String>::new()
    );
    ran(json!({"always": true}));
    assert!(
        always::open_again(&t.dir, T0).unwrap().is_empty(),
        "M36.2's"
    );
    ran(json!({"away": false}));
    let said = always::open_again(&t.dir, T0).unwrap();
    assert_eq!(said.len(), 1);
    assert!(said[0].contains("2026-12-06 12:00 UTC"), "{said:?}");
}
