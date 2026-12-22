//! The owner's nodes in other places (M27.11): paired as nodes, let in by a switch of their own,
//! open to a worker's requests alone, and unknown to a gateway from before them.

mod common;

use common::serve::{World, call, rpc_line};
use common::{T0, TempStore, app_code, begin_ask, device_key, pair, protected, settings};
use mulebox_gateway::devices::{self, Devices, Role};
use mulebox_gateway::pairing::{self, Begin, Finish};
use mulebox_gateway::store::Store;
use mulebox_gateway::{Now, admin, now, renewal, request};
use mulebox_remote::device;
use mulebox_tls::Key;
use serde_json::{Value, json};

fn ask(store: &Store, line: &Value, at: Now) -> Value {
    request::answer(store, &line.to_string(), at, &protected())
}

fn pair_node(store: &Store, name: &str, key: &Key, at: Now) -> Value {
    let wanted = Begin {
        role: Role::Node,
        ..begin_ask(name, key, true)
    };
    let begun = pairing::begin(store, wanted, "test", at, &settings()).unwrap();
    assert_eq!(begun["role"], "node");
    let finish = Finish {
        pairing: begun["pairing"].as_str().unwrap().into(),
        code: app_code(store, at),
    };
    pairing::finish(store, &finish, "test", at, &settings()).unwrap()
}

#[test]
fn a_node_is_kept_apart_from_devices() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 120);
    let key = device_key();
    assert_eq!(pair_node(&store, "office-1", &key, T0)["role"], "node");
    let list = admin::list(&store, T0, &protected()).unwrap();
    assert_eq!(list["devices"].as_array().unwrap().len(), 1);
    assert_eq!(list["nodes"][0]["name"], "office-1");
    // A gateway from before nodes reads `devices` alone, and so does not know the key.
    let raw: Value = store.read_json(devices::FILE).unwrap().unwrap();
    assert!(!raw["devices"].to_string().contains("office-1"));
    // One name is a device or a node, never both.
    let taken = pairing::begin(
        &store,
        begin_ask("office-1", &device_key(), true),
        "test",
        T0,
        &settings(),
    );
    assert_eq!(taken.unwrap_err().code(), "remote.device_invalid");
    // Compose from away is a dev machine's; its projects are set as a device's are.
    let compose = json!({"command": "projects", "name": "office-1", "compose": ["shop"]});
    assert_eq!(ask(&store, &compose, T0)["error"], "remote.request_invalid");
    let more = json!({"command": "projects", "name": "office-1", "set": ["example-app", "shop"]});
    assert_eq!(ask(&store, &more, T0)["error"], "remote.code_needed");
    let gone = json!({"command": "revoke", "name": "office-1"});
    assert_eq!(ask(&store, &gone, T0)["ok"], true);
}

#[test]
fn a_key_paired_again_in_another_role_is_the_new_one() {
    let t = TempStore::new();
    let store = t.open();
    let key = device_key();
    pair_node(&store, "office-1", &key, T0 - 120);
    admin::revoke(&store, "office-1", "test", T0 - 60).unwrap();
    pair(&store, "alice-laptop", &key, T0);
    let mut table: Devices = store.read_json(devices::FILE).unwrap().unwrap();
    let fingerprint = key.fingerprint().text();
    assert_eq!(
        table.by_fingerprint(&fingerprint).unwrap().role,
        Role::Device
    );
    let found = table.admit(&fingerprint, T0, &protected()).unwrap();
    assert_eq!(found.name, "alice-laptop");
}

#[test]
fn the_switch_takes_a_code_on_and_none_off() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0 - 60);
    let on = json!({"command": "nodes_on"});
    assert_eq!(ask(&store, &on, T0)["error"], "remote.code_needed");
    let status = json!({"command": "nodes_status"});
    assert_eq!(ask(&store, &status, T0)["nodes"], false);
    let on = json!({"command": "nodes_on", "by": "alice", "code": app_code(&store, T0)});
    assert_eq!(ask(&store, &on, T0)["nodes"], true);
    assert_eq!(ask(&store, &status, T0 + 400 * 86_400)["set_by"], "alice"); // until switched off
    assert_eq!(
        ask(&store, &json!({"command": "nodes_off"}), T0)["nodes"],
        false
    );
}

#[test]
fn a_node_in_use_keeps_its_trust_by_renewing_and_an_unused_or_revoked_one_does_not() {
    let day = 86_400;
    let kept = TempStore::new();
    let (store, key, s) = (kept.open(), device_key(), settings());
    let paired = pair_node(&store, "office-1", &key, T0);
    let fp = key.fingerprint().text();
    let mut held = paired["certificate_ends"].as_i64().unwrap();
    let mut renewed = 0;
    let mut at = T0;
    while at < T0 + 400 * day {
        at += day;
        let reply = renewal::renew(&store, &fp, &held.to_string(), at, &s).unwrap();
        if reply["certificate"].is_string() {
            assert!(held - at <= 30 * day, "only when little is left");
            held = reply["until"].as_i64().unwrap();
            renewed += 1;
            // Asked twice, it is not made twice.
            let again = renewal::renew(&store, &fp, &at.to_string(), at + 5, &s).unwrap();
            assert!(again["certificate"].is_null());
        }
    }
    assert!((5..=7).contains(&renewed), "{renewed}");
    // One that could not save the new certificate still holds the old one: it gets another.
    let again = renewal::renew(&store, &fp, &(at + 5 * day).to_string(), at + 2 * day, &s).unwrap();
    assert!(again["certificate"].is_string());
    let gone = renewal::renew(&store, &fp, &held.to_string(), at + 40 * day, &s).unwrap_err();
    assert_eq!(gone.code(), "remote.trust_expired");
    let _ = request::answer(
        &store,
        &json!({"command": "revoke", "name": "office-1"}).to_string(),
        at + 2 * day,
        &s,
    );
    let gone = renewal::renew(&store, &fp, "0", at + 2 * day, &s).unwrap_err();
    assert_eq!(gone.code(), "remote.revoked");
    // A dev machine is paired again at home, as before.
    let laptop = device_key();
    pair(&store, "alice-laptop", &laptop, at + 3 * day);
    let own = laptop.fingerprint().text();
    let no = renewal::renew(&store, &own, "0", at + 3 * day, &s).unwrap_err();
    assert_eq!(no.code(), "remote.not_allowed");
}

/// The world's store with a node paired in it, and that node's credentials to connect with.
fn office(world: &World) -> device::Credentials {
    let key = device_key();
    // The code of a later step: the world's own pairing used this one's.
    let paired = pair_node(&world.store(), "office-1", &key, now() + 30);
    let mut creds = world.credentials(world.relay);
    creds.cert = common::tls::cert(paired["certificate"].as_str().unwrap());
    creds.key = key.der();
    paired["relay_token"]
        .as_str()
        .unwrap()
        .clone_into(&mut creds.token);
    creds
}

fn switch_nodes_on(world: &World) {
    mulebox_gateway::nodes::on(&world.store(), "test", now()).unwrap();
}

#[tokio::test(flavor = "multi_thread")]
async fn each_switch_lets_in_only_its_own() {
    // Away mode on, the nodes' switch off: the node is not listed to the relay at all.
    let world = World::start("node-off", true).await;
    let creds = office(&world);
    tokio::time::sleep(std::time::Duration::from_secs(2)).await;
    assert!(device::connect(creds).await.is_err());
    // The other way round, a dev machine stays out while the node works.
    let world = World::start("node-on", false).await;
    let creds = office(&world);
    switch_nodes_on(&world);
    world.wait_connected().await;
    assert!(
        device::connect(world.credentials(world.relay))
            .await
            .is_err()
    );
    let mut session = device::connect(creds).await.unwrap();
    let (out, exit) = call(
        &mut session,
        "rpc",
        &[],
        &rpc_line("claim", &json!({"worker": "office-1"})),
    )
    .await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let header = serde_json::from_slice::<Value>(&out).unwrap()["header"].clone();
    assert_eq!(header["role"], "node");
    assert_eq!(header["v"], 2);
    assert_eq!(header["device"], "office-1");
    // What a dev machine may send, and a home worker's other messages, are not a node's.
    let asked = world.seen.lock().unwrap().headers.len();
    for kind in ["submit", "status", "queue", "passed", "reserve", "upgrade"] {
        let (_, exit) = call(&mut session, "rpc", &[], &rpc_line(kind, &json!({}))).await;
        assert_eq!(exit.error.as_deref(), Some("remote.not_allowed"), "{kind}");
    }
    let (_, exit) = call(&mut session, "rpc-download-files", &["job-1"], &[]).await;
    assert_eq!(exit.error.as_deref(), Some("remote.not_allowed"));
    assert_eq!(world.seen.lock().unwrap().headers.len(), asked);
    // Its certificate is the gateway's own to answer.
    let (out, exit) = call(&mut session, "renew", &[&now().to_string()], &[]).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let reply: Value = serde_json::from_slice(&out).unwrap();
    assert!(
        reply["certificate"].is_null(),
        "paired today: none is due, whatever it says"
    );
    assert_eq!(world.seen.lock().unwrap().headers.len(), asked);
    // Switched off, the session it holds serves nothing more.
    mulebox_gateway::nodes::off(&world.store(), "test", now()).unwrap();
    let open = mulebox_remote::frames::Open {
        op: "rpc".into(),
        args: vec![],
    };
    let line = rpc_line("claim", &json!({"worker": "office-1"}));
    let ended = session
        .call(&open, &line[..], tokio::io::sink(), tokio::io::sink())
        .await;
    assert!(ended.is_err(), "{ended:?}");
}
