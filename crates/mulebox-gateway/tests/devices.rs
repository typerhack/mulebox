//! A device's trust: 30 days unused or 90 days in all, revocation, and what the gateway admits.

use mulebox_gateway::devices::{Device, Devices, Role, State, valid_name};
use mulebox_gateway::{DAY, Error};

mod common;
use common::{T0, settings};

fn device(name: &str, fingerprint: &str, paired_at: i64) -> Device {
    Device {
        name: name.into(),
        role: Role::Device,
        fingerprint: fingerprint.into(),
        algorithm: "ed25519".into(),
        projects: vec![],
        paired_at,
        last_used: paired_at,
        cert_until: paired_at + 90 * DAY,
        revoked_at: None,
        revoked_why: None,
        relay_hash: None,
        relays: None,
        relay_hashes: std::collections::BTreeMap::new(),
        compose: Vec::new(),
        public_key: None,
    }
}

fn code_of(result: Result<&Device, Error>) -> &'static str {
    match result {
        Ok(_) => "ok",
        Err(e) => e.code(),
    }
}

#[test]
fn trust_ends_thirty_days_unused() {
    let s = settings();
    let mut table = Devices::default();
    table.add(device("alice-laptop", "sha256:aa", T0), T0);
    let last_moment = T0 + 30 * DAY - 1;
    assert_eq!(code_of(table.admit("sha256:aa", last_moment, &s)), "ok");
    // Used then, so 30 days count from there.
    assert_eq!(
        code_of(table.admit("sha256:aa", last_moment + 30 * DAY - 1, &s)),
        "ok"
    );
    let unused = last_moment + 60 * DAY;
    assert_eq!(
        code_of(table.admit("sha256:aa", unused, &s)),
        "remote.trust_expired"
    );
}

#[test]
fn trust_ends_ninety_days_after_pairing_however_much_it_is_used() {
    let s = settings();
    let mut table = Devices::default();
    table.add(device("alice-laptop", "sha256:aa", T0), T0);
    let mut now = T0;
    while now < T0 + 90 * DAY - DAY {
        now += 20 * DAY;
        now = now.min(T0 + 90 * DAY - 1);
        assert_eq!(code_of(table.admit("sha256:aa", now, &s)), "ok", "{now}");
    }
    let d = table.live("alice-laptop").unwrap();
    assert_eq!(d.trust_ends(&s), T0 + 90 * DAY);
    assert_eq!(d.state(T0 + 90 * DAY, &s), State::Expired);
    assert_eq!(
        code_of(table.admit("sha256:aa", T0 + 90 * DAY, &s)),
        "remote.trust_expired"
    );
}

#[test]
fn a_revoked_or_unknown_key_is_refused() {
    let s = settings();
    let mut table = Devices::default();
    table.add(device("alice-laptop", "sha256:aa", T0), T0);
    assert!(table.revoke("alice-laptop", T0 + 1, "lost").is_some());
    assert_eq!(
        code_of(table.admit("sha256:aa", T0 + 2, &s)),
        "remote.revoked"
    );
    assert_eq!(
        code_of(table.admit("sha256:bb", T0 + 2, &s)),
        "remote.not_paired"
    );
    assert!(table.revoke("alice-laptop", T0 + 3, "again").is_none());
}

#[test]
fn pairing_again_replaces_the_old_key() {
    let s = settings();
    let mut table = Devices::default();
    table.add(device("alice-laptop", "sha256:aa", T0), T0);
    table.add(device("alice-laptop", "sha256:bb", T0 + DAY), T0 + DAY);
    assert_eq!(
        code_of(table.admit("sha256:aa", T0 + DAY, &s)),
        "remote.revoked"
    );
    assert_eq!(code_of(table.admit("sha256:bb", T0 + DAY, &s)), "ok");
    assert_eq!(
        table.devices.len(),
        2,
        "the old one stays, revoked, for its jobs' names"
    );
}

#[test]
fn names_are_device_key_names() {
    for name in ["alice-laptop", "build-1", "a.b_c"] {
        assert!(valid_name(name), "{name}");
    }
    for name in ["", "-x", ".x", "a b", "a/b", &"x".repeat(64)] {
        assert!(!valid_name(name), "{name}");
    }
}
