//! Several relays as the store keeps them (M36.4): who is given which, what takes a code, what a crash
//! leaves, and what a gateway from before them reads. several.rs has them running.

mod common;

use common::{HOME_TOKEN, T0, TempStore, app_code, device_key, pair, protected, status};
use mulebox_gateway::devices::Device;
use mulebox_gateway::relays::{self, FIRST};
use mulebox_gateway::serve::state::Snapshot;
use mulebox_gateway::store::Store;
use mulebox_gateway::{Now, always, away, lock, relay_link, request};
use mulebox_relay::token;
use serde_json::{Value, json};

const CODE_S: i64 = 30;

/// A node with the relay `m` and alice's and bob's dev machines, and a clock that moves on a code's step
/// whenever one is used.
struct Home {
    t: TempStore,
    at: Now,
}

impl Home {
    fn new() -> Self {
        let t = TempStore::new();
        let store = t.open();
        relay_link::set(&store, "wss://m.example.com", HOME_TOKEN, "test", T0).unwrap();
        pair(&store, "alice-laptop", &device_key(), T0 - 600);
        pair(&store, "bob-desktop", &device_key(), T0 - 300);
        drop(store);
        Self { t, at: T0 }
    }

    fn store(&self) -> Store {
        self.t.open()
    }

    fn ask(&self, line: &Value) -> Value {
        request::answer(&self.store(), &line.to_string(), self.at, &protected())
    }

    fn with_code(&mut self, line: &Value) -> Value {
        self.at += CODE_S;
        let mut line = line.clone();
        line["code"] = json!(app_code(&self.store(), self.at));
        self.ask(&line)
    }

    /// Adds a relay, its lock open always; its id.
    fn add(&mut self, name: &str) -> String {
        let said = self.with_code(&adding(name));
        assert_eq!(said["ok"], true, "{said}");
        said["relay_id"].as_str().unwrap().to_owned()
    }

    fn device(&self, name: &str) -> Device {
        let table = mulebox_gateway::table::read(&self.store()).unwrap();
        table.live(name).unwrap().clone()
    }

    fn snap(&self) -> Snapshot {
        Snapshot::load(&self.t.dir, self.at, &protected())
    }

    fn open(&self, id: &str) -> bool {
        lock::Lock::peek(&self.t.dir, id).unwrap().on(self.at)
    }

    /// As a paired device asks at home; the token it holds for `id` afterwards.
    fn tell(&self, name: &str, have: &[String]) -> Value {
        let fingerprint = self.device(name).fingerprint;
        self.ask(&json!({"command": "relays", "fingerprint": fingerprint, "have": have}))
    }
}

fn adding(name: &str) -> Value {
    let token = format!("mbh1_{}", token::hash(name)); // 64 hex digits, another for each name
    json!({"command": "relay_add", "by": "dashboard", "name": name, "always": true,
           "url": format!("wss://{name}.example.net"), "token": token})
}

fn given(name: &str, set: &[&str]) -> Value {
    json!({"command": "device_relays", "by": "dashboard", "name": name, "set": set})
}

#[test]
fn adding_a_relay_takes_a_code_and_nothing_wrong_with_it_uses_one_up() {
    let mut home = Home::new();
    let travel = home.add("travel");
    assert!(relays::valid(&travel) && travel != FIRST);
    let rows = status(&home.store(), home.at)["relays"].clone();
    let names: Vec<_> = (rows.as_array().unwrap().iter())
        .map(|r| (r["name"].as_str().unwrap(), r["away"] == true))
        .collect();
    assert_eq!(names, [("m.example.com", false), ("travel", true)]);
    assert_eq!(home.ask(&adding("other"))["error"], "remote.code_needed");

    home.at += CODE_S;
    let code = app_code(&home.store(), home.at);
    let same_token = adding("travel")["token"].clone();
    for (field, value) in [
        ("name", json!("Travel")),
        ("name", json!("m.example.com")),
        ("name", json!("a b")),
        ("name", json!("-x")),
        ("url", json!("wss://travel.example.net")),
        ("url", json!("wss://m.example.com:443/mulebox/relay")),
        ("token", same_token),
        ("token", json!(HOME_TOKEN)),
    ] {
        let mut line = adding("other");
        line["code"] = json!(code);
        line[field] = value.clone();
        let said = home.ask(&line);
        assert_eq!(said["error"], "remote.request_invalid", "{field} {value}");
    }
    let mut line = adding("other");
    line["code"] = json!(code);
    assert_eq!(home.ask(&line)["ok"], true, "the code was still good");
    let log = home.store().read("audit.jsonl").unwrap().unwrap();
    let said = status(&home.store(), home.at).to_string();
    assert!(!log.contains("mbh1_") && !said.contains("mbh1_"));
    for n in 0..relays::MOST {
        let said = home.with_code(&adding(&format!("more-{n}")));
        if said["ok"] != true {
            assert_eq!(n, relays::MOST - 3, "{said}");
            return;
        }
    }
    panic!("no end to relays");
}

#[test]
fn each_relay_hears_only_of_those_who_use_it() {
    let mut home = Home::new();
    let travel = home.add("travel");
    away::on(&home.store(), FIRST, Some(3600), "test", home.at).unwrap();
    assert_eq!(home.snap().tokens(&travel), [], "nobody was given it");
    home.with_code(&given("bob-desktop", &[&travel, FIRST]));
    let told = home.tell("bob-desktop", &[]);
    assert_eq!(told["relays"][0]["name"], "travel");
    let held: Vec<&str> = (told["relays"].as_array().unwrap().iter())
        .map(|r| r["token"].as_str().unwrap())
        .collect();
    let (snap, all) = (home.snap(), |id: &str| home.snap().tokens(id));
    let names = |id: &str| -> Vec<String> { all(id).into_iter().map(|t| t.id).collect() };
    assert_eq!(names(&travel), ["bob-desktop"]);
    assert_eq!(names(FIRST), ["alice-laptop", "bob-desktop"]);
    let hashes = |id: &str| -> Vec<String> { all(id).into_iter().map(|t| t.hash).collect() };
    assert_eq!(hashes(&travel), [token::hash(held[0])]);
    assert!(
        !hashes(FIRST).contains(&token::hash(held[0])),
        "a token of one relay is refused at another"
    );
    assert!(hashes(FIRST).contains(&token::hash(held[1])));

    // What a relay announces of a device that does not use it is not taken.
    assert!(!snap.known_at("alice-laptop", &travel));
    let alice = home.device("alice-laptop");
    let no = snap.admits(&alice, &travel).unwrap_err();
    assert_eq!(no.code(), "remote.relay_not_given");
    snap.admits(&alice, FIRST).unwrap();

    // Asked again with the tokens it holds, it gets no new ones; with others, new ones.
    let have: Vec<String> = held.iter().map(|t| token::hash(t)).collect();
    let again = home.tell("bob-desktop", &have);
    assert!(again.to_string().contains(&have[0]) && !again.to_string().contains("mbd1_"));
    let lost = home.tell("bob-desktop", &have[..1]);
    assert!(lost["relays"][0]["hash"].is_string() && lost["relays"][1]["token"].is_string());
}

#[test]
fn giving_an_open_relay_takes_a_code_and_taking_one_away_none() {
    let mut home = Home::new();
    let travel = home.add("travel");
    let both = given("alice-laptop", &[&travel, FIRST]);
    assert_eq!(home.ask(&both)["error"], "remote.code_needed");
    assert_eq!(home.with_code(&both)["ok"], true);
    // Another order, and one less, open nothing.
    for less in [
        vec![FIRST, travel.as_str()],
        vec![travel.as_str()],
        vec![travel.as_str(), FIRST], // the first is shut
        vec![],
    ] {
        assert_eq!(
            home.ask(&given("alice-laptop", &less))["ok"],
            true,
            "{less:?}"
        );
    }
    assert!(
        home.snap().tokens(&travel).is_empty(),
        "gone from the relay's list"
    );
    let no = home.snap().admits(&home.device("alice-laptop"), &travel);
    assert_eq!(no.unwrap_err().code(), "remote.relay_not_given");
    for (set, error) in [
        (vec![FIRST, FIRST], "remote.request_invalid"),
        (vec!["../x"], "remote.request_invalid"),
        (vec!["0123456789abcdef"], "remote.relay_unset"),
        (vec![FIRST, &travel, FIRST], "remote.request_invalid"),
    ] {
        assert_eq!(
            home.ask(&given("alice-laptop", &set))["error"],
            error,
            "{set:?}"
        );
    }
    assert_eq!(
        home.ask(&given("nobody", &[FIRST]))["error"],
        "remote.not_paired"
    );
}

#[test]
fn a_device_that_asks_for_its_relays_gets_the_owners_pick_and_no_other() {
    let mut home = Home::new();
    let travel = home.add("travel");
    let told = home.tell("alice-laptop", &[]).to_string();
    assert!(
        told.contains("m.example.com") && !told.contains("travel"),
        "{told}"
    );
    // Nor does naming one help, whoever's hands the device is in.
    let fingerprint = home.device("alice-laptop").fingerprint;
    let line = json!({"command": "relays", "fingerprint": fingerprint, "have": [],
                      "set": [travel], "relay": travel});
    assert!(!home.ask(&line).to_string().contains("travel"));
    assert_eq!(home.device("alice-laptop").picked(), [FIRST]);
    let revoke = json!({"command": "revoke", "name": "alice-laptop"});
    assert_eq!(home.ask(&revoke)["ok"], true);
    let line = json!({"command": "relays", "fingerprint": fingerprint, "have": []});
    assert_eq!(home.ask(&line)["error"], "remote.not_paired");
}

#[test]
fn one_lock_is_shut_alone_and_no_name_shuts_every_one() {
    let mut home = Home::new();
    let travel = home.add("travel");
    away::on(&home.store(), FIRST, Some(3600), "test", home.at).unwrap();
    let off = |id: Option<&str>| {
        let mut line = json!({"command": "away_off", "by": "test"});
        if let Some(id) = id {
            line["relay"] = json!(id);
        }
        line
    };
    home.ask(&off(Some(&travel)));
    assert_eq!((home.open(FIRST), home.open(&travel)), (true, false));
    let on = json!({"command": "always_on", "relay": travel});
    assert_eq!(home.ask(&on)["error"], "remote.code_needed");
    let said = home.with_code(&on);
    assert_eq!(
        (&said["always"], &said["relay_id"]),
        (&json!(true), &json!(travel))
    );
    assert!(
        !lock::Lock::peek(&home.t.dir, FIRST)
            .unwrap()
            .reach(home.at)
            .eq(&Now::MAX)
    );
    // An older dashboard, or an older dev machine, names none: shut means shut.
    home.ask(&off(None));
    assert_eq!((home.open(FIRST), home.open(&travel)), (false, false));
    let unknown = home.ask(&off(Some("0123456789abcdef")));
    assert_eq!(unknown["error"], "remote.relay_unset");
}

#[test]
fn a_crash_between_two_files_leaves_a_shut_relay_or_none() {
    let mut home = Home::new();
    let travel = home.add("travel");
    home.with_code(&given("alice-laptop", &[&travel]));
    let alice = home.device("alice-laptop");
    let store = home.store();
    // Removing it was cut after its lock, or after `relay.json`.
    lock::clear(&store, &travel).unwrap();
    assert!(!home.snap().dial(&travel));
    store
        .remove(&relays::file(&travel, relay_link::FILE))
        .unwrap();
    let snap = home.snap();
    assert!(snap.relay(&travel).is_none() && !snap.dial(&travel) && snap.broken.is_none());
    assert_eq!(
        snap.admits(&alice, &travel).unwrap_err().code(),
        "remote.away_off"
    );
    // A lock without its relay opens nothing.
    always::on(&store, &travel, "test", home.at).unwrap();
    let snap = home.snap();
    assert!(!snap.any_open() && snap.tokens(&travel).is_empty());
    // One that does not read is shut alone (tests/taken.rs), and the others go on.
    away::on(&store, FIRST, Some(3600), "test", home.at).unwrap();
    store
        .write(&relays::file(&travel, relay_link::FILE), "{")
        .unwrap();
    let snap = home.snap();
    assert!(snap.relay(&travel).unwrap().broken.is_some());
    assert!(snap.broken.is_none() && snap.dial(FIRST) && !snap.dial(&travel));
}

#[test]
fn a_removed_relay_leaves_nothing_and_is_nobodys_any_more() {
    let mut home = Home::new();
    let travel = home.add("travel");
    home.with_code(&given("alice-laptop", &[&travel, FIRST]));
    home.with_code(&given("bob-desktop", &[&travel]));
    home.tell("alice-laptop", &[]);
    let first = home.device("alice-laptop").relay_hash;
    let said = home.ask(&json!({"command": "relay_forget", "relay": travel}));
    assert_eq!(
        (&said["ok"], &said["removed"]),
        (&json!(true), &json!(travel))
    );
    assert!(!home.t.dir.join("relays").join(&travel).exists());
    let alice = home.device("alice-laptop");
    assert_eq!((alice.picked(), &alice.relay_hash), (vec![FIRST], &first));
    assert!(alice.relay_hashes.is_empty());
    let bob = home.device("bob-desktop").picked().len();
    assert_eq!(bob, 0, "none is given in its place");
    // The first removed too, whoever is paired uses the next first one, with a new token.
    home.ask(&json!({"command": "relay_forget"}));
    for name in ["alice-laptop", "bob-desktop"] {
        let device = home.device(name);
        assert_eq!((device.picked(), &device.relay_hash), (vec![FIRST], &None));
    }
    assert_eq!(
        home.add("new"),
        FIRST,
        "in the place an older gateway reads"
    );
    assert_eq!(home.snap().tokens(FIRST), []);
}

#[test]
fn the_first_removed_leaves_the_others_and_a_request_with_no_name_is_about_what_is_there() {
    let mut home = Home::new();
    let travel = home.add("travel");
    home.ask(&json!({"command": "relay_forget", "relay": FIRST}));
    let said = status(&home.store(), home.at);
    assert_eq!(
        (&said["always"], &said["relays"][0]["id"]),
        (&json!(true), &json!(travel))
    );
    assert!(said["relay"]["url"].as_str().unwrap().contains("travel"));
    let on = home.with_code(&json!({"command": "away_on", "seconds": 600}));
    assert_eq!(
        (&on["relay_id"], &on["was_always"]),
        (&json!(travel), &json!(true))
    );
}

#[test]
fn an_older_gateway_put_back_sees_the_first_relay_and_its_word_counts_for_all() {
    let mut home = Home::new();
    let travel = home.add("travel");
    home.with_code(&given("bob-desktop", &[&travel]));
    assert!(home.device("alice-laptop").relay_hash.is_some());
    let store = home.store();
    always::on(&store, FIRST, "test", home.at).unwrap();
    // What it reads: its own files where they were, with nothing in them it refuses.
    let kept: Value = store.read_json(relay_link::FILE).unwrap().unwrap();
    let fields: Vec<_> = kept.as_object().unwrap().keys().cloned().collect();
    assert_eq!(fields, ["home_token", "set_at", "url"]);
    // It turned the first on for a time, which says nothing of the other; then off, which is all it had.
    let says = |event: &str| {
        let line = json!({"at": home.at, "event": event, "by": "home"});
        store.append_line("audit.jsonl", &line.to_string()).unwrap();
    };
    says("away_on");
    assert!(always::settle(&store, FIRST).unwrap());
    assert!(!always::settle(&store, &travel).unwrap());
    says("away_off");
    assert!(always::settle(&store, &travel).unwrap());
    assert!(!home.open(&travel));
}

#[test]
fn a_machine_paired_again_keeps_its_relays_and_gets_the_token_of_its_own() {
    let mut home = Home::new();
    let travel = home.add("travel");
    home.with_code(&given("alice-laptop", &[&travel, FIRST]));
    let done = pair(&home.store(), "alice-laptop", &device_key(), home.at + 60);
    assert!(done["relay"].as_str().unwrap().contains("travel"));
    let alice = home.device("alice-laptop");
    assert_eq!(alice.picked(), [travel.as_str(), FIRST]);
    let hash = token::hash(done["relay_token"].as_str().unwrap());
    assert_eq!(alice.token_hash(&travel), Some(&hash));
    assert_eq!(alice.token_hash(FIRST), None, "asked for with `relays`");
}

#[test]
fn a_relay_has_the_owners_name_or_its_hosts() {
    let home = Home::new();
    let name = |name: &str| home.ask(&json!({"command": "relay_name", "name": name}));
    assert_eq!(name("home")["relays"][0]["name"], "home");
    assert_eq!(name("no spaces")["error"], "remote.request_invalid");
    let said = name("");
    assert_eq!(said["relays"][0]["name"], "m.example.com");
    assert_eq!(said["relays"][0]["named"], false);
}

#[test]
fn a_disk_with_no_room_for_the_log_still_shuts_every_relay() {
    let mut home = Home::new();
    let travel = home.add("travel");
    away::on(&home.store(), FIRST, Some(3600), "test", home.at).unwrap();
    let log = home.t.dir.join("audit.jsonl");
    std::fs::remove_file(&log).unwrap();
    std::fs::create_dir(&log).unwrap();
    let said = home.ask(&json!({"command": "away_off"}));
    assert_eq!((&said["ok"], &said["shut"]), (&json!(false), &json!(true)));
    assert_eq!((home.open(FIRST), home.open(&travel)), (false, false));
}
