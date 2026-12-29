//! The decoy on a relay's VPS as the store keeps it (decoy.rs): how its hash comes, what takes a code, what
//! is told of it and what never is. `decoy_serve.rs` has it shown at a relay.

mod common;

use common::{HOME_TOKEN, T0, TempStore, app_code, device_key, pair, protected, status};
use mulebox_gateway::decoy::{self, Used};
use mulebox_gateway::relays::{self, FIRST};
use mulebox_gateway::{relay_link, request};
use mulebox_relay::token::{self, Kind};
use serde_json::{Value, json};

fn hash_of(seed: &str) -> String {
    token::hash(seed)
}

/// A node with one relay, whose `home add` gave one line with both.
fn node(line: &str) -> TempStore {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 600);
    relay_link::set(&store, "wss://m.example.com", line, "test", T0).unwrap();
    drop(store);
    t
}

fn both(hash: &str) -> String {
    format!("{HOME_TOKEN}_{hash}")
}

fn ask(t: &TempStore, line: &Value) -> Value {
    request::answer(&t.open(), &line.to_string(), T0, &protected())
}

fn row(t: &TempStore, n: usize) -> Value {
    status(&t.open(), T0)["relays"][n]["decoy"].clone()
}

fn uses(t: &TempStore, id: &str, hash: &str, count: u64) {
    let used = Used {
        hash: hash.to_owned(),
        count,
        first: T0,
        last: T0,
        from: None,
    };
    decoy::keep(&t.dir, id, &used).unwrap();
}

fn seen_line(t: &TempStore, through: u64) -> Value {
    json!({"command": "decoy_seen", "through": through, "generation": generation(t)})
}

/// The id of the first relay's decoy, as its notices have it.
fn generation(t: &TempStore) -> String {
    let relay = relays::load(&t.dir, T0).unwrap().remove(0);
    relay.config.decoy_id.unwrap()
}

#[test]
fn one_line_gives_the_home_token_and_the_decoy_and_neither_is_said_again() {
    let hash = hash_of("a");
    let t = node(&both(&hash));
    let relay = &relays::load(&t.dir, T0).unwrap()[0];
    assert_eq!(relay.config.home_token, HOME_TOKEN);
    assert_eq!(relay.config.decoy.as_deref(), Some(hash.as_str()));
    assert_eq!(row(&t, 0)["used"], Value::Null);
    for command in ["away_status", "list", "audit", "news"] {
        let said = ask(&t, &json!({"command": command})).to_string();
        assert!(!said.contains(&hash) && !said.contains(".backup"), "{said}");
    }
    // The same line again keeps it; a new token, as of a VPS set up anew at its address, or another
    // address never gets the decoy of the one before.
    let store = t.open();
    let set = |url: &str, line: &str| {
        relay_link::set(&store, url, line, "test", T0).unwrap();
        relays::load(&t.dir, T0).unwrap()[0].config.decoy.clone()
    };
    assert_eq!(set("wss://m.example.com", HOME_TOKEN), Some(hash.clone()));
    assert_eq!(set("wss://m2.example.com", HOME_TOKEN), None);
    assert_eq!(set("wss://m.example.com", &both(&hash)), Some(hash));
    let other = format!("mbh1_{}", hash_of("other"));
    assert_eq!(set("wss://m.example.com", &other), None);
}

#[test]
fn a_relay_without_one_goes_on_and_says_nothing() {
    let t = node(HOME_TOKEN);
    assert_eq!(row(&t, 0), Value::Null);
    let file = t.open().read(relay_link::FILE).unwrap().unwrap();
    assert!(!file.contains("decoy"), "as an older gateway wrote it");
    let said = ask(&t, &json!({"command": "decoy_seen", "through": 3}));
    assert_eq!(said["ok"], true, "{said}");
}

#[test]
fn every_decoy_takes_a_code_the_first_and_the_same_one_too() {
    let t = node(HOME_TOKEN);
    let (one, two) = (hash_of("a"), hash_of("b"));
    let give = |hash: &str| json!({"command": "relay_decoy", "relay": FIRST, "decoy": hash});
    let kept = || relays::load(&t.dir, T0).unwrap()[0].config.decoy.clone();
    // A job on the node, or anybody on the LAN, could set a false one.
    assert_eq!(ask(&t, &give(&one))["error"], "remote.code_needed");
    assert_eq!(kept(), None);
    for (n, hash) in [&one, &one, &two].into_iter().enumerate() {
        assert_eq!(ask(&t, &give(hash))["error"], "remote.code_needed");
        let at = T0 + 30 * i64::try_from(n).unwrap();
        let mut line = give(&format!(" {hash}\n"));
        line["code"] = json!(app_code(&t.open(), at));
        let said = request::answer(&t.open(), &line.to_string(), at, &protected());
        assert_eq!((&said["ok"], kept().as_ref()), (&json!(true), Some(hash)));
    }
    // What is no hash is not said back: it may be a token pasted in the wrong field.
    let device = token::generate(Kind::Device);
    for wrong in [HOME_TOKEN, device.as_str(), "", "xyz", &both(&one)] {
        let said = ask(&t, &give(wrong));
        assert_eq!(said["error"], "remote.request_invalid");
        assert!(wrong.is_empty() || !said.to_string().contains(wrong));
    }
    let said = ask(
        &t,
        &json!({"command": "relay_decoy", "decoy": [HOME_TOKEN]}),
    );
    assert!(!said.to_string().contains("mbh1_"), "{said}");
    let log = t.open().read("audit.jsonl").unwrap().unwrap();
    assert!(!log.contains(&one) && !log.contains("mbh1_") && !log.contains("mbd1_"));
}

#[test]
fn two_relays_never_have_the_same_one() {
    let hash = hash_of("a");
    let t = node(&both(&hash));
    let store = t.open();
    let travel = |decoy: &str| {
        let line = format!("mbh1_{}_{decoy}", hash_of("travel"));
        relays::to_add(&store, Some("travel"), "wss://t.example.net", &line, T0)
    };
    assert!(travel(&hash).is_err());
    let config = travel(&hash_of("b")).unwrap();
    let id = relays::add(&store, &config, "test", T0).unwrap();
    drop(store);
    let said = ask(
        &t,
        &json!({"command": "relay_decoy", "relay": id, "decoy": hash}),
    );
    assert_eq!(said["error"], "remote.request_invalid", "{said}");

    // Each one's uses are its own, and go with it.
    uses(&t, &id, &hash_of("b"), 2);
    assert_eq!(row(&t, 0)["used"], Value::Null);
    assert_eq!(row(&t, 1)["used"]["count"], 2);
    relays::remove(&t.open(), &id, "test", T0).unwrap();
    assert!(!t.dir.join("relays").join(&id).exists());
}

#[test]
fn seen_puts_it_away_until_the_next_use_and_no_further() {
    let hash = hash_of("a");
    let t = node(&both(&hash));
    uses(&t, FIRST, &hash, 5);
    let seen = |through: u64| {
        let said = ask(&t, &seen_line(&t, through));
        assert_eq!(said["ok"], true, "{said}");
        said["relays"][0]["decoy"]["used"].clone()
    };
    assert_eq!(seen(3)["count"], 2, "two came after what the page showed");
    assert_eq!(seen(u64::MAX), Value::Null);
    // Whoever marked them, the row goes on telling.
    assert_eq!(
        (&row(&t, 0)["total"], &row(&t, 0)["last"]),
        (&json!(5), &json!(T0))
    );
    uses(&t, FIRST, &hash, 6);
    assert_eq!(
        row(&t, 0)["used"]["count"],
        1,
        "a use to come is never seen"
    );
    // The uses of another decoy, or a file that does not read, are none of this one's.
    uses(&t, FIRST, &hash_of("b"), 9);
    assert_eq!(row(&t, 0)["used"], Value::Null);
    t.open().write(decoy::USED, "{").unwrap();
    assert_eq!(row(&t, 0)["used"], Value::Null);
}

#[test]
fn a_notice_of_the_decoy_before_puts_away_nothing_of_the_new_one() {
    let (old, new) = (hash_of("a"), hash_of("b"));
    let t = node(&both(&old));
    uses(&t, FIRST, &old, 7);
    let notice = row(&t, 0)["used"].clone();
    assert!(!old.contains(notice["generation"].as_str().unwrap()));
    decoy::set(
        &t.open(),
        &relays::load(&t.dir, T0).unwrap()[0],
        &new,
        "test",
        T0,
    )
    .unwrap();
    uses(&t, FIRST, &new, 1);
    let mut line = json!({"command": "decoy_seen", "through": notice["through"],
                          "generation": notice["generation"]});
    let said = ask(&t, &line);
    assert_eq!(said["ok"], true, "{said}");
    assert_eq!(said["relays"][0]["decoy"]["used"]["count"], 1);
    // An older page does not say which it means: told, and nothing is hidden.
    line.as_object_mut().unwrap().remove("generation");
    assert_eq!(ask(&t, &line)["error"], "remote.request_invalid");
    assert_eq!(row(&t, 0)["used"]["count"], 1);
    ask(&t, &seen_line(&t, 1));
    assert_eq!(row(&t, 0)["used"], Value::Null);
}

#[test]
fn the_same_decoy_set_again_after_its_relay_was_removed_is_another() {
    let hash = hash_of("a");
    let t = node(&both(&hash));
    uses(&t, FIRST, &hash, 7);
    let (late, id) = (seen_line(&t, 7), generation(&t));
    // The same settings sent again, with the hash or without, by either way, leave it.
    for line in [both(&hash), HOME_TOKEN.to_owned()] {
        relay_link::set(&t.open(), "wss://m.example.com", &line, "test", T0).unwrap();
        assert_eq!(generation(&t), id);
    }
    let mut give = json!({"command": "relay_decoy", "relay": FIRST, "decoy": hash});
    give["code"] = json!(app_code(&t.open(), T0));
    assert_eq!(ask(&t, &give)["ok"], true);
    assert_eq!(generation(&t), id);

    relays::remove(&t.open(), FIRST, "test", T0).unwrap();
    relay_link::set(&t.open(), "wss://m.example.com", &both(&hash), "test", T0).unwrap();
    assert_ne!(generation(&t), id);
    uses(&t, FIRST, &hash, 1);
    ask(&t, &late);
    assert_eq!(row(&t, 0)["used"]["count"], 1, "a new use, not seen yet");
}

#[test]
fn no_use_passes_for_seen_when_the_count_went_back() {
    let hash = hash_of("a");
    let t = node(&both(&hash));
    uses(&t, FIRST, &hash, 12);
    ask(&t, &seen_line(&t, 12));
    // An older count put back, or none, as after another decoy was used and this one set again.
    uses(&t, FIRST, &hash, 5);
    let next = |t: &TempStore| decoy::used(&t.dir, FIRST, &hash).unwrap().count + 1;
    assert_eq!(next(&t), 13);
    t.open().remove(decoy::USED).unwrap();
    assert_eq!(
        (row(&t, 0)["used"].clone(), &row(&t, 0)["total"]),
        (Value::Null, &json!(12))
    );
    assert_eq!(next(&t), 13);
    uses(&t, FIRST, &hash, 13);
    assert_eq!(row(&t, 0)["used"]["count"], 1);
}

#[test]
fn a_hash_that_goes_without_a_word_is_told() {
    let hash = hash_of("a");
    let t = node(&both(&hash));
    let relay = || relays::load(&t.dir, T0).unwrap().remove(0);
    decoy::note(&t.dir, &relay()).unwrap(); // as the service does
    assert_eq!(row(&t, 0)["lost"], Value::Null);

    // An older gateway, put back for a while, writes the file without what it does not know.
    let text = t.open().read(relay_link::FILE).unwrap().unwrap();
    let mut older: Value = serde_json::from_str(&text).unwrap();
    older.as_object_mut().unwrap().remove("decoy");
    t.open().write_json(relay_link::FILE, &older).unwrap();
    assert_eq!(row(&t, 0), json!({"lost": true}));

    let set = |url: &str, line: &str| relay_link::set(&t.open(), url, line, "test", T0).unwrap();
    set("wss://m.example.com", &both(&hash));
    assert_eq!(row(&t, 0)["lost"], Value::Null);
    set("wss://m.example.com", &format!("mbh1_{}", hash_of("new")));
    assert_eq!(row(&t, 0), json!({"lost": true}));
    decoy::note(&t.dir, &relay()).unwrap(); // one without a decoy leaves it
    assert_eq!(row(&t, 0), json!({"lost": true}));

    set("wss://m2.example.com", HOME_TOKEN);
    assert_eq!(row(&t, 0), Value::Null, "another relay");
    set("wss://m.example.com", HOME_TOKEN);
    relays::remove(&t.open(), FIRST, "test", T0).unwrap();
    set("wss://m.example.com", HOME_TOKEN);
    assert_eq!(row(&t, 0), Value::Null, "removed by the owner");
}
