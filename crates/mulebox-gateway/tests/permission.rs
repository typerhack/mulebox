//! What the node's dashboard asks for a dev machine's question (`permission.rs`, M36.5): one
//! permission for the device of one fingerprint, with the owner's code, and the news of what was
//! changed from away.

mod common;

use common::serve::{World, call, rpc_line};
use common::{T0, TempStore, app_code, device_key, pair, protected, wrong_code};
use mulebox_gateway::audit::{self, Record};
use mulebox_gateway::devices::{self, Devices};
use mulebox_gateway::store::Store;
use mulebox_gateway::{Now, permission, remote_page, request};
use serde_json::{Value, json};

fn fingerprint(store: &Store, name: &str) -> String {
    let table: Devices = store.read_json(devices::FILE).unwrap().unwrap();
    table.live(name).unwrap().fingerprint.clone()
}

fn ask(store: &Store, body: &Value, now: Now) -> Value {
    request::answer(store, &body.to_string(), now, &protected())
}

fn news(store: &Store, now: Now) -> Value {
    ask(store, &json!({"command": "news"}), now)
}

/// Two paired dev machines, both with example-app; the first one's key.
fn two(t: &TempStore) -> (Store, String) {
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 600);
    pair(&store, "bob-desktop", &device_key(), T0 - 300);
    let key = fingerprint(&store, "alice-laptop");
    (store, key)
}

#[test]
fn one_permission_is_given_with_a_code_to_that_device_alone() {
    let t = TempStore::new();
    let (store, key) = two(&t);
    let mut body = json!({"command": "allow", "by": "the dashboard", "fingerprint": key,
                          "kind": "compose", "project": "example-app"});
    assert_eq!(ask(&store, &body, T0)["error"], "remote.code_needed");
    body["code"] = json!(wrong_code(&store, T0));
    assert_eq!(ask(&store, &body, T0)["error"], "remote.code_wrong");
    body["code"] = json!(app_code(&store, T0));
    assert_eq!(ask(&store, &body, T0)["changed"], true);
    let said = news(&store, T0);
    assert_eq!(said["devices"][0]["compose"], json!(["example-app"]));
    assert_eq!(said["devices"][1]["compose"], json!([]), "not the other's");

    // One that holds already uses no code up; the same code still serves nothing twice.
    assert_eq!(ask(&store, &body, T0)["changed"], false);
    body["project"] = json!("shop");
    assert_eq!(
        ask(&store, &body, T0)["error"],
        "remote.project_not_allowed"
    );
    body["kind"] = json!("project");
    assert_eq!(ask(&store, &body, T0)["error"], "remote.code_wrong", "used");
    body["code"] = json!(app_code(&store, T0 + 60));
    assert_eq!(ask(&store, &body, T0 + 60)["changed"], true);
    assert_eq!(
        news(&store, T0)["devices"][0]["projects"],
        json!(["example-app", "shop"])
    );
    for (field, odd, code) in [
        ("fingerprint", "sha256:00", "remote.not_paired"),
        ("kind", "steer", "remote.request_invalid"),
    ] {
        let mut bad = body.clone();
        bad[field] = json!(odd);
        assert_eq!(ask(&store, &bad, T0)["error"], code, "{field}");
    }
}

#[test]
fn taking_back_asks_no_code_and_a_project_takes_its_compose_with_it() {
    let t = TempStore::new();
    let (store, key) = two(&t);
    let code = app_code(&store, T0);
    let give = json!({"command": "allow", "fingerprint": key, "kind": "compose",
                      "project": "example-app", "code": code});
    assert_eq!(ask(&store, &give, T0)["ok"], true);
    let mut take = json!({"command": "take", "fingerprint": key, "kind": "project",
                          "project": "example-app"});
    assert_eq!(ask(&store, &take, T0)["changed"], true);
    let mine = &news(&store, T0)["devices"][0];
    assert_eq!(
        (&mine["projects"], &mine["compose"]),
        (&json!([]), &json!([]))
    );
    take["kind"] = json!("compose");
    assert_eq!(ask(&store, &take, T0)["changed"], false);
}

#[test]
fn the_news_is_what_was_changed_from_away_and_each_lock_out() {
    let t = TempStore::new();
    let (store, key) = two(&t);
    let before = ask(&store, &json!({"command": "away_status"}), T0);
    assert_eq!(
        before["features"],
        json!(mulebox_gateway::remote_page::FEATURES)
    );
    mulebox_gateway::away::on(&store, Some(86_400), "test", T0 - 200).unwrap();
    let table: Devices = store.read_json(devices::FILE).unwrap().unwrap();
    let device = table.live("alice-laptop").unwrap();
    let send = |body: Value, now: Now| {
        let change = remote_page::screen(&body).unwrap();
        remote_page::change(&store, device, &change, now, &protected())
    };
    let on = json!({"change": "compose_on", "project": "example-app",
                    "code": app_code(&store, T0)});
    assert!(send(on, T0).unwrap());
    let off_code = app_code(&store, T0 + 60);
    send(
        json!({"change": "revoke", "device": "bob-desktop", "code": off_code}),
        T0 + 60,
    )
    .unwrap();
    let wrong = wrong_code(&store, T0 + 90);
    for _ in 0..5 {
        send(
            json!({"change": "project_add", "project": "shop", "code": wrong}),
            T0 + 90,
        )
        .unwrap_err();
    }
    let said = news(&store, T0 + 100);
    let what: Vec<_> = (said["news"].as_array().unwrap().iter())
        .map(|n| {
            (
                n["what"].as_str().unwrap(),
                n["device"].as_str().unwrap(),
                n["by"].as_str().unwrap(),
            )
        })
        .collect();
    assert_eq!(
        what,
        [
            ("locked", "alice-laptop", "alice-laptop from away"),
            ("revoked", "bob-desktop", "alice-laptop from away"),
            ("compose", "alice-laptop", "alice-laptop from away"),
        ]
    );
    assert_eq!(said["news"][2]["project"], "example-app");
    assert_eq!(said["news"][2]["fingerprint"], key);
    assert_eq!(
        said["devices"].as_array().unwrap().len(),
        1,
        "the revoked one is out"
    );
    let after = ask(&store, &json!({"command": "away_status"}), T0);
    assert!(after["audit_mark"].as_u64() > before["audit_mark"].as_u64());
    assert_eq!(after["audit_mark"], said["mark"]);
    // A revoke at home is no news, and old changes are none either.
    ask(
        &store,
        &json!({"command": "revoke", "name": "alice-laptop"}),
        T0 + 100,
    );
    assert_eq!(news(&store, T0 + 100)["news"].as_array().unwrap().len(), 3);
    assert_eq!(news(&store, T0 + 15 * 86_400)["news"], json!([]), "14 days");
}

#[test]
fn many_lock_outs_never_push_out_a_permission_that_holds() {
    let t = TempStore::new();
    let (store, key) = two(&t);
    let table: Devices = store.read_json(devices::FILE).unwrap().unwrap();
    let device = table.live("alice-laptop").unwrap();
    mulebox_gateway::away::on(&store, Some(86_400), "test", T0 - 200).unwrap();
    let on =
        json!({"change": "compose_on", "project": "example-app", "code": app_code(&store, T0)});
    let on = remote_page::screen(&on).unwrap();
    assert!(remote_page::change(&store, device, &on, T0, &protected()).unwrap());
    let write = |event: &str, name: &str, by: &str, at: Now| {
        let mut record = Record::new(at, event);
        (record.device, record.by) = (Some(name), Some(by));
        audit::write(&store, &record).unwrap();
    };
    for n in 0..60 {
        write(
            "locked_out",
            "bob-desktop",
            "bob-desktop from away",
            T0 + 1 + n,
        );
    }
    for n in 0..60 {
        write(
            "revoked",
            &format!("old-{n}"),
            "bob-desktop from away",
            T0 + 100 + n,
        );
    }
    let said = news(&store, T0 + 200);
    let rows = said["news"].as_array().unwrap();
    let count = |what: &str| rows.iter().filter(|r| r["what"] == what).count();
    assert_eq!(
        (count("compose"), count("locked")),
        (1, 0),
        "50 of the others, newest first"
    );
    assert_eq!(count("revoked"), permission::MOST);
    let given = rows.last().unwrap();
    assert_eq!(
        (&given["fingerprint"], &given["project"]),
        (&json!(key), &json!("example-app"))
    );

    // With fewer of the others, the lock-outs of one machine are its newest alone.
    let fresh = TempStore::new();
    let (store, _) = two(&fresh);
    for n in 0..60 {
        let mut record = Record::new(T0 + n, "locked_out");
        (record.device, record.by) = (Some("bob-desktop"), Some("bob-desktop from away"));
        audit::write(&store, &record).unwrap();
    }
    let said = news(&store, T0 + 100);
    assert_eq!(said["news"].as_array().unwrap().len(), 1);
    assert_eq!(said["news"][0]["at"], T0 + 59);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_question_to_the_owner_is_passed_on_but_never_its_answer() {
    let world = World::start("asks", true).await;
    let mut session = world.session().await;
    let line = |action: &str| rpc_line("permission", &json!({"action": action, "ask": "ask-1"}));
    let (out, exit) = call(&mut session, "rpc", &[], &line("wait")).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let echoed: Value = serde_json::from_slice(&out).unwrap();
    assert_eq!(
        echoed["header"]["features"],
        json!(mulebox_gateway::remote_page::FEATURES)
    );
    for action in ["allow", "seen", ""] {
        let (_, exit) = call(&mut session, "rpc", &[], &line(action)).await;
        assert_eq!(exit.error.as_deref(), Some("remote.not_allowed"));
    }
    assert_eq!(world.seen.lock().unwrap().headers.len(), 1);
}
