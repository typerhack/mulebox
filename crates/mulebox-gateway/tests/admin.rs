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
