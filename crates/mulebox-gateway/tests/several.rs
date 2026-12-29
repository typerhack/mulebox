//! Several relays at once, each a real one in this process (M36.4): one stopped or shut while the other goes
//! on, a revoke that ends all, the limits over them all together, and one relay that lies.

mod common;

use std::time::Duration;

use common::fake::fake_that;
use common::relay::Relay;
use common::serve::{World, call, rpc_line};
use mulebox_gateway::relays::{self, FIRST};
use mulebox_gateway::{always, limits, lock, now, relay_uses, request};
use mulebox_relay::token;
use mulebox_remote::device::{self, CallError, Credentials, Session};
use mulebox_remote::dial::{self, DialError};
use serde_json::{Value, json};

/// The world with a second relay, always connected, that alice's laptop has as its backup.
struct Two {
    world: World,
    second: Relay,
    id: String,
    /// Her token there.
    token: String,
}

fn add(world: &World, name: &str, url: &str, home_token: &str) -> String {
    let store = world.store();
    let config = relays::to_add(&store, Some(name), url, home_token, now()).unwrap();
    let id = relays::add(&store, &config, "test", now()).unwrap();
    always::on(&store, &id, "test", now()).unwrap();
    id
}

/// Gives alice's laptop the first relay and `id`; her token at that one.
fn give(world: &World, id: &str) -> String {
    let store = world.store();
    let mut table = mulebox_gateway::table::read(&store).unwrap();
    let alice = table.live_mut("alice-laptop").unwrap();
    alice.pick(&[FIRST.to_owned(), id.to_owned()]);
    let fingerprint = alice.fingerprint.clone();
    mulebox_gateway::table::keep(&store, &table).unwrap();
    let have = [token::hash(world.paired["relay_token"].as_str().unwrap())];
    let told = relay_uses::tell(&store, &fingerprint, &have, now()).unwrap();
    assert!(told["relays"][0]["hash"].is_string());
    told["relays"][1]["token"].as_str().unwrap().to_owned()
}

impl Two {
    async fn start(tag: &str) -> Self {
        let world = World::start(tag, true).await;
        let second = Relay::start(&format!("{tag}-2"));
        let id = add(&world, "travel", &second.url(), &second.home_token);
        let token = give(&world, &id);
        let two = Self {
            world,
            second,
            id,
            token,
        };
        two.wait(|s| {
            let row = &s["relays"][1]["service"];
            row["connected"] == true && row["devices_listed"] == 1
        })
        .await;
        two
    }

    async fn wait(&self, done: impl Fn(&Value) -> bool) {
        for _ in 0..160 {
            if done(&self.world.status()) {
                return;
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        panic!("not in time: {}", self.world.status());
    }

    fn by_second(&self) -> Credentials {
        let mut creds = self.world.credentials(self.world.relay);
        creds.relay = dial::parse(&self.second.url()).unwrap();
        creds.token.clone_from(&self.token);
        creds
    }

    async fn session(&self) -> Session {
        device::connect(self.by_second()).await.unwrap()
    }
}

async fn works(session: &mut Session) -> bool {
    let open = mulebox_remote::frames::Open {
        op: "rpc".into(),
        args: vec![],
    };
    let line = rpc_line("queue", &json!({}));
    let sent = session.call(&open, line.as_slice(), tokio::io::sink(), tokio::io::sink());
    sent.await.is_ok_and(|exit| exit.code == 0)
}

/// Why the session ended, asked once more.
async fn ended(session: &mut Session) -> String {
    let open = mulebox_remote::frames::Open {
        op: "rpc".into(),
        args: vec![],
    };
    match session
        .call(&open, &b""[..], tokio::io::sink(), tokio::io::sink())
        .await
    {
        Err(CallError::Bye(bye)) => bye.error,
        Err(CallError::Broken(_)) => "broken".into(),
        other => panic!("still there: {other:?}"),
    }
}

fn off(at: &Result<Session, CallError>) -> bool {
    matches!(at, Err(CallError::Dial(DialError::Status(404))))
}

#[tokio::test(flavor = "multi_thread")]
async fn one_relay_shut_ends_its_own_sessions_and_the_other_goes_on() {
    let two = Two::start("shut").await;
    let (mut by_first, mut by_second) = (two.world.session().await, two.session().await);
    assert!(works(&mut by_first).await && works(&mut by_second).await);
    // The token of one is unknown at the other.
    let mut crossed = two.by_second();
    crossed.token = two.world.credentials(two.world.relay).token;
    assert!(off(&device::connect(crossed).await));

    lock::shut(&two.world.store(), Some(FIRST), "test", now()).unwrap();
    tokio::time::sleep(Duration::from_millis(2500)).await;
    assert_eq!(ended(&mut by_first).await, "remote.away_off");
    assert!(works(&mut by_second).await, "no word was said of this one");
    assert!(off(&device::connect(
        two.world.credentials(two.world.relay)
    )
    .await));
    let mut again = two.session().await;
    assert!(works(&mut again).await);

    // Removed while in use: its sessions end, and its line.
    relays::remove(&two.world.store(), &two.id, "test", now()).unwrap();
    tokio::time::sleep(Duration::from_millis(2500)).await;
    assert_eq!(ended(&mut again).await, "remote.away_off");
    assert!(off(&device::connect(two.by_second()).await));
    assert_eq!(two.world.status()["relays"].as_array().unwrap().len(), 1);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_that_stops_takes_none_of_the_others_with_it() {
    let mut two = Two::start("stop").await;
    let mut by_second = two.session().await;
    two.world.first.stop();
    two.wait(|s| s["relays"][0]["service"]["connected"] == false)
        .await;
    assert!(works(&mut by_second).await);
    assert!(works(&mut two.session().await).await);
    let status = two.world.status();
    assert_eq!(status["relays"][1]["service"]["connected"], true);
    assert_eq!(
        status["service"]["connected"], false,
        "the first's, for an older reader"
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn a_revoke_ends_a_device_at_every_relay() {
    let two = Two::start("gone").await;
    let (mut by_first, mut by_second) = (two.world.session().await, two.session().await);
    let store = two.world.store();
    mulebox_gateway::admin::revoke(&store, "alice-laptop", "test", now()).unwrap();
    drop(store);
    tokio::time::sleep(Duration::from_millis(2500)).await;
    assert_eq!(ended(&mut by_first).await, "remote.revoked");
    assert_eq!(ended(&mut by_second).await, "remote.revoked");
    assert!(off(&device::connect(
        two.world.credentials(two.world.relay)
    )
    .await));
    assert!(off(&device::connect(two.by_second()).await));
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_taken_from_a_device_ends_its_sessions_there_alone() {
    let two = Two::start("taken").await;
    let (mut by_first, mut by_second) = (two.world.session().await, two.session().await);
    let line = json!({"command": "device_relays", "name": "alice-laptop", "set": [FIRST]});
    let said = request::answer(
        &two.world.store(),
        &line.to_string(),
        now(),
        &common::protected(),
    );
    assert_eq!(said["ok"], true, "{said}");
    tokio::time::sleep(Duration::from_millis(2500)).await;
    assert_eq!(ended(&mut by_second).await, "remote.relay_not_given");
    assert!(works(&mut by_first).await);
    assert!(
        off(&device::connect(two.by_second()).await),
        "listed out there"
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn the_limits_count_over_every_relay_together() {
    let two = Two::start("sum").await;
    let store = two.world.store();
    let lower = limits::merged(&store, &json!({"sessions": 2})).unwrap();
    limits::set(&store, lower, "test", now()).unwrap();
    drop(store);
    tokio::time::sleep(Duration::from_millis(1500)).await;
    let first = two.world.session().await;
    let _second = two.session().await;
    for creds in [two.by_second(), two.world.credentials(two.world.relay)] {
        match device::connect(creds).await {
            Err(CallError::Dial(DialError::Status(503))) => {}
            Err(e) => panic!("refused, but not at the relay: {e}"),
            Ok(_) => panic!("a third session"),
        }
    }
    drop(first);
    tokio::time::sleep(Duration::from_millis(700)).await;
    assert!(works(&mut two.session().await).await);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_device_asks_by_any_of_its_relays_and_is_told_the_owners_pick_alone() {
    let two = Two::start("asks").await;
    let hidden = add(&two.world, "hidden", "ws://127.0.0.1:9", common::HOME_TOKEN);
    tokio::time::sleep(Duration::from_millis(1500)).await;
    let mut session = two.session().await;
    let body = json!({"have": [token::hash(&two.token)], "set": [hidden], "device": "bob-desktop"});
    let (out, exit) = call(&mut session, "rpc", &[], &rpc_line("relays", &body)).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let said: Value = serde_json::from_slice(&out).unwrap();
    let rows = said["body"]["relays"].as_array().unwrap();
    assert_eq!(rows.len(), 2, "{said}");
    assert!(rows[0]["token"].is_string() && rows[1]["hash"].is_string());
    assert!(!said.to_string().contains("hidden"));
    let (out, _) = call(
        &mut session,
        "rpc",
        &[],
        &rpc_line("remote_read", &json!({})),
    )
    .await;
    let said: Value = serde_json::from_slice(&out).unwrap();
    let rows = said["body"]["relays"].as_array().unwrap();
    let used: Vec<bool> = rows.iter().map(|r| r["in_use"] == true).collect();
    assert_eq!(used, [false, true], "{said}");
    assert!(!said.to_string().contains("hidden"));
    // Nothing from away gives it another, whoever holds it.
    let ask = json!({"change": "relays", "set": [hidden]});
    let (_, exit) = call(&mut session, "rpc", &[], &rpc_line("remote_change", &ask)).await;
    assert_eq!(exit.error.as_deref(), Some("remote.not_allowed"));
    assert_eq!(
        two.world.seen.lock().unwrap().headers.len(),
        0,
        "none passed on"
    );
    // Its own lock word shuts every relay it uses, and no other.
    let shut = rpc_line("remote_change", &json!({"change": "lock"}));
    let (_, exit) = call(&mut session, "rpc", &[], &shut).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let status = two.world.status();
    let rows = status["relays"].as_array().unwrap().iter();
    let open: Vec<_> = rows.filter(|r| r["away"] == true).collect();
    assert_eq!(open.len(), 1, "{status}");
    assert_eq!(open[0]["id"], hidden.as_str());
}

#[tokio::test(flavor = "multi_thread")]
async fn a_device_gets_so_many_new_tokens_a_day_whatever_it_asks_for_at_once() {
    let two = Two::start("day").await;
    let given = || {
        let all = common::audit_events(&two.world.store());
        all.iter().filter(|e| *e == "relay_token_given").count()
    };
    let (before, ask) = (given(), rpc_line("relays", &json!({"have": []})));
    let mut session = two.session().await;
    for _ in 0..12 {
        assert_eq!(call(&mut session, "rpc", &[], &ask).await.1.code, 0);
    }
    let (_, exit) = call(&mut session, "rpc", &[], &ask).await;
    assert_eq!(exit.error.as_deref(), Some("remote.limit"));
    assert_eq!(given() - before, 24);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_that_makes_devices_up_keeps_nobody_else_out() {
    let world = World::start("rogue", true).await;
    let incoming = |id: String, device: &str| json!({"t": "incoming", "id": id, "device": device, "from": "203.0.113.9"});
    // A device it was never told of, then more of one it was than there may be sessions at all.
    let mut lies = vec![incoming("stranger".into(), "bob-desktop")];
    lies.extend((0..100).map(|n| incoming(format!("made-up-{n}"), "alice-laptop")));
    let rogue = fake_that(2, None, false, lies).await;
    let id = add(&world, "rogue", &rogue.url, common::HOME_TOKEN);
    give(&world, &id);
    let refusals = || {
        let heard = rogue.heard.lock().unwrap();
        (
            heard.iter().filter(|l| l.contains("\"refuse\"")).count(),
            heard.join("\n"),
        )
    };
    for _ in 0..100 {
        if refusals().0 > 20 {
            break;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    let (count, heard) = refusals();
    assert!(count > 20, "only so many are tried: {count}");
    assert!(heard.contains("stranger"), "one that does not use it");
    // Each that failed is no line of its own on the disk, and after so many none is tried for a while.
    let log =
        || std::fs::read_to_string(world.store.dir.join("requests.jsonl")).unwrap_or_default();
    for _ in 0..200 {
        if log().contains("not listened to") {
            break;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    let written = log();
    let refused: Vec<&str> = (written.lines())
        .filter(|l| l.contains("session_refused"))
        .collect();
    assert!((1..=4).contains(&refused.len()), "{written}");
    assert!(
        refused.last().unwrap().contains("not listened to"),
        "{written}"
    );
    // Neither her sessions nor the gateway's are used up by them.
    assert_eq!(world.status()["service"]["sessions"], json!([]));
    let mut sessions = Vec::new();
    for _ in 0..3 {
        let mut session = world.session().await;
        assert!(works(&mut session).await);
        sessions.push(session);
    }
}
