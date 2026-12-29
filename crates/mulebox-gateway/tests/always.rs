//! Always connected, and remote access turned on from the dashboard (M36.2): one lock with two files,
//! what an older gateway makes of it, the probe, and a turning-on that fails and is put back.

mod common;

use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Duration;

use common::{T0, TempStore, app_code, device_key, pair, protected, wrong_code};
use futures_util::{SinkExt as _, StreamExt as _};
use mulebox_gateway::serve::{self, Config};
use mulebox_gateway::store::Store;
use mulebox_gateway::{DAY, Now, Settings, always, away, now, relay_link, request, trial};
use serde_json::{Value, json};
use tokio::net::TcpListener;
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::tungstenite::handshake::server::{Request, Response};
use tokio_tungstenite::tungstenite::protocol::CloseFrame;

const HOME_TOKEN: &str = "mbh1_0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

fn ask(store: &Store, line: &Value, now: Now) -> Value {
    request::answer(store, &line.to_string(), now, &protected())
}

/// A store with 2FA set up, by the app's codes of `at`.
fn paired(at: Now) -> TempStore {
    let t = TempStore::new();
    pair(&t.open(), "alice-laptop", &device_key(), at - 90);
    t
}

#[test]
fn a_wrong_or_used_code_opens_nothing() {
    let t = paired(T0);
    let store = t.open();
    let on = |code: &str| json!({"command": "always_on", "by": "home", "code": code});
    for (line, error) in [
        (json!({"command": "always_on"}), "remote.code_needed"),
        (on(&wrong_code(&store, T0)), "remote.code_wrong"),
    ] {
        assert_eq!(ask(&store, &line, T0)["error"], error);
        assert_eq!(away::status(&store, T0).unwrap()["away"], false);
    }
    let code = app_code(&store, T0);
    let said = ask(&store, &on(&code), T0);
    assert_eq!(
        (
            &said["away"],
            &said["always"],
            &said["until"],
            &said["since"]
        ),
        (&json!(true), &json!(true), &Value::Null, &json!(T0))
    );
    assert_eq!(away::status(&store, T0 + 400 * DAY).unwrap()["away"], true);
    assert_eq!(
        ask(&store, &json!({"command": "away_off"}), T0)["away"],
        false
    );
    assert_eq!(ask(&store, &on(&code), T0)["error"], "remote.code_wrong");
    assert_eq!(away::status(&store, T0).unwrap()["away"], false);
}

#[test]
fn the_last_word_wins_and_an_older_gateway_finds_the_lock_shut() {
    let t = TempStore::new();
    let store = t.open();
    away::on(&store, Some(3600), "test", T0).unwrap();
    always::on(&store, "test", T0).unwrap();
    // An older gateway reads this file alone: no time, so shut.
    assert!(store.read(away::FILE).unwrap().is_none());
    let said = away::on(&store, Some(3600), "test", T0).unwrap();
    assert_eq!(said["was_always"], true);
    assert!(store.read(always::FILE).unwrap().is_none());
    assert_eq!(away::status(&store, T0 + 3600).unwrap()["away"], false);
}

#[test]
fn always_stays_over_a_restart_unless_an_older_gateway_said_otherwise() {
    let t = TempStore::new();
    let store = t.open();
    assert!(!always::settle(&store).unwrap());
    always::on(&store, "test", T0).unwrap();
    assert!(!always::settle(&store).unwrap());
    assert_eq!(away::status(&store, T0 + DAY).unwrap()["always"], true);
    // The older one shuts what it knows and writes its line; the file of always it never saw.
    store
        .append_line("audit.jsonl", r#"{"at":1,"event":"away_off","by":"home"}"#)
        .unwrap();
    assert!(always::settle(&store).unwrap());
    assert_eq!(away::status(&store, T0).unwrap()["away"], false);
}

#[test]
fn a_first_relay_is_always_connected_and_a_later_one_leaves_the_lock() {
    let set = |store: &Store, for_a_time: bool| {
        let url = "wss://m.example.com";
        relay_link::set_up(store, url, HOME_TOKEN, for_a_time, "test", T0).unwrap()
    };
    let t = TempStore::new();
    let store = t.open();
    assert_eq!(set(&store, false)["always"], true);
    away::off(&store, "test", T0).unwrap();
    assert_eq!(
        set(&store, false)["always"],
        false,
        "it had one: kept as it was"
    );
    always::on(&store, "test", T0).unwrap();
    assert_eq!(
        ask(&store, &json!({"command": "relay_forget"}), T0)["ok"],
        true
    );
    assert_eq!(away::status(&store, T0).unwrap()["away"], false);
    assert_eq!(set(&store, true)["always"], false);
}

#[test]
fn the_home_token_is_in_no_answer_and_no_log() {
    let t = paired(T0);
    let store = t.open();
    let ask_with = |fields: Value| {
        let mut line = json!({"command": "relay_set", "by": "dashboard", "token": HOME_TOKEN,
                              "url": "wss://m.example.com", "always": true});
        for (key, value) in fields.as_object().unwrap() {
            line[key] = value.clone();
        }
        ask(&store, &line, T0)
    };
    let mut said = vec![
        ask_with(json!({"code": wrong_code(&store, T0)})),
        ask_with(json!({"url": {"a": 1}})),
        ask_with(json!({"url": "http://m.example.com"})),
        ask_with(json!({"seconds": 600})),
        ask_with(json!({"token": format!("{HOME_TOKEN}0")})),
    ];
    assert!(said.iter().all(|s| s["ok"] == false), "{said:?}");
    assert!(store.read(relay_link::FILE).unwrap().is_none());
    // None of the refused shapes used the code up.
    let done = ask_with(json!({"code": app_code(&store, T0)}));
    assert_eq!((&done["ok"], &done["always"]), (&json!(true), &json!(true)));
    said.push(done);
    said.push(ask(&store, &json!({"command": "audit"}), T0));
    let log = store.read("audit.jsonl").unwrap().unwrap();
    for text in said.iter().map(Value::to_string).chain([log]) {
        assert!(!text.contains("0123456789abcdef0123456789abcdef"), "{text}");
    }
}

#[test]
fn trust_is_said_two_weeks_before_it_ends() {
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), T0);
    let soon = |at| away::status(&store, at).unwrap()["trust_ends_soon"].clone();
    assert_eq!(soon(T0 + 15 * DAY), json!([]));
    let said = soon(T0 + 17 * DAY);
    assert_eq!(
        (&said[0]["name"], &said[0]["unused"]),
        (&json!("alice-laptop"), &json!(true))
    );
    assert_eq!(soon(T0 + 31 * DAY), json!([]), "over: the list says so");
}

/// A relay with a mind of its own, on a loopback port.
struct Fake {
    url: String,
    lines: Arc<AtomicUsize>,
}

/// One that speaks `proto`, says `until`, and closes each line with 4001 when `replaces`.
async fn fake(proto: u32, until: Option<Now>, replaces: bool) -> Fake {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("ws://{}", listener.local_addr().unwrap());
    let lines = Arc::new(AtomicUsize::new(0));
    let count = lines.clone();
    tokio::spawn(async move {
        while let Ok((stream, _)) = listener.accept().await {
            count.fetch_add(1, Ordering::SeqCst);
            tokio::spawn(async move {
                #[allow(clippy::result_large_err, clippy::unnecessary_wraps)]
                let take = |_: &Request, mut response: Response| {
                    let said = format!("mulebox-relay-{proto}").parse().unwrap();
                    response
                        .headers_mut()
                        .insert("sec-websocket-protocol", said);
                    Ok(response)
                };
                let mut ws = tokio_tungstenite::accept_hdr_async(stream, take)
                    .await
                    .unwrap();
                let mut hello = json!({"t": "hello", "proto": proto, "relay": "1", "max_message": 65536,
                    "max_devices": 9, "ping_s": 20, "idle_s": 60, "accept_wait_s": 10, "from": "x"});
                if proto > 1 {
                    hello["until"] = json!(until);
                    hello["features"] = json!(["something-new"]);
                }
                ws.send(Message::text(hello.to_string())).await.unwrap();
                if replaces {
                    let frame = CloseFrame {
                        code: 4001.into(),
                        reason: "".into(),
                    };
                    let _ = ws.close(Some(frame)).await;
                }
                while let Some(Ok(_)) = ws.next().await {}
            });
        }
    });
    Fake { url, lines }
}

/// The service over `t`, until the end of the test.
fn service(t: &TempStore) {
    let config = Config {
        store: t.dir.clone(),
        entry: PathBuf::from("/nonexistent/entry.sock"),
        settings: Settings::default(),
        clock: now,
        silence: mulebox_remote::SILENCE,
    };
    tokio::spawn(serve::run(config, std::future::pending()));
}

/// One request as the coordinator sends it, off the test's own thread.
async fn said(dir: &Path, line: Value) -> Value {
    let dir = dir.to_owned();
    tokio::task::spawn_blocking(move || {
        trial::answer(&dir, &line.to_string(), now, &protected()).unwrap()
    })
    .await
    .unwrap()
}

/// An address nothing answers at.
async fn nobody() -> String {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    format!("ws://{}", listener.local_addr().unwrap())
}

#[tokio::test(flavor = "multi_thread")]
async fn a_probe_that_fails_spends_no_code_and_opens_nothing() {
    let t = paired(now());
    let probe = json!({"command": "relay_probe"});
    assert_eq!(
        said(&t.dir, probe.clone()).await["error"],
        "remote.relay_unset"
    );
    let code = app_code(&t.open(), now());
    relay_link::set(&t.open(), &nobody().await, HOME_TOKEN, "test", now()).unwrap();
    let off = said(&t.dir, probe.clone()).await;
    assert_eq!(
        (&off["ok"], &off["error"]),
        (&json!(false), &json!("remote.relay_unreachable"))
    );
    assert_eq!(away::status(&t.open(), now()).unwrap()["away"], false);
    let on = json!({"command": "always_on", "code": code});
    assert_eq!(
        said(&t.dir, on).await["always"],
        true,
        "the code still works"
    );
    away::off(&t.open(), "test", now()).unwrap();

    for (proto, says) in [(1, false), (2, true)] {
        let relay = fake(proto, Some(4_000_000_000), false).await;
        relay_link::set(&t.open(), &relay.url, HOME_TOKEN, "test", now()).unwrap();
        let up = said(&t.dir, probe.clone()).await;
        assert_eq!(
            (&up["answers"], &up["relay_says"]),
            (&json!(true), &json!(says))
        );
        assert_eq!(up["relay_until"].is_i64(), says, "{up}");
        assert_eq!(relay.lines.load(Ordering::SeqCst), 1);
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn a_turning_on_that_reaches_no_relay_is_put_back_as_it_was() {
    let t = paired(now());
    relay_link::set(&t.open(), &nobody().await, HOME_TOKEN, "test", now()).unwrap();
    away::on(&t.open(), Some(3600), "before", now()).unwrap();
    let before = t.open().read(away::FILE).unwrap();
    service(&t);
    let code = app_code(&t.open(), now());
    let on = json!({"command": "always_on", "code": code, "wait_s": 2});
    let failed = said(&t.dir, on.clone()).await;
    assert_eq!(
        (&failed["ok"], &failed["put_back"]),
        (&json!(false), &json!(true))
    );
    assert_eq!(t.open().read(away::FILE).unwrap(), before);
    assert!(t.open().read(always::FILE).unwrap().is_none());
    assert!(!always::settle(&t.open()).unwrap());
    assert_eq!(said(&t.dir, on).await["error"], "remote.code_wrong", "used");
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_set_and_turned_on_in_one_go_says_when_the_relay_stops() {
    let t = paired(now());
    service(&t);
    let relay = fake(2, Some(4_000_000_000), false).await;
    let line = json!({"command": "relay_set", "url": relay.url, "token": HOME_TOKEN,
                      "seconds": 600, "code": app_code(&t.open(), now()), "wait_s": 10});
    let done = said(&t.dir, line).await;
    assert_eq!(
        (&done["ok"], &done["always"]),
        (&json!(true), &json!(false)),
        "{done}"
    );
    let service = &done["service"];
    assert_eq!(
        (&service["connected"], &service["relay_until"]),
        (&json!(true), &json!(4_000_000_000_i64))
    );
    // Asked while the line stands, the service answers: no second line takes its place.
    assert_eq!(
        said(&t.dir, json!({"command": "relay_probe"})).await["answers"],
        true
    );
    assert_eq!(relay.lines.load(Ordering::SeqCst), 1);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_gateway_whose_place_was_taken_waits_a_minute() {
    let t = paired(now());
    let relay = fake(2, None, true).await;
    relay_link::set(&t.open(), &relay.url, HOME_TOKEN, "test", now()).unwrap();
    always::on(&t.open(), "test", now()).unwrap();
    service(&t);
    for _ in 0..100 {
        if relay.lines.load(Ordering::SeqCst) > 0 {
            break;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    // A device marked used changes the store, and is no reason to try again.
    pair(&t.open(), "bob-desktop", &device_key(), now());
    tokio::time::sleep(Duration::from_millis(3500)).await;
    assert_eq!(relay.lines.load(Ordering::SeqCst), 1);
    let status = away::status(&t.open(), now()).unwrap();
    assert_eq!(status["service"]["last_error_kind"], "replaced");
}
