//! The gateway's service on the whole path in this process: device, relay, gateway, and a
//! stand-in for the coordinator's remote entry (common/serve.rs).

mod common;

use std::sync::atomic::Ordering;
use std::time::Duration;

use common::serve::{World, call, requests_log, rpc_line};
use common::tamper;
use mulebox_gateway::{admin, away, limits, now};
use mulebox_remote::device::{self, CallError};
use mulebox_remote::dial::DialError;
use mulebox_remote::frames::Open;
use serde_json::{Value, json};

#[tokio::test(flavor = "multi_thread")]
async fn a_request_reaches_the_entry_as_the_device_its_certificate_names() {
    let world = World::start("pass", true).await;
    let mut session = world.session().await;
    let line = rpc_line(
        "status",
        &json!({"job_id": "job-1", "client": "someone-else"}),
    );
    let (out, exit) = call(&mut session, "rpc", &[], &line).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let echoed: Value = serde_json::from_slice(&out).unwrap();
    let header = &echoed["header"];
    assert_eq!(header["device"], "alice-laptop");
    assert_eq!(header["fingerprint"], world.paired["fingerprint"]);
    assert_eq!(header["projects"], json!(["example-app"]));
    assert_eq!(header["compose_projects"], json!([]));
    assert_eq!(header["queued_jobs"], 20);
    // A second request on the same session, an upload with its bytes.
    let digest = "a".repeat(64);
    let (out, exit) = call(
        &mut session,
        "rpc-upload",
        &["job-1", &digest],
        &vec![7; 300_000],
    )
    .await;
    assert_eq!(exit.code, 0);
    assert_eq!(
        serde_json::from_slice::<Value>(&out).unwrap()["input"],
        300_000
    );
    let log = requests_log(&world.store.dir);
    let requests: Vec<_> = log.iter().filter(|l| l["event"] == "request").collect();
    assert_eq!(requests[0]["message"], "status");
    assert_eq!(requests[0]["project"], "example-app");
    assert_eq!(requests[1]["digest"], digest.as_str());
    assert!(log.iter().any(|l| l["event"] == "session_open"));
    let text = std::fs::read_to_string(world.store.dir.join("requests.jsonl")).unwrap();
    assert!(!text.contains(world.paired["relay_token"].as_str().unwrap()));
}

#[tokio::test(flavor = "multi_thread")]
async fn a_request_line_over_one_frame_reaches_the_entry_whole() {
    let world = World::start("long", true).await;
    let mut session = world.session().await;
    // As a node's part of a file taken back: 512 KB as base64 (worker/take_back.py).
    let line = rpc_line(
        "status",
        &json!({"job_id": "job-1", "data": "x".repeat(700_000)}),
    );
    let (out, exit) = call(&mut session, "rpc", &[], &line).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let echoed: Value = serde_json::from_slice(&out).unwrap();
    assert_eq!(echoed["input"], line.len());
}

#[tokio::test(flavor = "multi_thread")]
async fn what_is_not_open_from_away_never_reaches_the_node() {
    let world = World::start("deny", true).await;
    let mut session = world.session().await;
    for (op, args, input) in [
        ("shell", vec![], Vec::new()),
        ("rpc-download", vec!["job-1"], Vec::new()),
        ("rpc-upload", vec!["job 1;rm", "x"], Vec::new()),
        ("rpc", vec![], rpc_line("drain", &json!({"seconds": 60}))),
        (
            "rpc",
            vec![],
            rpc_line("node_settings", &json!({"worker": "build-1", "slots": 9})),
        ),
        ("rpc", vec![], b"not json\n".to_vec()),
    ] {
        let (_, exit) = call(&mut session, op, &args, &input).await;
        assert_eq!(exit.code, 4, "{op}");
        let code = exit.error.unwrap();
        assert!(
            ["remote.not_allowed", "remote.request_invalid"].contains(&code.as_str()),
            "{code}"
        );
    }
    assert_eq!(world.seen.lock().unwrap().headers.len(), 0);
    // The session still serves what is open.
    let (_, exit) = call(&mut session, "rpc", &[], &rpc_line("queue", &json!({}))).await;
    assert_eq!(exit.code, 0);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_dashboard_page_asks_only_what_it_may() {
    let world = World::start("board", true).await;
    let mut session = world.session().await;
    for action in ["live", "log", "job", "history"] {
        let line = rpc_line("board", &json!({"action": action, "job_id": "job-1"}));
        let (_, exit) = call(&mut session, "rpc", &[], &line).await;
        assert_eq!(exit.code, 0, "{action}: {exit:?}");
    }
    for body in [
        json!({"action": "settings"}),
        json!({}),
        json!({"action": 1}),
    ] {
        let line = rpc_line("board", &body);
        let (out, exit) = call(&mut session, "rpc", &[], &line).await;
        assert!(out.is_empty(), "{body} reached the node");
        assert_eq!(exit.error.as_deref(), Some("remote.not_allowed"));
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn a_device_over_its_limit_is_refused_until_it_gives_one_back() {
    let world = World::start("limit", true).await;
    let store = world.store();
    let lower = limits::merged(&store, &json!({"watches": 1})).unwrap();
    limits::set(&store, lower, "test", now()).unwrap();
    tokio::time::sleep(Duration::from_millis(1500)).await; // the service reads it
    let creds = world.credentials(world.relay);
    let mut first = device::connect(creds).await.unwrap();
    let watching = tokio::spawn(async move {
        let open = Open {
            op: "rpc".into(),
            args: vec![],
        };
        let (tx, rx) = tokio::io::duplex(1024);
        let mut tx = tx;
        tokio::io::AsyncWriteExt::write_all(
            &mut tx,
            &rpc_line("watch", &json!({"job_id": "job-1"})),
        )
        .await
        .unwrap();
        let result = first
            .call(&open, rx, tokio::io::sink(), tokio::io::sink())
            .await;
        drop(tx);
        result
    });
    tokio::time::sleep(Duration::from_millis(500)).await;
    let mut second = world.session().await;
    let (_, exit) = call(
        &mut second,
        "rpc",
        &[],
        &rpc_line("watch", &json!({"job_id": "job-1"})),
    )
    .await;
    assert_eq!(exit.error.as_deref(), Some("remote.limit"), "{exit:?}");
    watching.abort();
    let _ = watching.await;
    tokio::time::sleep(Duration::from_millis(500)).await;
    let (_, exit) = call(&mut second, "rpc", &[], &rpc_line("status", &json!({}))).await;
    assert_eq!(exit.code, 0);
}

#[tokio::test(flavor = "multi_thread")]
async fn an_upload_that_resumes_is_held_to_the_limit_as_a_whole() {
    let world = World::start("resume", true).await;
    let store = world.store();
    let lower = limits::merged(&store, &json!({"upload_bytes": 1000})).unwrap();
    limits::set(&store, lower, "test", now()).unwrap();
    tokio::time::sleep(Duration::from_millis(1500)).await; // the service reads it
    let mut session = world.session().await;
    let sha = "ab".repeat(32);
    // Each stream would send little, but the whole it names is over the limit.
    let (_, exit) = call(
        &mut session,
        "rpc-upload-resume",
        &["job-1", &sha, "5000", "0"],
        b"x",
    )
    .await;
    assert_eq!(exit.error.as_deref(), Some("remote.limit"), "{exit:?}");
    assert_eq!(world.seen.lock().unwrap().headers.len(), 0);
    let (_, exit) = call(
        &mut session,
        "rpc-upload-resume",
        &["job-1", &sha, "900", "0"],
        b"x",
    )
    .await;
    assert_ne!(exit.error.as_deref(), Some("remote.limit"), "{exit:?}");
    assert_eq!(world.seen.lock().unwrap().headers.len(), 1);
    // A delta that resumes names its whole size in its fourth word.
    let (_, exit) = call(
        &mut session,
        "rpc-upload-delta-resume",
        &["job-1", &sha, &sha, "5000", "0"],
        b"x",
    )
    .await;
    assert_eq!(exit.error.as_deref(), Some("remote.limit"), "{exit:?}");
    assert_eq!(world.seen.lock().unwrap().headers.len(), 1);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_revoked_device_is_cut_off_mid_stream_and_its_request_closed() {
    let world = World::start("revoke", true).await;
    let mut session = world.session().await;
    let store_dir = world.store.dir.clone();
    let revoke = tokio::spawn(async move {
        tokio::time::sleep(Duration::from_millis(700)).await;
        let store = mulebox_gateway::store::Store::open(&store_dir).unwrap();
        admin::revoke(&store, "alice-laptop", "test", now()).unwrap();
    });
    let open = Open {
        op: "rpc".into(),
        args: vec![],
    };
    let (mut tx, rx) = tokio::io::duplex(1024);
    tokio::io::AsyncWriteExt::write_all(&mut tx, &rpc_line("watch", &json!({"job_id": "job-1"})))
        .await
        .unwrap();
    let started = std::time::Instant::now();
    let mut out = Vec::new();
    let ended = session.call(&open, rx, &mut out, tokio::io::sink()).await;
    revoke.await.unwrap();
    // The gateway's Bye reaches the device before the relay closes the pair, as the token is
    // listed out only a second later (control.rs, BYE_GRACE).
    match ended {
        Err(CallError::Bye(bye)) => assert_eq!(bye.error, "remote.revoked"),
        other => panic!("not cut off with a Bye saying why: {other:?}"),
    }
    assert!(started.elapsed() < Duration::from_secs(4));
    assert!(
        String::from_utf8_lossy(&out).contains("tick"),
        "it streamed first"
    );
    // Closed within a moment; waited for, not slept on, as CI runners are slow at times.
    let waited = std::time::Instant::now();
    while world.seen.lock().unwrap().closed == 0 && waited.elapsed() < Duration::from_secs(5) {
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    assert_eq!(
        world.seen.lock().unwrap().closed,
        1,
        "the entry's request was closed"
    );
    drop(tx);
    // And it cannot come back: its token is listed out (a second after, control.rs BYE_GRACE).
    tokio::time::sleep(Duration::from_millis(1500)).await;
    match device::connect(world.credentials(world.relay)).await {
        Err(CallError::Dial(DialError::Status(404))) => {}
        Err(e) => panic!("refused, but not as listed out: {e}"),
        Ok(_) => panic!("a revoked device got a session"),
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn with_away_mode_off_the_gateway_holds_no_connection() {
    let world = World::start("away", false).await;
    tokio::time::sleep(Duration::from_millis(1500)).await;
    assert!(matches!(
        device::connect(world.credentials(world.relay)).await,
        Err(CallError::Dial(DialError::Status(404)))
    ));
    away::on(&world.store(), Some(600), "test", now()).unwrap();
    world.wait_connected().await;
    let mut session = world.session().await;
    let (_, exit) = call(&mut session, "rpc", &[], &rpc_line("queue", &json!({}))).await;
    assert_eq!(exit.code, 0);
    away::off(&world.store(), "test", now()).unwrap();
    let mut out = Vec::new();
    let open = Open {
        op: "rpc".into(),
        args: vec![],
    };
    let mut input: &[u8] = b"";
    tokio::time::sleep(Duration::from_millis(1500)).await;
    match session
        .call(&open, &mut input, &mut out, tokio::io::sink())
        .await
    {
        Err(CallError::Bye(bye)) => assert_eq!(bye.error, "remote.away_off"),
        Err(CallError::Broken(_)) => {} // ended before the request could be read
        other => panic!("away off left the session open: {other:?}"),
    }
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_that_changes_or_adds_bytes_breaks_the_inner_tls() {
    let world = World::start("tamper", true).await;
    let (cheat, mode) = tamper::start(world.relay).await;
    // Changed in the handshake: no session at all.
    mode.store(tamper::FLIP, Ordering::SeqCst);
    assert!(matches!(
        device::connect(world.credentials(cheat)).await,
        Err(CallError::Tls(_) | CallError::Broken(_))
    ));
    // Changed, then added, after a session began: the request never reaches the node.
    for cheat_by in [tamper::FLIP, tamper::INJECT] {
        mode.store(tamper::PASS, Ordering::SeqCst);
        let mut session = device::connect(world.credentials(cheat)).await.unwrap();
        let (_, exit) = call(&mut session, "rpc", &[], &rpc_line("queue", &json!({}))).await;
        assert_eq!(exit.code, 0);
        let before = world.seen.lock().unwrap().headers.len();
        mode.store(cheat_by, Ordering::SeqCst);
        let open = Open {
            op: "rpc".into(),
            args: vec![],
        };
        let line = rpc_line("cancel", &json!({"job_id": "job-1"}));
        let got = session
            .call(&open, line.as_slice(), tokio::io::sink(), tokio::io::sink())
            .await;
        assert!(got.is_err(), "a changed stream was taken: {got:?}");
        tokio::time::sleep(Duration::from_millis(300)).await;
        assert_eq!(world.seen.lock().unwrap().headers.len(), before);
    }
    let log = requests_log(&world.store.dir);
    assert!(log.iter().any(|l| l["event"] == "session_refused"));
}

#[tokio::test(flavor = "multi_thread")]
async fn a_project_off_the_list_takes_one_code_from_away_then_none() {
    let world = World::start("projects", true).await;
    let mut session = world.session().await;
    let submit = |code: Option<String>| {
        let mut body = json!({"project": "vacation", "job": "check"});
        if let Some(code) = code {
            body["project_code"] = json!(code);
        }
        rpc_line("submit", &body)
    };
    let (_, exit) = call(&mut session, "rpc", &[], &submit(None)).await;
    assert_eq!(
        exit.error.as_deref(),
        Some("remote.code_needed"),
        "{exit:?}"
    );
    assert_eq!(world.seen.lock().unwrap().headers.len(), 0);
    // The code of the next step: the pairing used this one.
    let code = common::app_code(&world.store(), now() + 30);
    let (out, exit) = call(&mut session, "rpc", &[], &submit(Some(code))).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let echoed: Value = serde_json::from_slice(&out).unwrap();
    assert_eq!(
        echoed["header"]["projects"],
        json!(["example-app", "vacation"])
    );
    let first = echoed["first"].as_str().unwrap();
    assert!(
        !first.contains("project_code"),
        "the code never reaches the node: {first}"
    );
    assert!(first.contains("vacation"));
    let (out, exit) = call(&mut session, "rpc", &[], &submit(None)).await;
    assert_eq!(exit.code, 0, "on the list now, no code: {exit:?}");
    let echoed: Value = serde_json::from_slice(&out).unwrap();
    assert_eq!(
        echoed["header"]["projects"],
        json!(["example-app", "vacation"])
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn an_upgrade_from_away_is_checked_then_takes_one_code_which_never_reaches_the_node() {
    let world = World::start("upgrade", true).await;
    let mut session = world.session().await;
    let release = |version: &str, code: &str| {
        rpc_line(
            "upgrade",
            &json!({"action": "release", "version": version, "node": "build-1", "code": code}),
        )
    };
    let (_, exit) = call(&mut session, "rpc", &[], &release("1.160.0", "")).await;
    assert_eq!(
        exit.error.as_deref(),
        Some("remote.code_needed"),
        "{exit:?}"
    );
    assert_eq!(
        world.seen.lock().unwrap().headers.len(),
        1,
        "the check alone"
    );
    let code = common::app_code(&world.store(), now() + 30);
    let (_, exit) = call(&mut session, "rpc", &[], &release("9.9.9", &code)).await;
    assert_eq!(exit.error.as_deref(), Some("upgrade.not_newer"), "{exit:?}");
    // That code was not spent on a node that cannot: it still serves.
    let (out, exit) = call(&mut session, "rpc", &[], &release("1.160.0", &code)).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let echoed: Value = serde_json::from_slice(&out).unwrap();
    let first = echoed["first"].as_str().unwrap();
    assert!(
        !first.contains(&code) && !first.contains("\"code\""),
        "{first}"
    );
    assert!(first.contains("\"worker\":\"build-1\"") && first.contains("1.160.0"));
    let audit = world
        .store()
        .read("audit.jsonl")
        .unwrap()
        .unwrap_or_default();
    assert!(
        audit
            .lines()
            .any(|l| l.contains("\"upgrade_asked\"") && l.contains("upgrade build-1 to 1.160.0")),
        "{audit}"
    );
    let (_, exit) = call(
        &mut session,
        "rpc",
        &[],
        &rpc_line(
            "upgrade",
            &json!({"action": "queue", "worker": "build-1", "version": "1.160.0"}),
        ),
    )
    .await;
    assert_eq!(
        exit.error.as_deref(),
        Some("remote.request_invalid"),
        "{exit:?}"
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn remote_access_is_read_and_changed_here_and_nothing_reaches_the_node() {
    let world = World::start("own", true).await;
    let mut session = world.session().await;
    let read = rpc_line("remote_read", &json!({"dev_machine": {"client": "alice"}}));
    let (out, exit) = call(&mut session, "rpc", &[], &read).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let said: Value = serde_json::from_slice(&out).unwrap();
    assert_eq!(
        (&said["type"], &said["request_id"], &said["v"]),
        (&json!("remote_read_ok"), &json!("req-1"), &json!(1))
    );
    assert_eq!(said["body"]["device"]["name"], "alice-laptop");
    assert_eq!(said["body"]["sessions"].as_array().unwrap().len(), 1);
    assert!(said["body"]["relays"][0]["connected_since"].is_i64());

    let code = common::app_code(&world.store(), now() + 30);
    let compose = json!({"change": "compose_on", "project": "example-app", "code": code});
    let change = rpc_line("remote_change", &compose);
    let mut padded = compose.clone();
    padded["dev_machine"] = json!({"client": "x".repeat(9000)});
    let mut twice = change.clone();
    twice.extend_from_slice(&change);
    for refused in [rpc_line("remote_change", &padded), twice] {
        let (out, exit) = call(&mut session, "rpc", &[], &refused).await;
        assert_eq!(exit.error.as_deref(), Some("remote.request_invalid"));
        assert_eq!(out, b"");
    }
    let (out, exit) = call(&mut session, "rpc", &[], &change).await;
    assert_eq!(exit.code, 0, "the code was not used up: {exit:?}");
    let said: Value = serde_json::from_slice(&out).unwrap();
    assert_eq!(
        said["body"],
        json!({"change": "compose_on", "changed": true, "ends": false})
    );
    assert_eq!(
        world.seen.lock().unwrap().headers.len(),
        0,
        "none passed on"
    );
    let logs = std::fs::read_to_string(world.store.dir.join("requests.jsonl")).unwrap();
    assert!(logs.contains("remote_change") && !logs.contains(&code));

    // Its answer comes before the session it ends.
    let lock = rpc_line("remote_change", &json!({"change": "lock"}));
    let (out, exit) = call(&mut session, "rpc", &[], &lock).await;
    assert_eq!(exit.code, 0, "{exit:?}");
    let said: Value = serde_json::from_slice(&out).unwrap();
    assert_eq!(said["body"]["ends"], true);
    assert_eq!(world.status()["away"], false);
    assert_eq!(
        world.status()["features"],
        json!(["remote-page-v1", "always-v1", "asks-v1"])
    );
}
