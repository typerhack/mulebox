//! A session is alive only by what its device sends: never by a write that only a buffer, or a
//! relay that goes on reading, took (docs/design.md, Speed). A busy device on a slow line keeps
//! its session all the same.

mod common;

use std::sync::atomic::Ordering;
use std::time::{Duration, Instant};

use common::serve::{World, requests_log, rpc_line};
use common::tamper;
use mulebox_gateway::{admin, now};
use mulebox_remote::device::{self, Remote};
use mulebox_remote::dial;
use mulebox_remote::frames::{self, Exit, Frame, Kind, Open};
use mulebox_remote::wsio::WsIo;
use rustls::pki_types::ServerName;
use serde_json::{Value, json};
use tokio::io::{AsyncWriteExt as _, copy, sink, split};

const SILENCE: Duration = Duration::from_secs(3);

/// Opens an `rpc` request of `kind` with `body`, its input ended.
async fn ask(session: &mut Remote, kind: &str, body: &Value) {
    let open = Open {
        op: "rpc".into(),
        args: vec![],
    };
    for frame in [
        Frame::json(Kind::Open, &open),
        Frame::new(Kind::Data, rpc_line(kind, body)),
        Frame::new(Kind::End, Vec::new()),
    ] {
        session.send(&frame).await.unwrap();
    }
}

fn ends(world: &World) -> Vec<String> {
    requests_log(&world.store.dir)
        .iter()
        .filter(|l| l["event"] == "session_end")
        .map(|l| l["error"].as_str().unwrap_or_default().to_owned())
        .collect()
}

#[tokio::test(flavor = "multi_thread")]
async fn a_relay_that_drains_the_output_does_not_keep_a_gone_devices_session() {
    let world = World::start_with("drain", true, SILENCE).await;
    let (middle, mode) = tamper::start(world.relay).await;
    let mut session = device::connect(world.credentials(middle)).await.unwrap();
    ask(&mut session, "watch", &json!({"job_id": "job-1"})).await;
    let first = session.read_frame().await.unwrap().unwrap();
    assert_eq!(first.body, b"tick\n");
    // The device is gone; the middle still takes the lines, one every 50 ms.
    mode.store(tamper::DRAIN, Ordering::SeqCst);
    let gone = Instant::now();
    while world.seen.lock().unwrap().closed == 0 {
        assert!(
            gone.elapsed() < SILENCE * 4,
            "the session outlived its device, its output still being taken"
        );
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    assert!(gone.elapsed() >= SILENCE / 2, "ended for another reason");
    while ends(&world).is_empty() && gone.elapsed() < SILENCE * 8 {
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    assert_eq!(ends(&world), ["nothing heard for 3 s"]);
}

#[tokio::test(flavor = "multi_thread")]
async fn a_long_download_over_a_slow_line_keeps_its_session() {
    const BYTES: usize = 4_000_000; // about 10 s on the slow line, over three silences
    let world = World::start_with("slow", true, SILENCE).await;
    let (middle, mode) = tamper::start(world.relay).await;
    let mut session = device::connect(world.credentials(middle)).await.unwrap();
    mode.store(tamper::SLOW, Ordering::SeqCst);
    let started = Instant::now();
    ask(
        &mut session,
        "logs",
        &json!({"job_id": "job-1", "bytes": BYTES}),
    )
    .await;
    let mut got = 0;
    let mut ping = tokio::time::interval(SILENCE / 3);
    let exit: Exit = loop {
        tokio::select! {
            _ = ping.tick() => session.send(&Frame::new(Kind::Ping, Vec::new())).await.unwrap(),
            frame = session.read_frame() => {
                let frame = frame.unwrap().unwrap_or_else(|| {
                    panic!("ended after {got} bytes: {:?}", ends(&world))
                });
                match frame.kind {
                    Kind::Data => got += frame.body.len(),
                    Kind::Exit => break frame.parse().unwrap(),
                    _ => {}
                }
            }
        }
    };
    assert_eq!((exit.code, got), (0, BYTES));
    assert!(
        started.elapsed() > SILENCE * 2,
        "not slow enough to prove it"
    );
}

#[tokio::test(flavor = "multi_thread")]
async fn a_device_flooding_pings_is_cut_off_once_revoked() {
    let world = World::start("flood", true).await;
    // The inner TLS by hand, to write pings many at a time: there are always more waiting.
    let creds = world.credentials(world.relay);
    let ws = dial::dial(&creds.relay, &creds.token, None).await.unwrap();
    let config =
        mulebox_tls::client_config(&creds.root, creds.gateway_pin, creds.cert, creds.key).unwrap();
    let tls = tokio_rustls::TlsConnector::from(config)
        .connect(
            ServerName::try_from(mulebox_tls::GATEWAY_NAME).unwrap(),
            WsIo::new(ws),
        )
        .await
        .unwrap();
    let (mut from, mut to) = split(tls);
    tokio::spawn(async move { copy(&mut from, &mut sink()).await });
    let ping = frames::encode(&Frame::new(Kind::Ping, Vec::new())).unwrap();
    let many = ping.repeat(20_000);
    tokio::spawn(async move { while to.write_all(&many).await.is_ok() {} });
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert_eq!(ends(&world), [""; 0]);
    admin::revoke(&world.store(), "alice-laptop", "test", now()).unwrap();
    // The store is read every second. The relay drops the pair a second after the revoke too:
    // the reason tells which of the two ended it.
    let revoked = Instant::now();
    while ends(&world).is_empty() && revoked.elapsed() < Duration::from_secs(10) {
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    let why = ends(&world);
    assert!(
        why.len() == 1 && why[0].ends_with("[remote.revoked]"),
        "{why:?}"
    );
    assert!(revoked.elapsed() < Duration::from_secs(4));
}

#[tokio::test(flavor = "multi_thread")]
async fn a_revoke_stops_the_request_while_a_write_waits() {
    let (world, stalled) = World::start_stalling("stall").await;
    let mut session = world.session().await;
    // Far more than the buffers on the way: with the line stalled, a write waits.
    let body = json!({"job_id": "job-1", "bytes": 60_000_000});
    ask(&mut session, "logs", &body).await;
    session.read_frame().await.unwrap().unwrap();
    stalled.store(true, Ordering::SeqCst);
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert_eq!(world.seen.lock().unwrap().closed, 0);
    admin::revoke(&world.store(), "alice-laptop", "test", now()).unwrap();
    // Not even the relay hears of it, so nothing but the gateway itself can end this.
    let revoked = Instant::now();
    while world.seen.lock().unwrap().closed == 0 {
        assert!(
            revoked.elapsed() < Duration::from_secs(4),
            "a revoked device's request runs on"
        );
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    while ends(&world).is_empty() && revoked.elapsed() < Duration::from_secs(15) {
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    let why = ends(&world);
    assert!(
        why.len() == 1 && why[0].ends_with("[remote.revoked]"),
        "{why:?}"
    );
}

/// The node answers whether it can only after the revoke: at once, before the gateway has read
/// its store again (a second at most), or well after.
#[tokio::test(flavor = "multi_thread")]
async fn an_upgrade_of_a_device_revoked_meanwhile_is_neither_confirmed_nor_passed_on() {
    for (tag, answers_after) in [("up-soon", 0), ("up-late", 2500)] {
        let world = World::start(tag, true).await;
        world.seen.lock().unwrap().hold_check = true;
        let mut session = world.session().await;
        let code = common::app_code(&world.store(), now() + 30);
        let body =
            json!({"action": "release", "version": "1.160.0", "node": "build-1", "code": code});
        ask(&mut session, "upgrade", &body).await;
        while world.seen.lock().unwrap().headers.is_empty() {
            tokio::time::sleep(Duration::from_millis(5)).await;
        }
        admin::revoke(&world.store(), "alice-laptop", "test", now()).unwrap();
        tokio::time::sleep(Duration::from_millis(answers_after)).await;
        if answers_after > 0 {
            assert_eq!(ends(&world).len(), 1, "it waited for the node's answer");
        }
        world.seen.lock().unwrap().hold_check = false;
        tokio::time::sleep(Duration::from_millis(1500)).await;
        let asked = world.seen.lock().unwrap().headers.len();
        assert_eq!(asked, 1, "{tag}: the check alone reached the node");
        let events = common::audit_events(&world.store());
        assert!(!events.iter().any(|e| e == "upgrade_asked"), "{events:?}");
        assert!(ends(&world)[0].ends_with("[remote.revoked]"));
    }
}
