//! Who gets in: a 404 for everything but a valid connection, one control connection per home, and
//! the limits of a valid token.

mod common;

use common::{close_code, connect, home, list, next, raw, read_json, start};
use mulebox_relay::homes;
use mulebox_relay::token::{self, Kind};
use mulebox_relay::wire::{self, FromHome, ToHome, close};

const UPGRADE: &str = "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: \
                       13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n";

#[tokio::test]
async fn only_a_valid_connection_gets_anything_but_an_empty_404() {
    let relay = start(|_| {}).await;
    let host = "Host: m.example.com\r\n";
    let good = format!("Authorization: Bearer {}\r\n", relay.home_token);
    let proto = "Sec-WebSocket-Protocol: mulebox-relay-1\r\n";
    for request in [
        format!("GET / HTTP/1.1\r\n{host}\r\n"),
        format!("GET /mulebox/relay HTTP/1.1\r\n{host}{good}\r\n"),
        format!("GET /mulebox/relay HTTP/1.1\r\n{host}{UPGRADE}{good}\r\n"),
        format!("GET /mulebox/relay HTTP/1.1\r\n{host}{UPGRADE}{proto}\r\n"),
        format!("GET /other HTTP/1.1\r\n{host}{UPGRADE}{proto}{good}\r\n"),
        format!("POST /mulebox/relay HTTP/1.1\r\n{host}{UPGRADE}{proto}{good}\r\n"),
        "\x16\x03\x01 not http\r\n\r\n".to_owned(),
    ] {
        assert_eq!(raw(relay.addr, &request).await, (404, true), "{request}");
    }
    let stranger = token::generate(Kind::Home);
    assert_eq!(
        connect(relay.addr, &stranger, None, &[]).await.err(),
        Some(404)
    );
    let unlisted = token::generate(Kind::Device);
    assert_eq!(
        connect(relay.addr, &unlisted, None, &[]).await.err(),
        Some(404)
    );
    assert_eq!(
        connect(relay.addr, "mbh1_short", None, &[]).await.err(),
        Some(404)
    );
}

#[tokio::test]
async fn a_second_control_connection_takes_the_first_ones_place() {
    let relay = start(|_| {}).await;
    let mut first = home(&relay).await;
    let mut second = home(&relay).await;
    assert_eq!(close_code(&mut first).await, Some(close::REPLACED));
    // the new one is the home's: a device it lists is joined through it
    let device = token::generate(Kind::Device);
    list(&mut second, &[("d1", &device)]).await;
    let (addr, t) = (relay.addr, device.clone());
    tokio::spawn(async move { connect(addr, &t, None, &[]).await });
    assert!(
        matches!(read_json(&mut second).await, ToHome::Incoming { device, .. } if device == "d1")
    );
}

#[tokio::test]
async fn a_device_of_a_home_not_connected_gets_404() {
    let relay = start(|_| {}).await;
    let mut control = home(&relay).await;
    let device = token::generate(Kind::Device);
    list(&mut control, &[("d1", &device)]).await;
    drop(control);
    tokio::time::sleep(std::time::Duration::from_millis(200)).await;
    assert_eq!(
        connect(relay.addr, &device, None, &[]).await.err(),
        Some(404)
    );
}

#[tokio::test]
async fn a_removed_home_is_refused_at_its_next_connection() {
    let relay = start(|_| {}).await;
    drop(home(&relay).await);
    homes::remove(&relay.state, "home-a").unwrap();
    assert_eq!(
        connect(relay.addr, &relay.home_token, None, &[])
            .await
            .err(),
        Some(404)
    );
}

#[tokio::test]
async fn too_many_handshakes_of_one_token_get_429() {
    let relay = start(|s| s.home_handshakes_per_minute = 2).await;
    let _a = home(&relay).await;
    let _b = home(&relay).await;
    assert_eq!(
        connect(relay.addr, &relay.home_token, None, &[])
            .await
            .err(),
        Some(429)
    );
}

#[tokio::test]
async fn an_address_that_keeps_failing_is_not_even_looked_at() {
    let relay = start(|s| s.failed_per_minute = 3).await;
    let from = [("x-real-ip", "203.0.113.9")];
    let wrong = token::generate(Kind::Home);
    for _ in 0..4 {
        assert_eq!(
            connect(relay.addr, &wrong, None, &from).await.err(),
            Some(404)
        );
    }
    let right = &relay.home_token;
    assert_eq!(
        connect(relay.addr, right, None, &from).await.err(),
        Some(404)
    );
    let elsewhere = [("x-real-ip", "203.0.113.10")];
    let mut ok = connect(relay.addr, right, None, &elsewhere).await.unwrap();
    // the hello says the address the relay saw, as the web server passed it on
    assert!(
        matches!(read_json(&mut ok).await, ToHome::Hello { from, .. } if from == "203.0.113.10")
    );
}

#[tokio::test]
async fn an_accept_names_a_device_waiting_for_its_own_home_only() {
    let relay = start(|_| {}).await;
    let _control = home(&relay).await;
    let unknown = connect(relay.addr, &relay.home_token, Some("0123abcd"), &[]).await;
    assert_eq!(unknown.err(), Some(404));
    // a device token cannot pose as an accept
    let device = token::generate(Kind::Device);
    assert_eq!(
        connect(relay.addr, &device, Some("x"), &[]).await.err(),
        Some(404)
    );
}

#[tokio::test]
async fn a_bad_device_list_closes_the_control_connection() {
    let relay = start(|s| s.max_devices = 1).await;
    let mut control = home(&relay).await;
    let (a, b) = (token::generate(Kind::Device), token::generate(Kind::Device));
    list(&mut control, &[("d1", &a), ("d2", &b)]).await;
    assert_eq!(close_code(&mut control).await, Some(close::POLICY));
    let mut control = home(&relay).await;
    common::send_json(&mut control, &serde_json::json!({"t": "nonsense"})).await;
    assert_eq!(close_code(&mut control).await, Some(close::POLICY));
}

#[tokio::test]
async fn a_token_another_home_listed_is_refused() {
    let relay = start(|_| {}).await;
    let other = homes::add(&relay.state, "home-b", false).unwrap();
    let mut a = home(&relay).await;
    let mut b = connect(relay.addr, &other, None, &[]).await.unwrap();
    let _ = next(&mut b).await;
    let device = token::generate(Kind::Device);
    list(&mut a, &[("d1", &device)]).await;
    let theirs = FromHome::Devices {
        tokens: vec![mulebox_relay::wire::DeviceToken {
            id: "mine".into(),
            hash: token::hash(&device),
        }],
    };
    common::send_json(&mut b, &theirs).await;
    assert_eq!(close_code(&mut b).await, Some(close::POLICY));
}

/// The next text message of the home's control connection, as JSON.
async fn text(ws: &mut common::Ws) -> serde_json::Value {
    let message = next(ws).await.unwrap().into_text().unwrap();
    serde_json::from_str(&message).unwrap()
}

#[tokio::test]
async fn a_home_on_version_2_hears_when_the_relay_stops_and_an_older_one_as_before() {
    let relay = start(|_| {}).await;
    mulebox_relay::until::lock(&relay.state)
        .unwrap()
        .tell("4000000000", 3_999_999_000)
        .unwrap();
    let mut older = common::connect_as(relay.addr, &relay.home_token, "mulebox-relay-1").await;
    let hello = text(&mut older).await;
    assert_eq!(hello["proto"], 1);
    assert!(hello.get("until").is_none() && hello.get("features").is_none());

    let mut home = common::connect_as(relay.addr, &relay.home_token, wire::OFFER).await;
    let hello = text(&mut home).await;
    assert_eq!(
        (&hello["proto"], &hello["until"]),
        (&2.into(), &4_000_000_000_i64.into())
    );
    // What this relay does not know is passed over, and a new end time is told while connected.
    common::send_json(&mut home, &serde_json::json!({"t": "weather"})).await;
    mulebox_relay::until::lock(&relay.state)
        .unwrap()
        .tell("no end", 1)
        .unwrap();
    let said = text(&mut home).await;
    assert_eq!(
        (&said["t"], &said["until"]),
        (&"until".into(), &serde_json::Value::Null)
    );

    let mut older = common::connect_as(relay.addr, &relay.home_token, "mulebox-relay-1").await;
    text(&mut older).await;
    common::send_json(&mut older, &serde_json::json!({"t": "weather"})).await;
    assert_eq!(close_code(&mut older).await, Some(close::POLICY));
}
