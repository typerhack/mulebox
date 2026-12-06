//! A device joined to its home: messages passed whole, the inner TLS end to end through the
//! relay, a revoked device cut off mid-stream, and every way a pair ends.

mod common;

use std::io::{Read as _, Write as _};
use std::time::Duration;

use common::{Ws, close_code, connect, home, join, list, next, read_json, start};
use futures_util::SinkExt as _;
use mulebox_relay::token::{self, Kind};
use mulebox_relay::wire::{FromHome, ToHome, close};
use mulebox_tls::{Algorithm, GATEWAY_NAME, Key, MAX_LEAF_DAYS, Role, TrustRoot};
use rustls::pki_types::ServerName;
use rustls::{ClientConnection, Connection, ServerConnection};
use tokio_tungstenite::tungstenite::Message;

#[tokio::test]
async fn messages_pass_whole_and_in_order_both_ways() {
    let relay = start(|_| {}).await;
    let mut control = home(&relay).await;
    let device = token::generate(Kind::Device);
    list(&mut control, &[("d1", &device)]).await;
    let (mut dev, mut gate) = join(&relay, &mut control, &device).await;
    let big = vec![7u8; 256 * 1024];
    for body in [b"one".to_vec(), big.clone(), b"three".to_vec()] {
        dev.send(Message::binary(body.clone())).await.unwrap();
        assert_eq!(next(&mut gate).await, Some(Message::binary(body)));
    }
    gate.send(Message::binary(b"back".to_vec())).await.unwrap();
    assert_eq!(
        next(&mut dev).await,
        Some(Message::binary(b"back".to_vec()))
    );
    gate.close(None).await.unwrap();
    assert_eq!(close_code(&mut dev).await, Some(close::PEER_GONE));
}

/// Moves what `tls` has to send over `ws`.
async fn flush(tls: &mut Connection, ws: &mut Ws, seen: &mut Vec<u8>) {
    while tls.wants_write() {
        let mut bytes = Vec::new();
        tls.write_tls(&mut bytes).unwrap();
        seen.extend_from_slice(&bytes);
        ws.send(Message::binary(bytes)).await.unwrap();
    }
}

/// Feeds `tls` what came over `ws` until nothing more comes for a moment.
async fn feed(tls: &mut Connection, ws: &mut Ws) {
    use futures_util::StreamExt as _;
    while let Ok(Some(Ok(Message::Binary(bytes)))) =
        tokio::time::timeout(Duration::from_millis(150), ws.next()).await
    {
        let mut rest = &bytes[..];
        while !rest.is_empty() {
            tls.read_tls(&mut rest).unwrap();
        }
        tls.process_new_packets().expect("the inner TLS holds");
    }
}

#[tokio::test]
async fn the_inner_tls_runs_end_to_end_and_the_relay_carries_only_its_records() {
    let now = time::OffsetDateTime::now_utc();
    let root = TrustRoot::generate(Key::generate(Algorithm::Ed25519).unwrap(), now).unwrap();
    let gateway_key = Key::generate(Algorithm::Ed25519).unwrap();
    let device_key = Key::generate(Algorithm::Ed25519).unwrap();
    let issue = |role, key: &Key| {
        root.issue(role, "test", &key.public(), MAX_LEAF_DAYS, now)
            .unwrap()
    };
    let server = mulebox_tls::server_config(
        root.cert(),
        issue(Role::Gateway, &gateway_key),
        gateway_key.der(),
    )
    .unwrap();
    let client = mulebox_tls::client_config(
        root.cert(),
        gateway_key.fingerprint(),
        issue(Role::Device, &device_key),
        device_key.der(),
    )
    .unwrap();
    let name = ServerName::try_from(GATEWAY_NAME).unwrap();
    let mut c = Connection::Client(ClientConnection::new(client, name).unwrap());
    let mut s = Connection::Server(ServerConnection::new(server).unwrap());

    let relay = start(|_| {}).await;
    let mut control = home(&relay).await;
    let device = token::generate(Kind::Device);
    list(&mut control, &[("d1", &device)]).await;
    let (mut dev, mut gate) = join(&relay, &mut control, &device).await;
    let (mut up, mut down) = (Vec::new(), Vec::new());
    for _ in 0..10 {
        flush(&mut c, &mut dev, &mut up).await;
        feed(&mut s, &mut gate).await;
        flush(&mut s, &mut gate, &mut down).await;
        feed(&mut c, &mut dev).await;
        if !c.is_handshaking() && !s.is_handshaking() {
            break;
        }
    }
    mulebox_tls::check_session(&c).unwrap();
    assert_eq!(
        mulebox_tls::peer_fingerprint(&s).unwrap(),
        device_key.fingerprint()
    );
    let secret = b"the plan nobody on the path may read";
    c.writer().write_all(secret).unwrap();
    flush(&mut c, &mut dev, &mut up).await;
    feed(&mut s, &mut gate).await;
    let mut got = vec![0u8; secret.len()];
    s.reader().read_exact(&mut got).unwrap();
    assert_eq!(&got, secret);
    assert!(!up.windows(secret.len()).any(|w| w == secret));
}

#[tokio::test]
async fn a_device_listed_out_is_cut_off_mid_stream() {
    let relay = start(|_| {}).await;
    let mut control = home(&relay).await;
    let (keep, revoked) = (token::generate(Kind::Device), token::generate(Kind::Device));
    list(&mut control, &[("d1", &keep), ("d2", &revoked)]).await;
    let (mut dev, mut gate) = join(&relay, &mut control, &revoked).await;
    let (mut other, _other_gate) = join(&relay, &mut control, &keep).await;
    dev.send(Message::binary(b"log line".to_vec()))
        .await
        .unwrap();
    assert!(next(&mut gate).await.is_some());
    list(&mut control, &[("d1", &keep)]).await;
    assert_eq!(close_code(&mut dev).await, Some(close::REVOKED));
    assert_eq!(close_code(&mut gate).await, Some(close::REVOKED));
    assert_eq!(
        connect(relay.addr, &revoked, None, &[]).await.err(),
        Some(404)
    );
    other
        .send(Message::binary(b"still here".to_vec()))
        .await
        .unwrap();
}

#[tokio::test]
async fn a_device_its_home_does_not_take_gets_503() {
    let relay = start(|s| s.accept_wait_s = 1).await;
    let mut control = home(&relay).await;
    let device = token::generate(Kind::Device);
    list(&mut control, &[("d1", &device)]).await;
    // no accept within the wait
    let (addr, t) = (relay.addr, device.clone());
    let waiting = tokio::spawn(async move { connect(addr, &t, None, &[]).await });
    let ToHome::Incoming { from, .. } = read_json(&mut control).await else {
        panic!()
    };
    assert_eq!(from, "127.0.0.1");
    assert_eq!(waiting.await.unwrap().err(), Some(503));
    // turned away at once
    let started = std::time::Instant::now();
    let (addr, t) = (relay.addr, device.clone());
    let waiting = tokio::spawn(async move { connect(addr, &t, None, &[]).await });
    let ToHome::Incoming { id, .. } = read_json(&mut control).await else {
        panic!()
    };
    common::send_json(&mut control, &FromHome::Refuse { id }).await;
    assert_eq!(waiting.await.unwrap().err(), Some(503));
    assert!(started.elapsed() < Duration::from_millis(900));
}

#[tokio::test]
async fn text_or_an_oversized_message_on_a_pair_ends_it() {
    let relay = start(|_| {}).await;
    let mut control = home(&relay).await;
    let device = token::generate(Kind::Device);
    list(&mut control, &[("d1", &device)]).await;
    let (mut dev, mut gate) = join(&relay, &mut control, &device).await;
    dev.send(Message::text("hello")).await.unwrap();
    assert_eq!(close_code(&mut dev).await, Some(close::POLICY));
    assert_eq!(close_code(&mut gate).await, Some(close::PEER_GONE));
    let (mut dev, mut gate) = join(&relay, &mut control, &device).await;
    let _ = dev.send(Message::binary(vec![0u8; 256 * 1024 + 1])).await;
    assert_eq!(close_code(&mut gate).await, Some(close::PEER_GONE));
}

#[tokio::test]
async fn a_quiet_pair_is_closed_as_idle() {
    let relay = start(|s| {
        s.idle_s = 2;
        s.ping_s = 1;
    })
    .await;
    let mut control = home(&relay).await;
    let device = token::generate(Kind::Device);
    list(&mut control, &[("d1", &device)]).await;
    let (mut dev, _gate) = join(&relay, &mut control, &device).await;
    assert_eq!(close_code(&mut dev).await, Some(close::IDLE));
}
