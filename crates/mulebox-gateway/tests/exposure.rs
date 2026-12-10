//! What raises exposure needs the owner's 2FA code; what lowers it does not (exposure.rs). The
//! node's user, jobs included, may send any request through the sudo rule, so this is what keeps a
//! job from turning away mode on or raising a limit.

mod common;

use common::{T0, TempStore, app_code, audit_events, device_key, pair, protected, wrong_code};
use mulebox_gateway::{away, limits, request};
use serde_json::{Value, json};

fn ask(store: &mulebox_gateway::store::Store, line: &Value, now: i64) -> Value {
    request::answer(store, &line.to_string(), now, &protected())
}

#[test]
fn away_on_with_no_2fa_set_up_is_refused() {
    let t = TempStore::new();
    let store = t.open();
    let refused = ask(&store, &json!({"command": "away_on", "code": "123456"}), T0);
    assert_eq!(refused["error"], "remote.two_factor_unset");
    assert_eq!(away::status(&store, T0).unwrap()["away"], false);
}

#[test]
fn away_on_needs_a_right_fresh_code() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let none = ask(&store, &json!({"command": "away_on", "by": "a job"}), T0);
    assert_eq!(none["error"], "remote.code_needed");
    let blank = ask(&store, &json!({"command": "away_on", "code": " "}), T0);
    assert_eq!(blank["error"], "remote.code_needed");
    let wrong = ask(
        &store,
        &json!({"command": "away_on", "code": wrong_code(&store, T0)}),
        T0,
    );
    assert_eq!(wrong["error"], "remote.code_wrong");
    assert_eq!(away::status(&store, T0).unwrap()["away"], false);
    let code = app_code(&store, T0);
    let on = ask(&store, &json!({"command": "away_on", "code": code}), T0);
    assert_eq!(on["away"], true, "{on}");
    let again = ask(&store, &json!({"command": "away_on", "code": code}), T0 + 1);
    assert_eq!(again["error"], "remote.code_wrong", "a code works once");
    assert!(audit_events(&store).contains(&"code_wrong".to_owned()));
}

#[test]
fn a_wrong_length_does_not_use_the_code_up() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let code = app_code(&store, T0);
    let bad = json!({"command": "away_on", "seconds": 0, "code": code});
    assert_eq!(ask(&store, &bad, T0)["error"], "remote.request_invalid");
    let good = json!({"command": "away_on", "seconds": 600, "code": code});
    assert_eq!(ask(&store, &good, T0)["away"], true);
}

#[test]
fn wrong_codes_lock_out_with_pairings_count() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    for _ in 0..4 {
        let wrong = json!({"command": "away_on", "code": wrong_code(&store, T0)});
        assert_eq!(ask(&store, &wrong, T0)["error"], "remote.code_wrong");
    }
    let fifth = json!({"command": "away_on", "code": wrong_code(&store, T0)});
    assert_eq!(ask(&store, &fifth, T0)["error"], "remote.code_locked");
    let right = json!({"command": "away_on", "code": app_code(&store, T0 + 30)});
    assert_eq!(ask(&store, &right, T0 + 30)["error"], "remote.code_locked");
    assert_eq!(away::status(&store, T0 + 30).unwrap()["away"], false);
}

#[test]
fn what_lowers_exposure_needs_no_code() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let on = json!({"command": "away_on", "code": app_code(&store, T0)});
    assert_eq!(ask(&store, &on, T0)["away"], true);
    for line in [
        json!({"command": "away_status"}),
        json!({"command": "limits"}),
        json!({"command": "list"}),
        json!({"command": "limits", "set": {"uploads": 1, "watches": 2}}),
        json!({"command": "limits", "set": {"uploads": 1}}),
        json!({"command": "relay_forget"}),
        json!({"command": "revoke", "name": "alice-laptop"}),
        json!({"command": "away_off"}),
    ] {
        let reply = ask(&store, &line, T0 + 1);
        assert_eq!(reply["ok"], true, "{line}: {reply}");
    }
    assert_eq!(away::status(&store, T0 + 1).unwrap()["away"], false);
    assert_eq!(limits::load(&store).unwrap().uploads, 1);
}

#[test]
fn raising_any_limit_needs_a_code() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    // One lower and one higher is still a raise.
    let mixed = json!({"command": "limits", "set": {"uploads": 1, "queued_jobs": 100}});
    assert_eq!(ask(&store, &mixed, T0)["error"], "remote.code_needed");
    assert_eq!(limits::load(&store).unwrap(), limits::Limits::default());
    let with_code = json!({
        "command": "limits",
        "set": {"uploads": 1, "queued_jobs": 100},
        "code": app_code(&store, T0),
    });
    let set = ask(&store, &with_code, T0);
    assert_eq!(set["limits"]["queued_jobs"], 100, "{set}");
    // Setting the same values again raises nothing.
    let same = json!({"command": "limits", "set": {"queued_jobs": 100}});
    assert_eq!(ask(&store, &same, T0 + 1)["ok"], true);
}

#[test]
fn a_confirmation_takes_one_right_code_and_is_recorded() {
    let t = TempStore::new();
    let store = t.open();
    let unset = json!({"command": "confirm", "what": "boosting job j-1", "code": "123456"});
    assert_eq!(ask(&store, &unset, T0)["error"], "remote.two_factor_unset");
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let none = json!({"command": "confirm", "what": "boosting job j-1"});
    assert_eq!(ask(&store, &none, T0)["error"], "remote.code_needed");
    let code = app_code(&store, T0);
    let nameless = json!({"command": "confirm", "what": " ", "code": code});
    assert_eq!(
        ask(&store, &nameless, T0)["error"],
        "remote.request_invalid"
    );
    let good = json!({"command": "confirm", "by": "lan-device alice-laptop",
                      "what": "boosting job j-1", "code": code});
    let done = ask(&store, &good, T0);
    assert_eq!(done["confirmed"], "boosting job j-1", "{done}");
    assert_eq!(
        ask(&store, &good, T0 + 1)["error"],
        "remote.code_wrong",
        "a code works once"
    );
    assert!(audit_events(&store).contains(&"confirmed".to_owned()));
}

#[test]
fn wrong_confirmations_lock_only_that_askers_confirmations() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    for _ in 0..5 {
        let wrong = json!({"command": "confirm", "what": "boost", "asker": "device a",
                           "code": wrong_code(&store, T0)});
        let said = ask(&store, &wrong, T0)["error"].clone();
        assert!(
            said == "remote.code_wrong" || said == "remote.code_locked",
            "{said}"
        );
    }
    let locked = json!({"command": "confirm", "what": "boost", "asker": "device a",
                        "code": app_code(&store, T0 + 30)});
    assert_eq!(ask(&store, &locked, T0 + 30)["error"], "remote.code_locked");
    let other = json!({"command": "confirm", "what": "boost", "asker": "device b",
                       "code": app_code(&store, T0 + 60)});
    assert_eq!(
        ask(&store, &other, T0 + 60)["confirmed"],
        "boost",
        "another device is not locked"
    );
    let away = json!({"command": "away_on", "code": app_code(&store, T0 + 90)});
    assert_eq!(
        ask(&store, &away, T0 + 90)["away"],
        true,
        "pairing's count is untouched"
    );
}

#[test]
fn a_code_taken_by_a_confirmation_works_for_nothing_else() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let code = app_code(&store, T0);
    let used = json!({"command": "confirm", "what": "boost", "code": code});
    assert_eq!(ask(&store, &used, T0)["confirmed"], "boost");
    let again = json!({"command": "away_on", "code": code});
    assert_eq!(ask(&store, &again, T0 + 1)["error"], "remote.code_wrong");
}
