//! 2FA set up on the page: only the one-time key of the sudo step opens it.

use mulebox_gateway::enroll::{self, Begin, Finish, MINUTES, TRIES};
use mulebox_gateway::store::Store;
use mulebox_gateway::{Error, admin, totp};
use serde_json::Value;

mod common;
use common::{T0, TempStore, app_code, audit_events, protected};

const PAGE: &str = "the owner on the dashboard";

fn begin(store: &Store, key: &str) -> Result<Value, Error> {
    enroll::begin(store, &Begin { key: key.into() }, PAGE, T0)
}

fn finish(store: &Store, key: &str, code: &str) -> Result<Value, Error> {
    let ask = Finish {
        key: key.into(),
        code: code.into(),
    };
    enroll::finish(store, &ask, PAGE, T0)
}

fn code_for(shown: &Value) -> String {
    let secret = totp::from_base32(shown["secret"].as_str().unwrap()).unwrap();
    totp::code_at(&secret, totp::step_of(T0))
}

#[test]
fn the_key_shows_a_secret_which_its_first_code_puts_in_force() {
    let temp = TempStore::new();
    let store = temp.open();
    let key = enroll::offer(&store, "build-1", T0).unwrap().unwrap();
    assert_eq!(key.len(), 19, "four groups of four");
    let shown = begin(&store, &key.to_lowercase().replace('-', " ")).unwrap();
    let rows = shown["qr"].as_array().unwrap();
    assert!(rows.len() > 20 && rows.iter().all(|r| r.as_str().unwrap().len() == rows.len()));
    assert_eq!(
        begin(&store, &key).unwrap()["secret"],
        shown["secret"],
        "a page loaded again shows the same one"
    );
    assert_eq!(
        admin::list(&store, T0, &protected()).unwrap()["two_factor"],
        "none"
    );
    assert_eq!(
        finish(&store, &key, "000000").unwrap_err().code(),
        "remote.code_wrong"
    );
    finish(&store, &key, &code_for(&shown)).unwrap();
    let listed = admin::list(&store, T0, &protected()).unwrap();
    assert_eq!(listed["two_factor"], "set");
    assert_eq!(listed["two_factor_since"], T0);
    assert_eq!(app_code(&store, T0), code_for(&shown));
    assert_eq!(
        audit_events(&store),
        ["root_made", "two_factor_offered", "two_factor_set"]
    );
    assert_eq!(
        begin(&store, &key).unwrap_err().code(),
        "remote.two_factor_set",
        "used up"
    );
    assert!(enroll::offer(&store, "build-1", T0).unwrap().is_none());
}

#[test]
fn without_the_key_nothing_is_shown_and_wrong_ones_end_it() {
    let temp = TempStore::new();
    let store = temp.open();
    assert_eq!(
        begin(&store, "").unwrap_err().code(),
        "remote.setup_key_expired",
        "none was made"
    );
    let key = enroll::offer(&store, "build-1", T0).unwrap().unwrap();
    for _ in 1..TRIES {
        assert_eq!(
            begin(&store, "AAAA").unwrap_err().code(),
            "remote.setup_key_wrong"
        );
    }
    assert_eq!(
        begin(&store, "").unwrap_err().code(),
        "remote.setup_key_expired"
    );
    assert_eq!(
        begin(&store, &key).unwrap_err().code(),
        "remote.setup_key_expired",
        "the right one came too late"
    );
}

#[test]
fn a_key_runs_out_and_a_new_one_replaces_it() {
    let temp = TempStore::new();
    let store = temp.open();
    let first = enroll::offer(&store, "build-1", T0).unwrap().unwrap();
    let second = enroll::offer(&store, "build-1", T0).unwrap().unwrap();
    assert_eq!(
        begin(&store, &first).unwrap_err().code(),
        "remote.setup_key_wrong"
    );
    let late = enroll::begin(&store, &Begin { key: second }, PAGE, T0 + MINUTES * 60);
    assert_eq!(late.unwrap_err().code(), "remote.setup_key_expired");
}

#[test]
fn the_store_never_holds_the_key_itself() {
    let temp = TempStore::new();
    let store = temp.open();
    let key = enroll::offer(&store, "build-1", T0).unwrap().unwrap();
    let kept = store.read(enroll::FILE).unwrap().unwrap();
    assert!(!kept.contains(&key.replace('-', "")) && !kept.contains(&key));
}

#[test]
fn a_reset_ends_a_key_and_the_secret_it_showed() {
    let temp = TempStore::new();
    let store = temp.open();
    let key = enroll::offer(&store, "build-1", T0).unwrap().unwrap();
    let shown = begin(&store, &key).unwrap();
    admin::reset_2fa(&store, "the owner", T0).unwrap();
    assert_eq!(
        finish(&store, &key, &code_for(&shown)).unwrap_err().code(),
        "remote.setup_key_expired"
    );
}
