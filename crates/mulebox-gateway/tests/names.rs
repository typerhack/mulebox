//! A project's name given to a device passes the rule of `.mulebox.yml` at every door (pairing.rs,
//! `new_name`), as the owner allows what they read; a name on a list from before goes on working.

mod common;

use common::{T0, TempStore, app_code, device_key, open_for, pair, protected};
use mulebox_gateway::devices::{self, Device, Devices};
use mulebox_gateway::relays::FIRST;
use mulebox_gateway::store::Store;
use mulebox_gateway::{Error, Now, projects, remote_page, request};
use serde_json::{Value, json};

/// A space, a mark that turns the text around, a Cyrillic letter that looks Latin, and more.
const ODD: [&str; 7] = [
    "example app",
    "example-app\u{202e}ppa",
    "ex\u{0430}mple-app",
    "example-app ",
    "-example",
    "alice/example-app",
    "",
];

fn paired(t: &TempStore) -> (Store, Device) {
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 600);
    open_for(&store, 86_400, T0 - 200);
    let device = row(&store);
    (store, device)
}

fn row(store: &Store) -> Device {
    let table: Devices = store.read_json(devices::FILE).unwrap().unwrap();
    table.live("alice-laptop").unwrap().clone()
}

fn put(store: &Store, change: impl FnOnce(&mut Device)) {
    let mut table: Devices = store.read_json(devices::FILE).unwrap().unwrap();
    change(table.live_mut("alice-laptop").unwrap());
    store.write_json(devices::FILE, &table).unwrap();
}

fn send(store: &Store, device: &Device, body: &Value, now: Now) -> Result<bool, Error> {
    let change = remote_page::screen(body)?;
    remote_page::change(store, device, FIRST, &change, now, &protected())
}

fn code_of(refused: Error) -> String {
    match refused {
        Error::Refused { code, .. } => code.to_string(),
        other => panic!("{other:?}"),
    }
}

#[test]
fn no_door_gives_a_name_that_no_project_can_have() {
    let t = TempStore::new();
    let (store, device) = paired(&t);
    let code = app_code(&store, T0);
    for odd in ODD {
        let add = json!({"change": "project_add", "project": odd, "code": code});
        let refused = send(&store, &device, &add, T0).unwrap_err();
        assert_eq!(code_of(refused), "remote.device_invalid", "{odd:?}");
        let key = device.fingerprint.as_str();
        for given in [None, Some(code.as_str())] {
            // a submit, before it has a code and with its `project_code`
            let refused =
                projects::add_from_away(&store, key, odd, given, T0, &protected()).unwrap_err();
            assert_eq!(code_of(refused), "remote.device_invalid", "{odd:?}");
        }
        let allow = json!({"command": "allow", "fingerprint": key, "kind": "project",
                           "project": odd, "code": code});
        let said = request::answer(&store, &allow.to_string(), T0, &protected());
        assert_eq!(said["error"], "remote.device_invalid", "{odd:?}");
    }
    assert_eq!(row(&store).projects, ["example-app"]);
    // None of them used the code up.
    let add = json!({"change": "project_add", "project": "Shop_2.0-b", "code": code});
    assert!(send(&store, &device, &add, T0).unwrap());
}

#[test]
fn a_name_on_the_list_from_before_works_and_is_taken_off_but_gets_nothing_new() {
    let t = TempStore::new();
    let (store, device) = paired(&t);
    let (used, idle) = ("my app", "old app");
    put(&store, |d| {
        d.projects = vec!["example-app".into(), used.into(), idle.into()];
        d.compose = vec![used.into()];
    });
    let (key, code) = (device.fingerprint.as_str(), app_code(&store, T0));
    // A submit of it goes on, with no code.
    let list = projects::add_from_away(&store, key, used, None, T0, &protected()).unwrap();
    assert_eq!(list.len(), 3);
    // Compose for a name like it would be new, here and at home.
    let on = json!({"change": "compose_on", "project": idle, "code": code});
    let refused = send(&store, &device, &on, T0).unwrap_err();
    assert_eq!(code_of(refused), "remote.device_invalid");
    let allow = json!({"command": "allow", "fingerprint": key, "kind": "compose",
                       "project": idle, "code": code});
    let said = request::answer(&store, &allow.to_string(), T0, &protected());
    assert_eq!(said["error"], "remote.device_invalid");
    // Another project is added beside them, and they are taken off, away and at home.
    let add = json!({"change": "project_add", "project": "shop", "code": code});
    assert!(send(&store, &device, &add, T0).unwrap());
    let off = json!({"change": "compose_off", "project": used});
    assert!(send(&store, &device, &off, T0).unwrap());
    let off = json!({"change": "project_off", "project": used});
    assert!(send(&store, &device, &off, T0).unwrap());
    let take = json!({"command": "take", "fingerprint": key, "kind": "project", "project": idle});
    let said = request::answer(&store, &take.to_string(), T0, &protected());
    assert_eq!(said["changed"], true, "{said}");
    assert_eq!(row(&store).projects, ["example-app", "shop"]);
}
