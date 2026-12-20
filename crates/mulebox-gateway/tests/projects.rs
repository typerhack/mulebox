//! Which projects a device may use from away (projects.rs, M27.14): the owner sets the list at
//! home, adding needs a 2FA code and taking off none; from away one code adds a project, once.

mod common;

use common::{T0, TempStore, app_code, audit_events, device_key, pair, protected, wrong_code};
use mulebox_gateway::devices::{self, Devices};
use mulebox_gateway::{admin, projects, request};
use serde_json::{Value, json};

fn ask(store: &mulebox_gateway::store::Store, line: &Value, now: i64) -> Value {
    request::answer(store, &line.to_string(), now, &protected())
}

fn list_of(store: &mulebox_gateway::store::Store, name: &str) -> Vec<String> {
    let table: Devices = store.read_json(devices::FILE).unwrap().unwrap();
    table.live(name).unwrap().projects.clone()
}

#[test]
fn adding_a_project_at_home_needs_a_code_and_taking_one_off_none() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let read = ask(
        &store,
        &json!({"command": "projects", "name": "alice-laptop"}),
        T0,
    );
    assert_eq!(read["projects"], json!(["example-app"]), "{read}");
    let set =
        json!({"command": "projects", "name": "alice-laptop", "set": ["example-app", "shop"]});
    assert_eq!(ask(&store, &set, T0)["error"], "remote.code_needed");
    let wrong = json!({"command": "projects", "name": "alice-laptop",
                       "set": ["shop"], "code": wrong_code(&store, T0)});
    assert_eq!(ask(&store, &wrong, T0)["error"], "remote.code_wrong");
    assert_eq!(list_of(&store, "alice-laptop"), ["example-app"]);
    let code = app_code(&store, T0);
    let done = ask(
        &store,
        &json!({"command": "projects", "name": "alice-laptop",
                "set": ["shop", "example-app", "shop"], "code": code}),
        T0,
    );
    assert_eq!(done["projects"], json!(["example-app", "shop"]), "{done}");
    assert_eq!(done["added"], json!(["shop"]));
    let off = json!({"command": "projects", "name": "alice-laptop", "set": ["shop"]});
    assert_eq!(ask(&store, &off, T0 + 1)["projects"], json!(["shop"]));
    assert_eq!(list_of(&store, "alice-laptop"), ["shop"]);
    assert_eq!(
        audit_events(&store)
            .iter()
            .filter(|e| *e == "projects_set")
            .count(),
        2
    );
    let nobody = json!({"command": "projects", "name": "bob", "set": []});
    assert_eq!(ask(&store, &nobody, T0)["error"], "remote.not_paired");
    let bad = json!({"command": "projects", "name": "alice-laptop", "set": ["a\nb"]});
    assert_eq!(ask(&store, &bad, T0)["error"], "remote.device_invalid");
}

#[test]
fn from_away_one_code_adds_a_project_and_it_never_asks_again() {
    let t = TempStore::new();
    let store = t.open();
    let paired = pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let fp = paired["fingerprint"].as_str().unwrap();
    let s = protected();
    let on = projects::add_from_away(&store, fp, "example-app", None, T0, &s).unwrap();
    assert_eq!(on, ["example-app"], "a project on the list asks nothing");
    let none = projects::add_from_away(&store, fp, "vacation", None, T0, &s).unwrap_err();
    assert_eq!(none.code(), "remote.code_needed");
    assert!(none.to_string().contains("vacation"), "{none}");
    let wrong = wrong_code(&store, T0);
    let refused = projects::add_from_away(&store, fp, "vacation", Some(&wrong), T0, &s);
    assert_eq!(refused.unwrap_err().code(), "remote.code_wrong");
    let code = app_code(&store, T0);
    let added = projects::add_from_away(&store, fp, "vacation", Some(&code), T0, &s).unwrap();
    assert_eq!(added, ["example-app", "vacation"]);
    let again = projects::add_from_away(&store, fp, "vacation", None, T0 + 5, &s).unwrap();
    assert_eq!(again, added);
    assert!(audit_events(&store).contains(&"project_added".to_owned()));
    admin::revoke(&store, "alice-laptop", "test", T0 + 6).unwrap();
    let gone = projects::add_from_away(&store, fp, "other", Some("123456"), T0 + 7, &s);
    assert_eq!(gone.unwrap_err().code(), "remote.not_paired");
}

#[test]
fn compose_from_away_is_given_with_a_code_and_taken_back_with_none() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let read = ask(
        &store,
        &json!({"command": "projects", "name": "alice-laptop"}),
        T0,
    );
    assert_eq!(read["compose"], json!([]), "off until given: {read}");
    let on = json!({"command": "projects", "name": "alice-laptop", "compose": ["example-app"]});
    assert_eq!(ask(&store, &on, T0)["error"], "remote.code_needed");
    let code = app_code(&store, T0);
    let given = json!({"command": "projects", "name": "alice-laptop",
                       "compose": ["example-app"], "code": code});
    assert_eq!(ask(&store, &given, T0)["compose"], json!(["example-app"]));
    let off = json!({"command": "projects", "name": "alice-laptop", "compose": []});
    assert_eq!(ask(&store, &off, T0 + 1)["compose"], json!([]));
    let both = json!({"command": "projects", "name": "alice-laptop", "set": [], "compose": []});
    assert_eq!(ask(&store, &both, T0)["error"], "remote.request_invalid");
    assert_eq!(
        audit_events(&store)
            .iter()
            .filter(|e| *e == "compose_set")
            .count(),
        2
    );
    assert_eq!(
        list_of(&store, "alice-laptop"),
        ["example-app"],
        "the projects stay"
    );
}

#[test]
fn a_project_taken_off_loses_its_compose_permission() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let code = app_code(&store, T0);
    let given = json!({"command": "projects", "name": "alice-laptop",
                       "compose": ["example-app"], "code": code});
    assert_eq!(ask(&store, &given, T0)["compose"], json!(["example-app"]));
    let off = json!({"command": "projects", "name": "alice-laptop", "set": []});
    assert_eq!(ask(&store, &off, T0 + 1)["projects"], json!([]));
    let read = ask(
        &store,
        &json!({"command": "projects", "name": "alice-laptop"}),
        T0 + 2,
    );
    assert_eq!(read["compose"], json!([]), "{read}");
}
