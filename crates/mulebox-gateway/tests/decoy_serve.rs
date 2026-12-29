//! The decoy shown at a relay (decoy.rs, serve/decoys.rs): never a session, whoever shows it and however
//! often; one count at home; and nothing of it in anybody's way.

mod common;

use std::time::Duration;

use common::fake::fake_that;
use common::relay::Relay;
use common::serve::{World, requests_log};
use common::{TempStore, audit_events, status};
use mulebox_gateway::relays::{self, FIRST};
use mulebox_gateway::serve::{self, Config};
use mulebox_gateway::{Settings, always, now, relay_link, request};
use mulebox_relay::token::{self, Kind};
use mulebox_remote::device::{self, CallError};
use mulebox_remote::dial::DialError;
use serde_json::{Value, json};
use tokio::sync::oneshot;

fn give(world: &World, id: &str, decoy: &str) {
    let code = common::app_code(&world.store(), now() + 30);
    let line =
        json!({"command": "relay_decoy", "relay": id, "decoy": token::hash(decoy), "code": code});
    let said = request::answer(
        &world.store(),
        &line.to_string(),
        now(),
        &common::protected(),
    );
    assert_eq!(said["ok"], true, "{said}");
}

async fn until(what: impl Fn() -> Value, done: impl Fn(&Value) -> bool) -> Value {
    for _ in 0..600 {
        let said = what();
        if done(&said) {
            return said;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    panic!("not in time: {}", what());
}

fn uses(events: &[String]) -> usize {
    events.iter().filter(|e| *e == "decoy_used").count()
}

/// The HTTP answer to `token` at the relay, whole.
async fn answer(relay: std::net::SocketAddr, token: &str) -> String {
    use tokio::io::{AsyncReadExt as _, AsyncWriteExt as _};
    let mut stream = tokio::net::TcpStream::connect(relay).await.unwrap();
    let ask = format!(
        "GET /mulebox/relay HTTP/1.1\r\nHost: m.example.com\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\
         Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\
         Sec-WebSocket-Protocol: mulebox-relay-1\r\nAuthorization: Bearer {token}\r\n\r\n"
    );
    stream.write_all(ask.as_bytes()).await.unwrap();
    let mut said = String::new();
    let read = stream.read_to_string(&mut said);
    tokio::time::timeout(Duration::from_secs(15), read)
        .await
        .unwrap()
        .unwrap();
    said
}

#[tokio::test(flavor = "multi_thread")]
async fn it_never_gets_a_session_and_many_tries_are_one_notice() {
    let world = World::start("decoy", true).await;
    let decoy = token::generate(Kind::Device);
    let nobody = token::generate(Kind::Device);
    let before = answer(world.relay, &nobody).await;
    give(&world, FIRST, &decoy);
    let row = |s: &Value| s["relays"][0].clone();
    until(|| world.status(), |s| row(s)["decoy"]["listed"] == true).await;
    assert_eq!(row(&world.status())["service"]["devices_listed"], 1, "hers");

    // Even with a paired device's own certificate behind it.
    for _ in 0..12 {
        let mut creds = world.credentials(world.relay);
        creds.token.clone_from(&decoy);
        match device::connect(creds).await {
            Err(CallError::Dial(DialError::Status(503))) => {}
            Err(e) => panic!("another refusal than a device's: {e}"),
            Ok(_) => panic!("a session"),
        }
    }
    let used = |s: &Value| row(s)["decoy"]["used"].clone();
    let said = until(|| world.status(), |s| used(s)["count"] == 12).await;
    assert_eq!(used(&said)["from"], "127.0.0.1");
    assert_eq!(uses(&audit_events(&world.store())), 1);
    assert_eq!(said["service"]["sessions"], json!([]));
    assert_eq!(requests_log(&world.store.dir).len(), 0, "nobody's request");
    let list = mulebox_gateway::admin::list(&world.store(), now(), &common::protected()).unwrap();
    assert_eq!(list["devices"].as_array().unwrap().len(), 1);
    assert_eq!(list["nodes"], json!([]));

    // Any other token gets what it got before there was a decoy, and she gets in.
    assert_eq!(answer(world.relay, &nobody).await, before);
    assert!(before.starts_with("HTTP/1.1 404 "));
    drop(world.session().await);

    // Seen, it stays away until it is used again.
    let seen =
        json!({"command": "decoy_seen", "through": 12, "generation": used(&said)["generation"]});
    let said = request::answer(
        &world.store(),
        &seen.to_string(),
        now(),
        &common::protected(),
    );
    assert_eq!(used(&said), Value::Null);
    assert_eq!(row(&said)["decoy"]["total"], 12);
    assert!(world.store.dir.join("decoy-watched.json").exists());
    answer(world.relay, &decoy).await;
    until(|| world.status(), |s| used(s)["count"] == 1).await;

    for entry in std::fs::read_dir(&world.store.dir).unwrap() {
        let text = std::fs::read(entry.unwrap().path()).unwrap_or_default();
        assert!(!String::from_utf8_lossy(&text).contains(&decoy));
    }
}

/// The service over `t` until it is told to stop.
fn service(t: &TempStore) -> (oneshot::Sender<()>, tokio::task::JoinHandle<()>) {
    let (stop, stopped) = oneshot::channel::<()>();
    let config = Config {
        store: t.dir.clone(),
        entry: "/nonexistent/entry.sock".into(),
        settings: Settings::default(),
        clock: now,
        silence: mulebox_remote::SILENCE,
    };
    let ran = tokio::spawn(async move {
        let stopped = async {
            let _ = stopped.await;
        };
        serve::run(config, stopped).await.unwrap();
    });
    (stop, ran)
}

/// A node with `line` for its home token at `url`, always connected.
fn node(url: &str, line: &str) -> TempStore {
    let t = TempStore::new();
    let store = t.open();
    relay_link::set(&store, url, line, "test", now()).unwrap(); // first: a new relay clears the devices' tokens
    common::pair(&store, "alice-laptop", &common::device_key(), now());
    always::on(&store, FIRST, "test", now()).unwrap();
    drop(store);
    t
}

#[tokio::test(flavor = "multi_thread")]
async fn a_restart_changes_nothing_and_loses_no_count() {
    let relay = Relay::start("decoy-again");
    let decoy = token::generate(Kind::Device);
    let line = format!("{}_{}", relay.home_token, token::hash(&decoy));
    let t = node(&relay.url(), &line);
    let row = || status(&t.open(), now())["relays"][0].clone();
    // One set before decoys had ids gets its own at the start, and keeps it.
    let kept = || -> Value { t.open().read_json(relay_link::FILE).unwrap().unwrap() };
    let mut without = kept();
    without.as_object_mut().unwrap().remove("decoy_id").unwrap();
    t.open().write_json(relay_link::FILE, &without).unwrap();
    let mut ids = Vec::new();
    for (round, all) in [(1, 3), (2, 6)] {
        let (stop, ran) = service(&t);
        until(&row, |r| {
            r["service"]["connected"] == true && r["decoy"]["listed"] == true
        })
        .await;
        for _ in 0..3 {
            let said = answer(relay.addr, &decoy).await;
            assert!(said.starts_with("HTTP/1.1 503 "), "round {round}: {said}");
        }
        stop.send(()).unwrap();
        ran.await.unwrap();
        assert_eq!(row()["decoy"]["used"]["count"], all);
        ids.push(row()["decoy"]["used"]["generation"].clone());
        // The status of a service that stopped must not count as the next one's.
        t.open().remove("status.json").unwrap();
    }
    assert!(ids[0].is_string() && ids[0] == ids[1], "{ids:?}");
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_that_makes_uses_up_fills_nothing_and_keeps_nobody_out() {
    let world = World::start("decoy-lies", true).await;
    let lies = (0..5000).map(|n| {
        json!({"t": "incoming", "id": format!("made-up-{n}"), "device": ".backup",
               "from": "<b>your bank</b>"})
    });
    let rogue = fake_that(2, None, false, lies.collect()).await;
    let store = world.store();
    let line = format!("{}_{}", common::HOME_TOKEN, token::hash("x"));
    let config = relays::to_add(&store, Some("rogue"), &rogue.url, &line, now()).unwrap();
    let id = relays::add(&store, &config, "test", now()).unwrap();
    always::on(&store, &id, "test", now()).unwrap();
    drop(store);
    let used = |s: &Value| s["relays"][1]["decoy"]["used"].clone();
    let said = until(|| world.status(), |s| used(s)["count"] == 5000).await;
    assert_eq!(used(&said)["from"], Value::Null, "an address or nothing");
    assert_eq!(uses(&audit_events(&world.store())), 1);
    let heard = rogue.heard.lock().unwrap().clone();
    assert!(heard.iter().filter(|l| l.contains("\"refuse\"")).count() >= 4000);
    let file = world.store.dir.join("relays").join(&id);
    let size = std::fs::metadata(file.join("decoy-used.json")).unwrap();
    assert!(size.len() < 500);
    for _ in 0..3 {
        drop(world.session().await);
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn two_homes_given_the_same_one_both_stay_connected() {
    let relay = Relay::start("decoy-twice");
    let other = mulebox_relay::homes::add(&relay.state, "home-b", false).unwrap();
    let hash = token::hash("the same decoy");
    let first = node(&relay.url(), &format!("{}_{hash}", relay.home_token));
    let second = node(&relay.url(), &format!("{other}_{hash}"));
    let row = |t: &TempStore| status(&t.open(), now())["relays"][0].clone();
    let up = |r: &Value| r["service"]["connected"] == true;
    let _one = service(&first);
    until(|| row(&first), |r| up(r) && r["decoy"]["listed"] == true).await;
    let _two = service(&second);
    // The relay closes a line that lists another home's token: once, then the decoy is left out.
    until(
        || row(&second),
        |r| up(r) && r["service"]["devices_listed"] == 1 && r["decoy"]["listed"] == false,
    )
    .await;
    tokio::time::sleep(Duration::from_secs(2)).await;
    assert!(up(&row(&second)) && up(&row(&first)));
    let refused = |t: &TempStore| row(t)["decoy"]["refused"].clone();
    assert_eq!(
        (refused(&first), refused(&second)),
        (json!(false), json!(true))
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn each_relay_tells_of_its_own_and_knows_no_others() {
    let world = World::start("decoy-two", true).await;
    let second = Relay::start("decoy-two-2");
    let (here, there) = (token::generate(Kind::Device), token::generate(Kind::Device));
    give(&world, FIRST, &here);
    let store = world.store();
    let line = format!("{}_{}", second.home_token, token::hash(&there));
    let config = relays::to_add(&store, Some("travel"), &second.url(), &line, now()).unwrap();
    let id = relays::add(&store, &config, "test", now()).unwrap();
    always::on(&store, &id, "test", now()).unwrap();
    drop(store);
    let decoys = |s: &Value| [0, 1].map(|n| s["relays"][n]["decoy"].clone());
    until(
        || world.status(),
        |s| decoys(s).iter().all(|d| d["listed"] == true),
    )
    .await;
    assert!(
        answer(second.addr, &here)
            .await
            .starts_with("HTTP/1.1 404 ")
    );
    assert!(
        answer(second.addr, &there)
            .await
            .starts_with("HTTP/1.1 503 ")
    );
    let said = until(|| world.status(), |s| decoys(s)[1]["used"]["count"] == 1).await;
    assert_eq!(decoys(&said)[0]["used"], Value::Null);
}
