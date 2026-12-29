//! What a device reads and changes of remote access from away (`remote_page.rs`, M36): its own row
//! alone, a code where the note asks one, and lock-outs that never reach home or another device.

mod common;

use common::{
    T0, TempStore, app_code, audit_events, device_key, open_for, pair, protected, status,
    wrong_code,
};
use mulebox_gateway::devices::{self, Device, Devices};
use mulebox_gateway::relays::FIRST;
use mulebox_gateway::remote_page::{self, Live};
use mulebox_gateway::serve::hello::Ends;
use mulebox_gateway::store::Store;
use mulebox_gateway::{Error, Now, admin, audit_read, projects, relay_link, request};
use serde_json::{Value, json};

const DAY: i64 = 86_400;

fn row(store: &Store, name: &str) -> Device {
    let table: Devices = store.read_json(devices::FILE).unwrap().unwrap();
    table.live(name).unwrap().clone()
}

/// Two paired dev machines, away mode on.
fn two(t: &TempStore) -> (Device, Device) {
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 600);
    pair(&store, "bob-desktop", &device_key(), T0 - 300);
    open_for(&store, 7 * DAY, T0 - 200);
    (row(&store, "alice-laptop"), row(&store, "bob-desktop"))
}

fn send(store: &Store, device: &Device, body: &Value, now: Now) -> Result<bool, Error> {
    let change = remote_page::screen(body)?;
    remote_page::change(store, device, FIRST, &change, now, &protected())
}

fn refused(store: &Store, device: &Device, body: &Value, now: Now) -> String {
    send(store, device, body, now)
        .unwrap_err()
        .code()
        .to_owned()
}

fn read(t: &TempStore, device: &Device, now: Now) -> Value {
    remote_page::read(&t.dir, device, &Live::default(), now, &protected()).unwrap()
}

#[test]
fn a_change_names_one_thing_and_never_whose_row() {
    let bad = |body: Value| remote_page::screen(&body).unwrap_err().code().to_owned();
    for body in [
        json!({"change": "compose_on", "project": "example-app", "device": "bob-desktop"}),
        json!({"change": "compose_on", "project": "example-app", "fingerprint": "sha256:00"}),
        json!({"change": "compose_on", "project": ["example-app", "shop"]}),
        json!({"change": "compose_on", "project": "example-app", "lock": true}),
        json!({"change": "compose_on"}),
        json!({"change": "compose_off", "project": "example-app", "code": "123456"}),
        json!({"change": "lock", "code": "123456"}),
        json!({"change": "revoke_self", "device": "bob-desktop"}),
        json!({"change": "revoke", "code": "123456"}),
        json!("lock"),
    ] {
        assert_eq!(bad(body.clone()), "remote.request_invalid", "{body}");
    }
    for home in [
        "away_on",
        "limits",
        "relay",
        "pair",
        "reset_2fa",
        "always",
        "",
    ] {
        assert_eq!(bad(json!({"change": home})), "remote.not_allowed", "{home}");
    }
    assert!(
        remote_page::screen(&json!({"change": "lock", "dev_machine": {"client": "x"}})).is_ok()
    );
    assert!(remote_page::screen_read(&json!({"dev_machine": {}})).is_ok());
    assert!(remote_page::screen_read(&json!({"device": "bob-desktop"})).is_err());
}

#[test]
fn compose_from_away_takes_one_code_for_a_project_on_its_own_list() {
    let t = TempStore::new();
    let (alice, _) = two(&t);
    let store = t.open();
    let on = |project: &str, code: Option<&str>| {
        let mut body = json!({"change": "compose_on", "project": project});
        if let Some(code) = code {
            body["code"] = json!(code);
        }
        body
    };
    let code = app_code(&store, T0);
    let off_list = refused(&store, &alice, &on("shop", Some(&code)), T0);
    assert_eq!(off_list, "remote.project_not_allowed");
    let none = refused(&store, &alice, &on("example-app", None), T0);
    assert_eq!(none, "remote.code_needed");
    // The code was not used up by a refusal that never looked at it.
    assert!(send(&store, &alice, &on("example-app", Some(&code)), T0).unwrap());
    assert_eq!(row(&store, "alice-laptop").compose, ["example-app"]);
    assert!(row(&store, "bob-desktop").compose.is_empty(), "alone");
    assert!(!send(&store, &alice, &on("example-app", None), T0).unwrap());
    // Used: neither again nor for another action.
    let add = json!({"change": "project_add", "project": "shop", "code": code});
    assert_eq!(refused(&store, &alice, &add, T0), "remote.code_wrong");
    let later = app_code(&store, T0 + 60);
    let add = json!({"change": "project_add", "project": "shop", "code": later});
    assert!(send(&store, &alice, &add, T0 + 60).unwrap());
    let off = json!({"change": "project_off", "project": "example-app"});
    assert!(send(&store, &alice, &off, T0 + 61).unwrap());
    assert!(!send(&store, &alice, &off, T0 + 61).unwrap());
    let left = row(&store, "alice-laptop");
    assert_eq!(
        (left.projects, left.compose),
        (vec!["shop".to_owned()], vec![])
    );
    let said = store.read("audit.jsonl").unwrap().unwrap();
    assert!(said.contains("alice-laptop from away") && !said.contains(&later));
    for event in ["compose_added", "project_added", "project_taken"] {
        assert!(audit_events(&store).contains(&event.to_owned()), "{event}");
    }
}

#[test]
fn a_device_revokes_another_with_a_code_and_itself_with_none() {
    let t = TempStore::new();
    let (alice, bob) = two(&t);
    let store = t.open();
    let code = app_code(&store, T0);
    for name in ["alice-laptop", "carol-tower"] {
        let body = json!({"change": "revoke", "device": name, "code": code});
        assert_eq!(
            refused(&store, &alice, &body, T0),
            "remote.not_paired",
            "{name}"
        );
    }
    let bare = json!({"change": "revoke", "device": "bob-desktop"});
    assert_eq!(refused(&store, &alice, &bare, T0), "remote.code_needed");
    let body = json!({"change": "revoke", "device": "bob-desktop", "code": code});
    assert!(send(&store, &alice, &body, T0).unwrap());
    // Revoked while its message was on its way: nothing changes, no code is looked at.
    let own = json!({"change": "compose_off", "project": "example-app"});
    assert_eq!(refused(&store, &bob, &own, T0 + 1), "remote.revoked");
    let next = app_code(&store, T0 + 60);
    let add = json!({"change": "project_add", "project": "shop", "code": next});
    assert_eq!(refused(&store, &bob, &add, T0 + 60), "remote.revoked");
    assert!(
        remote_page::read(&t.dir, &bob, &Live::default(), T0 + 1, &protected()).is_err(),
        "nor does it read"
    );
    let add = json!({"change": "project_add", "project": "shop", "code": next});
    assert!(send(&store, &alice, &add, T0 + 60).unwrap(), "still unused");
    assert!(send(&store, &alice, &json!({"change": "revoke_self"}), T0 + 61).unwrap());
    let again = json!({"change": "lock"});
    assert_eq!(refused(&store, &alice, &again, T0 + 62), "remote.revoked");
}

#[test]
fn the_lock_shuts_from_away_and_nothing_opens_it() {
    let t = TempStore::new();
    let (alice, _) = two(&t);
    let store = t.open();
    assert!(send(&store, &alice, &json!({"change": "lock"}), T0).unwrap());
    assert_eq!(status(&store, T0)["away"], false);
    let own = json!({"change": "compose_off", "project": "example-app"});
    assert_eq!(refused(&store, &alice, &own, T0 + 1), "remote.away_off");
}

#[test]
fn lock_outs_of_a_device_grow_and_leave_home_and_the_others_alone() {
    let t = TempStore::new();
    let (alice, bob) = two(&t);
    let store = t.open();
    let s = protected();
    let add = |code: &str| json!({"change": "project_add", "project": "shop", "code": code});
    let mut at = T0;
    for minutes in [15, 30, 60, 120, 240, 480, 960, 1440, 1440] {
        // Over all its messages together: a submit's code counts with the page's.
        for n in 0..5 {
            let wrong = wrong_code(&store, at);
            let code = if n % 2 == 0 {
                refused(&store, &alice, &add(&wrong), at)
            } else {
                let key = &alice.fingerprint;
                let e = projects::add_from_away(&store, key, "shop", Some(&wrong), at, &s);
                e.unwrap_err().code().to_owned()
            };
            let last = if n == 4 {
                "remote.code_locked"
            } else {
                "remote.code_wrong"
            };
            assert_eq!(code, last, "{minutes} {n}");
        }
        let until = read(&t, &alice, at)["codes_locked_until"].as_i64().unwrap();
        assert_eq!(until - at, minutes * 60);
        let right = app_code(&store, at);
        assert_eq!(
            refused(&store, &alice, &add(&right), at),
            "remote.code_locked"
        );
        at = until;
        if minutes >= 960 {
            open_for(&store, 7 * DAY, at);
        }
    }
    let still = json!({"change": "compose_off", "project": "example-app"});
    assert!(
        !send(&store, &alice, &still, at - 1).unwrap(),
        "no code needed"
    );
    // Home takes a code while the device is locked out, and so does another device.
    let home = json!({"command": "projects", "name": "bob-desktop",
                      "set": ["example-app", "shop"], "code": app_code(&store, at - 1)});
    let said = request::answer(&store, &home.to_string(), at - 1, &s);
    assert_eq!(said["added"], json!(["shop"]), "{said}");
    assert!(read(&t, &bob, at - 1)["codes_locked_until"].is_null());
    // A right code ends the row: the next lock-out is a short one again.
    at += 60;
    assert!(send(&store, &alice, &add(&app_code(&store, at)), at).unwrap());
    for _ in 0..5 {
        let shut =
            json!({"change": "project_add", "project": "blog", "code": wrong_code(&store, at)});
        refused(&store, &alice, &shut, at);
    }
    let until = read(&t, &alice, at)["codes_locked_until"].as_i64().unwrap();
    assert_eq!(until - at, 15 * 60);
    // Codes sent on and on during a lock-out leave one line, not one each.
    let before = audit_events(&store).len();
    for _ in 0..50 {
        let again = json!({"change": "revoke", "device": "bob-desktop", "code": "000000"});
        assert_eq!(refused(&store, &alice, &again, at), "remote.code_locked");
    }
    assert_eq!(audit_events(&store).len(), before + 1);
}

#[test]
fn what_a_device_reads_is_its_own_and_names_what_it_may_change() {
    let t = TempStore::new();
    let (alice, _) = two(&t);
    let store = t.open();
    let set = json!({"command": "projects", "name": "bob-desktop", "set": ["secret-app"],
                     "code": app_code(&store, T0)});
    let done = request::answer(&store, &set.to_string(), T0, &protected());
    assert_eq!(done["added"], json!(["secret-app"]), "{done}");
    let home = format!("mbh1_{}", "a".repeat(64));
    relay_link::set(&store, "wss://m.example.com", &home, "alice@build-1", T0).unwrap();
    let live = Live {
        lines: [(FIRST.to_owned(), (Some(T0 - 50), Ends::Never))].into(),
        sessions: vec![T0 - 40],
        uploads: 1,
        watches: 2,
        ..Live::default()
    };
    let said = remote_page::read(&t.dir, &alice, &live, T0 + 1, &protected()).unwrap();
    assert_eq!(
        said["features"],
        json!(mulebox_gateway::remote_page::FEATURES)
    );
    assert_eq!(said["device"]["name"], "alice-laptop");
    assert_eq!(said["device"]["projects"], json!(["example-app"]));
    assert_eq!(said["others"].as_array().unwrap().len(), 1);
    let other: Vec<&String> = said["others"][0].as_object().unwrap().keys().collect();
    assert_eq!(other, ["last_used", "name"]);
    assert_eq!(said["relays"][0]["connected_since"], json!(T0 - 50));
    assert_eq!(said["sessions"][0]["since"], json!(T0 - 40));
    assert_eq!(
        said["may"],
        json!([
            "compose_on",
            "project_add",
            "revoke",
            "compose_off",
            "project_off",
            "revoke_self",
            "lock"
        ])
    );
    let text = said.to_string();
    for hidden in ["secret-app", "alice@build-1", "mbh1_"] {
        assert!(!text.contains(hidden), "{hidden}: {text}");
    }
    admin::revoke(&store, "bob-desktop", "test", T0 + 2).unwrap();
    let alone = read(&t, &alice, T0 + 3);
    assert!(!alone["may"].as_array().unwrap().contains(&json!("revoke")));
}

#[test]
fn its_audit_lines_are_its_own_and_none_from_before_it_was_paired() {
    let t = TempStore::new();
    let (alice, _) = two(&t);
    let store = t.open();
    let line = |at: Now, device: &str| {
        let row = json!({"at": at, "event": "request", "device": device, "op": "rpc"});
        store
            .append_line("requests.jsonl", &row.to_string())
            .unwrap();
    };
    line(T0 - 9000, "alice-laptop");
    line(T0, "bob-desktop");
    line(T0, "alice-laptop-2");
    for n in 0..150 {
        line(T0 + n, "alice-laptop");
    }
    let rows = audit_read::own(&t.dir, &alice).unwrap();
    assert_eq!(rows.len(), 100);
    assert_eq!(rows[0]["at"], json!(T0 + 149));
    assert!(rows.iter().all(|r| r["device"] == "alice-laptop"));
    // The line of a machine it revoked says which, not that machine's key.
    let at = T0 + 200;
    let gone = json!({"change": "revoke", "device": "bob-desktop", "code": app_code(&store, at)});
    assert!(send(&store, &alice, &gone, at).unwrap());
    let rows = audit_read::own(&t.dir, &alice).unwrap();
    let revoked = rows.iter().find(|r| r["event"] == "revoked").unwrap();
    assert_eq!(revoked["device"], "bob-desktop");
    assert!(revoked.get("fingerprint").is_none(), "{revoked}");
}
