//! The table as the owner sees and changes it, the store's own checks, and requests by command.

use std::os::unix::fs::PermissionsExt;

use mulebox_gateway::admin;
use mulebox_gateway::pairing;
use mulebox_gateway::store::Store;
use mulebox_gateway::{Error, request};

mod common;
use common::{T0, TempStore, audit_events, begin_ask, device_key, pair, settings};

fn code_of<T>(result: Result<T, Error>) -> &'static str {
    match result {
        Ok(_) => "ok",
        Err(e) => e.code(),
    }
}

#[test]
fn revoking_needs_no_code_and_is_recorded() {
    let temp = TempStore::new();
    let store = temp.open();
    let key = device_key();
    pair(&store, "alice-laptop", &key, T0);
    admin::revoke(&store, "alice-laptop", "test", T0 + 60).unwrap();
    assert_eq!(
        code_of(admin::revoke(&store, "alice-laptop", "test", T0 + 61)),
        "remote.not_paired"
    );
    let listed = admin::list(&store, T0 + 61, &settings()).unwrap();
    assert_eq!(listed["devices"][0]["state"], "revoked");
    assert_eq!(listed["devices"][0]["compose"], serde_json::json!([]));
    assert_eq!(audit_events(&store).last().unwrap(), "revoked");
}

#[test]
fn after_a_2fa_reset_the_next_pairing_sets_it_up_again() {
    let temp = TempStore::new();
    let store = temp.open();
    pair(&store, "alice-laptop", &device_key(), T0);
    admin::reset_2fa(&store, "test", T0 + 60).unwrap();
    let begun = pairing::begin(
        &store,
        begin_ask("alice-laptop", &device_key(), true),
        "test",
        T0 + 90,
        &settings(),
    )
    .unwrap();
    assert_eq!(begun["needs"], "setup");
    assert_eq!(
        admin::list(&store, T0 + 90, &settings()).unwrap()["two_factor"],
        "waiting"
    );
}

#[test]
fn a_store_open_to_others_is_refused() {
    let temp = TempStore::new();
    drop(temp.open());
    std::fs::set_permissions(&temp.dir, std::fs::Permissions::from_mode(0o750)).unwrap();
    assert!(matches!(Store::open(&temp.dir), Err(Error::Store(_))));
}

#[test]
fn requests_go_by_their_command() {
    let temp = TempStore::new();
    let store = temp.open();
    let reply = request::answer(&store, r#"{"command": "list"}"#, T0, &settings());
    assert_eq!(reply["ok"], true);
    assert_eq!(reply["two_factor"], "none");
    for line in [
        "not json",
        r#"{"command": "reset_2fa"}"#,
        r#"{"command": "revoke"}"#,
    ] {
        let reply = request::answer(&store, line, T0, &settings());
        assert_eq!(reply["ok"], false, "{line}");
        assert_eq!(reply["error"], "remote.request_invalid", "{line}");
    }
}

#[test]
fn the_audit_request_gives_both_logs_newest_first_in_pages() {
    let temp = TempStore::new();
    let store = temp.open();
    pair(&store, "alice-laptop", &device_key(), T0);
    admin::revoke(
        &store,
        "alice-laptop",
        "the owner on the dashboard",
        T0 + 60,
    )
    .unwrap();
    let requests = store.path("requests.jsonl");
    std::fs::write(
        &requests,
        format!(
            "{}\nnot json\n{}\n",
            r#"{"at":1796558430,"event":"session_open","device":"alice-laptop"}"#,
            r#"{"at":1796558440,"event":"request","device":"alice-laptop","op":"submit","outcome":"refused","error":"remote.not_allowed"}"#
        ),
    )
    .unwrap();
    let line = r#"{"command":"audit","limit":2}"#;
    let reply = request::answer(&store, line, T0 + 61, &settings());
    assert_eq!(reply["ok"], true);
    let entries = reply["entries"].as_array().unwrap();
    assert_eq!(entries.len(), 2);
    assert_eq!(entries[0]["event"], "revoked");
    assert_eq!(entries[0]["log"], "pairing");
    assert_eq!(entries[0]["by"], "the owner on the dashboard");
    assert_eq!(entries[1]["event"], "request");
    assert_eq!(entries[1]["log"], "requests");
    assert_eq!(reply["more"], true);
    let older = format!(r#"{{"command":"audit","before":{}}}"#, T0 + 40);
    let reply = request::answer(&store, &older, T0 + 61, &settings());
    let events: Vec<_> = reply["entries"]
        .as_array()
        .unwrap()
        .iter()
        .map(|e| e["event"].as_str().unwrap().to_owned())
        .collect();
    assert!(events.contains(&"session_open".to_owned()));
    assert!(!events.contains(&"revoked".to_owned()));
    assert_eq!(reply["more"], false);
    let text = serde_json::to_string(&reply).unwrap();
    assert!(!text.contains("secret"));
}

#[test]
fn the_audit_request_with_no_logs_is_empty() {
    let temp = TempStore::new();
    let store = temp.open();
    let reply = request::answer(&store, r#"{"command":"audit"}"#, T0, &settings());
    assert_eq!(reply["entries"], serde_json::json!([]));
    assert_eq!(reply["more"], false);
}

#[test]
fn an_audit_page_never_splits_one_second() {
    let temp = TempStore::new();
    let store = temp.open();
    let line = |at: i64| format!(r#"{{"at":{at},"event":"request","device":"alice-laptop"}}"#);
    let text = [line(30), line(20), line(20), line(10)].join("\n");
    std::fs::write(store.path("requests.jsonl"), text).unwrap();
    let ask = |body: &str| request::answer(&store, body, T0, &settings());
    let first = ask(r#"{"command":"audit","limit":2}"#);
    assert_eq!(first["entries"].as_array().unwrap().len(), 1, "{first}");
    assert_eq!(first["more"], true);
    let second = ask(r#"{"command":"audit","limit":1,"before":30}"#);
    assert_eq!(second["entries"].as_array().unwrap().len(), 2, "{second}");
    assert_eq!(second["more"], true);
    let last = ask(r#"{"command":"audit","limit":5,"before":20}"#);
    assert_eq!(last["entries"].as_array().unwrap().len(), 1);
    assert_eq!(last["more"], false);
}
