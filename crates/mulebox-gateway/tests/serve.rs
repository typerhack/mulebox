//! The gateway's service on the whole path in this process: device, relay, gateway, and a
//! stand-in for the coordinator's remote entry (common/serve.rs). What a session may ask; what stops
//! one is beside it, in `serve_ends.rs`.

mod common;

use common::serve::{World, call, requests_log, rpc_line};
use mulebox_gateway::now;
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
        json!(mulebox_gateway::remote_page::FEATURES)
    );
}
