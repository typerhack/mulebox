//! `init`: the trust root and the owner's 2FA secret, made in the one-time sudo step and kept once
//! a first code came back; in the gateway's own store a pairing never makes a secret.

use mulebox_gateway::pairing::{self, Finish};
use mulebox_gateway::setup::{self, Owner};
use mulebox_gateway::{Now, admin, totp};

mod common;
use common::{T0, TempStore, app_code, audit_events, begin_ask, device_key, protected};

/// The codes a person types, given the secret they read off the screen.
type Typing = Box<dyn FnMut(&str) -> Option<String>>;

/// A person at the terminal: reads the secret off the screen, as the app scans it, and types
/// the codes `typed` gives for it.
struct Person {
    shown: Vec<String>,
    typed: Typing,
}

impl Person {
    fn new(typed: impl FnMut(&str) -> Option<String> + 'static) -> Self {
        Self {
            shown: Vec::new(),
            typed: Box::new(typed),
        }
    }

    fn secret(&self) -> String {
        let line = self.shown.iter().find(|l| l.contains("secret into it:"));
        line.unwrap().rsplit(' ').next().unwrap().to_owned()
    }
}

impl Owner for Person {
    fn show(&mut self, text: &str) {
        self.shown.push(text.to_owned());
    }

    fn code(&mut self) -> Option<String> {
        let secret = self.secret();
        (self.typed)(&secret)
    }
}

fn code_for(secret: &str, now: Now) -> String {
    totp::code_at(&totp::from_base32(secret).unwrap(), totp::step_of(now))
}

fn right_code() -> Person {
    Person::new(|secret| Some(code_for(secret, T0)))
}

fn at_t0() -> Now {
    T0
}

#[test]
fn init_shows_the_qr_code_and_keeps_the_secret_once_a_code_came_back() {
    let temp = TempStore::new();
    let mut person = right_code();
    let done = setup::init(&temp.dir, "build-1", &mut person, &at_t0).unwrap();
    assert_eq!(done["made"], true);
    assert!(
        person.shown.iter().any(|l| l.lines().count() > 10),
        "a QR code"
    );
    let store = temp.open();
    assert_eq!(app_code(&store, T0), code_for(&person.secret(), T0));
    assert_eq!(audit_events(&store), ["root_made", "two_factor_set"]);
    let listed = admin::list(&store, T0, &protected()).unwrap();
    assert_eq!(listed["two_factor"], "set");
    assert_eq!(listed["gateway_pin"], done["gateway_pin"]);
}

#[test]
fn wrong_codes_keep_no_secret() {
    let temp = TempStore::new();
    let mut tries = 0;
    let mut person = Person::new(move |secret| {
        tries += 1;
        let right: u32 = code_for(secret, T0).parse().unwrap();
        Some(format!("{:06}", (right + 500_000 + tries) % 1_000_000))
    });
    let err = setup::init(&temp.dir, "build-1", &mut person, &at_t0).unwrap_err();
    assert_eq!(err.code(), "remote.code_wrong");
    assert_eq!(
        person
            .shown
            .iter()
            .filter(|l| l.contains("more tries"))
            .count(),
        2
    );
    let store = temp.open();
    assert!(store.read("two_factor.json").unwrap().is_none());
    assert!(
        store.read("authority.json").unwrap().is_some(),
        "the root stays"
    );
}

#[test]
fn no_code_keeps_no_secret() {
    let temp = TempStore::new();
    let mut person = Person::new(|_| None);
    let err = setup::init(&temp.dir, "build-1", &mut person, &at_t0).unwrap_err();
    assert_eq!(err.code(), "remote.code_needed");
    assert!(temp.open().read("two_factor.json").unwrap().is_none());
}

#[test]
fn a_second_init_changes_nothing() {
    let temp = TempStore::new();
    setup::init(&temp.dir, "build-1", &mut right_code(), &at_t0).unwrap();
    let before = temp.open().read("two_factor.json").unwrap();
    let mut again = Person::new(|_| panic!("no code is asked"));
    let done = setup::init(&temp.dir, "build-1", &mut again, &at_t0).unwrap();
    assert_eq!(done["made"], false);
    assert!(again.shown.is_empty(), "no secret is shown again");
    assert_eq!(temp.open().read("two_factor.json").unwrap(), before);
}

#[test]
fn the_gateways_own_store_never_makes_a_secret_at_pairing() {
    let temp = TempStore::new();
    let store = temp.open();
    let ask = begin_ask("alice-laptop", &device_key(), true);
    let err = pairing::begin(&store, ask, "test", T0, &protected()).unwrap_err();
    assert_eq!(err.code(), "remote.two_factor_unset");
    assert!(store.read("two_factor.json").unwrap().is_none());
    assert!(store.read("authority.json").unwrap().is_none());
}

#[test]
fn after_init_a_pairing_asks_a_code_of_the_same_app() {
    let temp = TempStore::new();
    let mut person = right_code();
    setup::init(&temp.dir, "build-1", &mut person, &at_t0).unwrap();
    let store = temp.open();
    let s = protected();
    let key = device_key();
    let begun = pairing::begin(
        &store,
        begin_ask("alice-laptop", &key, true),
        "test",
        T0,
        &s,
    );
    let begun = begun.unwrap();
    assert_eq!(begun["needs"], "code");
    assert!(begun.get("secret").is_none() && begun.get("otpauth").is_none());
    let finish = |code: String| Finish {
        pairing: begun["pairing"].as_str().unwrap().into(),
        code,
    };
    // The code init took is used: it does not pair.
    let used = pairing::finish(
        &store,
        &finish(code_for(&person.secret(), T0)),
        "test",
        T0,
        &s,
    );
    assert_eq!(used.unwrap_err().code(), "remote.code_wrong");
    let later = T0 + 60;
    let done = pairing::finish(&store, &finish(app_code(&store, later)), "test", later, &s);
    assert_eq!(done.unwrap()["device"], "alice-laptop");
}

#[test]
fn after_a_reset_only_init_makes_the_next_secret() {
    let temp = TempStore::new();
    setup::init(&temp.dir, "build-1", &mut right_code(), &at_t0).unwrap();
    admin::reset_2fa(&temp.open(), "test", T0 + 30).unwrap();
    let store = temp.open();
    let ask = begin_ask("alice-laptop", &device_key(), true);
    let err = pairing::begin(&store, ask, "test", T0 + 60, &protected()).unwrap_err();
    assert_eq!(err.code(), "remote.two_factor_unset");
    drop(store);
    let later = || T0 + 90;
    let mut person = Person::new(move |secret| Some(code_for(secret, T0 + 90)));
    assert_eq!(
        setup::init(&temp.dir, "build-1", &mut person, &later).unwrap()["made"],
        true
    );
}
