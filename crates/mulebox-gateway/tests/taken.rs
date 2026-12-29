//! What the owner takes away holds (design.md, Several relays, What a security review added): on a full disk,
//! after an older gateway ran, and with one relay's files out of reach.

mod common;

use common::{HOME_TOKEN, T0, TempStore, app_code, device_key, pair, protected};
use mulebox_gateway::devices::Device;
use mulebox_gateway::lock::Lock;
use mulebox_gateway::relays::{self, FIRST};
use mulebox_gateway::serve::state::Snapshot;
use mulebox_gateway::{Now, always, away, nodes, relay_link, relay_uses, request, table};
use serde_json::{Value, json};

const TOKEN_2: &str = "mbh1_2222222222222222222222222222222222222222222222222222222222222222";

/// The first relay and `travel`, both always connected, with alice on the first and bob on `travel` alone.
fn home() -> (TempStore, String) {
    let t = TempStore::new();
    let store = t.open();
    relay_link::set(&store, "wss://m.example.com", HOME_TOKEN, "test", T0).unwrap();
    for (name, at) in [("alice-laptop", T0 - 600), ("bob-desktop", T0 - 300)] {
        pair(&store, name, &device_key(), at);
    }
    let url = "wss://travel.example.com";
    let config = relays::to_add(&store, Some("travel"), url, TOKEN_2, T0).unwrap();
    let travel = relays::add(&store, &config, "test", T0).unwrap();
    for id in [FIRST, &travel] {
        always::on(&store, id, "test", T0).unwrap();
    }
    let mut devices = table::read(&store).unwrap();
    let bob = devices.live_mut("bob-desktop").unwrap();
    bob.pick(std::slice::from_ref(&travel));
    let key = bob.fingerprint.clone();
    table::keep(&store, &devices).unwrap();
    relay_uses::tell(&store, &key, &[], T0).unwrap();
    drop(store);
    (t, travel)
}

fn ask(t: &TempStore, line: &Value) -> Value {
    request::answer(&t.open(), &line.to_string(), T0, &protected())
}

fn coded(t: &TempStore, mut line: Value, at: Now) -> Value {
    line["code"] = json!(app_code(&t.open(), at));
    request::answer(&t.open(), &line.to_string(), at, &protected())
}

fn device(t: &TempStore, name: &str) -> Device {
    let devices = table::peek(&t.dir).unwrap();
    devices.all().find(|d| d.name == name).unwrap().clone()
}

fn open(t: &TempStore, id: &str) -> bool {
    Lock::peek(&t.dir, id).is_ok_and(|l| l.on(T0))
}

fn log(t: &TempStore) -> String {
    std::fs::read_to_string(t.dir.join("audit.jsonl")).unwrap()
}

#[test]
fn what_is_taken_away_holds_when_the_log_cannot_say_so() {
    let (t, travel) = home();
    nodes::on(&t.open(), "test", T0).unwrap();
    std::fs::remove_file(t.dir.join("audit.jsonl")).unwrap();
    std::fs::create_dir(t.dir.join("audit.jsonl")).unwrap();
    for line in [
        json!({"command": "nodes_off"}),
        json!({"command": "device_relays", "name": "bob-desktop", "set": []}),
        json!({"command": "projects", "name": "bob-desktop", "set": []}),
        json!({"command": "limits", "set": {"uploads": 1}}),
        json!({"command": "revoke", "name": "alice-laptop"}),
    ] {
        let said = ask(&t, &line);
        assert_eq!(
            (&said["ok"], &said["shut"]),
            (&json!(false), &json!(true)),
            "{line}: {said}"
        );
        let text = said["message"].as_str().unwrap();
        assert!(text.contains("that is done"), "{text}");
    }
    assert!(!nodes::peek(&t.dir).unwrap());
    assert!(device(&t, "alice-laptop").revoked_at.is_some());
    let bob = device(&t, "bob-desktop");
    assert!(!bob.uses(&travel) && bob.projects.is_empty());
    let snap = Snapshot::load(&t.dir, T0, &protected());
    assert_eq!(snap.limits.uploads, 1);
}

#[test]
fn a_revoke_that_cannot_be_written_says_that_the_device_is_still_in() {
    let (t, _) = home();
    // Nothing new can take the place of the table.
    std::fs::create_dir_all(t.dir.join(".devices.json.new/full")).unwrap();
    let said = ask(&t, &json!({"command": "revoke", "name": "alice-laptop"}));
    let text = said["message"].as_str().unwrap();
    assert_eq!((&said["ok"], &said["shut"]), (&json!(false), &Value::Null));
    assert!(text.starts_with("alice-laptop is not revoked"), "{text}");
    assert!(text.contains("`mulebox away off`"), "{text}");
    assert!(!log(&t).contains("\"revoked\""), "nor is it said to be");
    // What it names works there.
    assert_eq!(ask(&t, &json!({"command": "away_off"}))["ok"], true);
    assert!(!open(&t, FIRST));
}

#[test]
fn a_word_said_to_an_older_gateway_shuts_the_timed_lock_of_every_relay() {
    let (t, travel) = home();
    let store = t.open();
    let on = |id: &str| away::on(&store, id, Some(3600), "test", T0).unwrap();
    on(&travel);
    assert!(
        !always::settle(&store, &travel).unwrap(),
        "nothing was said since"
    );
    // It turned the first on for a time: no word on the other.
    let says = |event: &str| {
        let line = json!({"at": T0, "event": event, "by": "home"});
        store.append_line("audit.jsonl", &line.to_string()).unwrap();
    };
    says("away_on");
    assert!(!always::settle(&store, &travel).unwrap());
    says("away_off");
    assert!(always::settle(&store, &travel).unwrap());
    assert!(!open(&t, &travel));
    // With no word at all it is open again, and the journal says so.
    on(&travel);
    store
        .write_json(away::STATUS, &json!({"away": false}))
        .unwrap();
    let said = always::open_again(&t.dir, T0).unwrap().join("\n");
    assert!(said.contains("through travel, for a time since"), "{said}");
}

#[test]
fn a_new_first_relay_never_gets_the_tokens_the_one_before_saw() {
    for add in [false, true] {
        let (t, _) = home();
        assert!(device(&t, "alice-laptop").relay_hash.is_some());
        std::fs::remove_file(t.dir.join(relay_link::FILE)).unwrap(); // as an older gateway forgets it
        let store = t.open();
        let (url, token) = ("wss://new.example.com", HOME_TOKEN);
        if add {
            let config = relays::to_add(&store, Some("new"), url, token, T0).unwrap();
            assert_eq!(relays::add(&store, &config, "test", T0).unwrap(), FIRST);
        } else {
            relay_link::set(&store, url, token, "test", T0).unwrap();
        }
        assert_eq!(device(&t, "alice-laptop").relay_hash, None);
    }
}

#[test]
fn the_owners_picks_outlive_an_older_gateway_that_writes_the_table() {
    let (t, travel) = home();
    let nobody = json!({"command": "device_relays", "name": "alice-laptop", "set": []});
    assert_eq!(ask(&t, &nobody)["ok"], true);
    let held = device(&t, "bob-desktop").token_hash(&travel).cloned();
    assert!(held.is_some());
    // It reads the fields it knows, gives bob a token for the first relay, and writes the table whole.
    let store = t.open();
    let mut raw: Value = store.read_json("devices.json").unwrap().unwrap();
    for row in raw["devices"].as_array_mut().unwrap() {
        let row = row.as_object_mut().unwrap();
        row.remove("relays");
        row.remove("relay_hashes");
        row.insert("relay_hash".into(), json!("a".repeat(64)));
    }
    store.write_json("devices.json", &raw).unwrap();
    drop(store);
    let bob = device(&t, "bob-desktop");
    assert_eq!(bob.picked(), [travel.as_str()]);
    assert_eq!(
        bob.token_hash(&travel),
        held.as_ref(),
        "nor is its token lost"
    );
    assert_eq!(device(&t, "alice-laptop").picked(), Vec::<&str>::new());
    let snap = Snapshot::load(&t.dir, T0, &protected());
    assert_eq!(snap.tokens(FIRST), [], "neither is on the first again");
    assert_eq!(snap.tokens(&travel).len(), 1);
}

#[test]
fn one_relay_alone_writes_no_file_of_picks() {
    let t = TempStore::new();
    common::open_for(&t.open(), 3600, T0);
    pair(&t.open(), "alice-laptop", &device_key(), T0);
    assert!(!t.dir.join(table::PICKS).exists());
}

#[test]
fn a_machine_paired_again_with_its_key_is_listed_once() {
    let (t, _) = home();
    let key = device_key();
    for at in [T0 + 60, T0 + 120] {
        pair(&t.open(), "carol-laptop", &key, at);
    }
    let tokens = Snapshot::load(&t.dir, T0 + 120, &protected()).tokens(FIRST);
    let hers = tokens.iter().filter(|t| t.id == "carol-laptop");
    assert_eq!(hers.count(), 1);
}

#[test]
fn shutting_all_shuts_the_first_when_the_others_cannot_be_listed() {
    let (t, travel) = home();
    let (there, away) = (t.dir.join("relays"), t.dir.join("elsewhere"));
    std::fs::rename(&there, &away).unwrap();
    std::fs::write(&there, "no folder").unwrap();
    let said = ask(&t, &json!({"command": "away_off"}));
    assert_eq!((&said["ok"], &said["shut"]), (&json!(false), &Value::Null));
    assert!(!open(&t, FIRST), "{said}");
    // Back in reach, the word counts for it too: settled as it is read again (serve/state.rs).
    std::fs::remove_file(&there).unwrap();
    std::fs::rename(&away, &there).unwrap();
    assert!(open(&t, &travel));
    assert!(always::settle(&t.open(), &travel).unwrap());
    assert!(!open(&t, &travel));
}

#[test]
fn a_code_opens_the_relay_that_was_shown_and_no_other() {
    let (t, travel) = home();
    ask(&t, &json!({"command": "away_off"}));
    let rows = ask(&t, &json!({"command": "away_status"}))["relays"].clone();
    let shown = rows[1]["url"].clone();
    assert!(shown.as_str().unwrap().contains("travel.example.com"));
    // The names swapped with no code: each still leads to its own address.
    for (id, name) in [(FIRST, "other"), (&travel, "home"), (FIRST, "travel")] {
        let line = json!({"command": "relay_name", "relay": id, "name": name});
        assert_eq!(ask(&t, &line)["ok"], true);
    }
    let at = T0 + 60;
    for command in ["away_on", "always_on"] {
        let line = json!({"command": command, "relay": FIRST, "url": shown});
        let said = coded(&t, line, at);
        assert_eq!(said["error"], "remote.relay_changed", "{said}");
        assert!(
            said["message"]
                .as_str()
                .unwrap()
                .contains("wss://m.example.com")
        );
    }
    let urls = json!({&travel: "wss://m.example.com"});
    let uses = json!({"command": "device_relays", "name": "alice-laptop", "set": [FIRST, travel], "urls": urls});
    assert_eq!(coded(&t, uses, at)["error"], "remote.relay_changed");
    assert!(!open(&t, FIRST) && !open(&t, &travel));
    // The code was used up by none of them.
    let line = json!({"command": "away_on", "relay": travel, "url": shown, "seconds": 3600});
    let said = coded(&t, line, at);
    assert_eq!(
        (&said["ok"], &said["relay_id"]),
        (&json!(true), &json!(travel)),
        "{said}"
    );
    // Taking one away is never kept back by it.
    let less = json!({"command": "device_relays", "name": "bob-desktop", "set": [], "urls": {}});
    assert_eq!(ask(&t, &less)["ok"], true);
}

#[test]
fn a_relay_whose_files_do_not_read_is_shut_alone() {
    for (name, text) in [
        (always::FILE, "{"),
        (away::FILE, "[]"),
        (relay_link::FILE, "nothing"),
    ] {
        let (t, travel) = home();
        std::fs::write(t.dir.join(format!("relays/{travel}/{name}")), text).unwrap();
        let snap = Snapshot::load(&t.dir, T0, &protected());
        assert_eq!(snap.broken, None, "{name}");
        assert!(snap.dial(FIRST) && !snap.dial(&travel), "{name}");
        assert!(snap.tokens(&travel).is_empty() && !snap.tokens(FIRST).is_empty());
        let rows = ask(&t, &json!({"command": "away_status"}))["relays"].clone();
        assert_eq!(rows[0]["broken"], Value::Null);
        let of = rows
            .as_array()
            .unwrap()
            .iter()
            .find(|r| r["id"] == travel.as_str());
        let of = of.unwrap();
        assert!(of["broken"].is_string() && of["away"] == false, "{of}");
        // Not even with nodes let in, and not opened by a code.
        nodes::on(&t.open(), "test", T0).unwrap();
        assert!(!Snapshot::load(&t.dir, T0, &protected()).dial(&travel));
        let said = coded(
            &t,
            json!({"command": "always_on", "relay": travel}),
            T0 + 60,
        );
        assert_eq!(said["error"], "remote.store", "{said}");
        let gone = ask(&t, &json!({"command": "relay_forget", "relay": travel}));
        assert_eq!(
            (&gone["ok"], &gone["removed"]),
            (&json!(true), &json!(travel))
        );
        assert!(open(&t, FIRST), "{name}");
    }
}
