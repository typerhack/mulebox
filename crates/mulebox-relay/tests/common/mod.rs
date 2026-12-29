//! A relay in this process on a free loopback port, a home's control connection, and devices,
//! as the gateway (M27.6) and the dev machine's link (M27.7) will speak to it.

#![allow(dead_code)] // each test file uses its own part of this

use std::net::SocketAddr;
use std::os::unix::fs::PermissionsExt as _;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::Duration;

use futures_util::{SinkExt as _, StreamExt as _};
use mulebox_relay::config::Settings;
use mulebox_relay::hub::Hub;
use mulebox_relay::wire::{self, DeviceToken, FromHome, ToHome};
use mulebox_relay::{homes, server, token};
use tokio::io::{AsyncReadExt as _, AsyncWriteExt as _};
use tokio::net::{TcpListener, TcpStream};
use tokio::sync::oneshot;
use tokio_tungstenite::WebSocketStream;
use tokio_tungstenite::tungstenite::client::IntoClientRequest as _;
use tokio_tungstenite::tungstenite::http::HeaderValue;
use tokio_tungstenite::tungstenite::{Error as WsError, Message};

pub type Ws = WebSocketStream<TcpStream>;
pub const WAIT: Duration = Duration::from_secs(5);

pub struct Relay {
    pub addr: SocketAddr,
    pub state: PathBuf,
    pub home_token: String,
    _stop: oneshot::Sender<()>,
}

static NEXT: AtomicU32 = AtomicU32::new(0);

/// A relay with one home, `home-a`, its settings changed by `adjust`.
pub async fn start(adjust: impl FnOnce(&mut Settings)) -> Relay {
    let state = std::env::temp_dir().join(format!(
        "mulebox-relay-test-{}-{}",
        std::process::id(),
        NEXT.fetch_add(1, Ordering::Relaxed)
    ));
    let _ = std::fs::remove_dir_all(&state);
    std::fs::create_dir_all(&state).unwrap();
    std::fs::set_permissions(&state, std::fs::Permissions::from_mode(0o700)).unwrap();
    let home_token = homes::add(&state, "home-a", false).unwrap();
    let mut settings = Settings {
        listen: "127.0.0.1:0".parse().unwrap(),
        state: state.clone(),
        status_file: None,
        ..Settings::default()
    };
    adjust(&mut settings);
    let listener = TcpListener::bind(settings.listen).await.unwrap();
    let addr = listener.local_addr().unwrap();
    let (stop, stopped) = oneshot::channel::<()>();
    tokio::spawn(server::serve(listener, Hub::new(settings), async {
        let _ = stopped.await;
    }));
    Relay {
        addr,
        state,
        home_token,
        _stop: stop,
    }
}

/// Opens a WebSocket to the relay with `token` (and `accept`, and any extra headers); the HTTP
/// status when it is refused.
pub async fn connect(
    addr: SocketAddr,
    token: &str,
    accept: Option<&str>,
    extra: &[(&'static str, &str)],
) -> Result<Ws, u16> {
    let mut request = format!("ws://{addr}{}", wire::PATH)
        .into_client_request()
        .unwrap();
    let headers = request.headers_mut();
    headers.insert(
        "sec-websocket-protocol",
        HeaderValue::from_static(wire::PROTOCOL),
    );
    headers.insert(
        "authorization",
        HeaderValue::from_str(&format!("Bearer {token}")).unwrap(),
    );
    if let Some(id) = accept {
        headers.insert(wire::ACCEPT_HEADER, HeaderValue::from_str(id).unwrap());
    }
    for (name, value) in extra {
        headers.insert(*name, HeaderValue::from_str(value).unwrap());
    }
    let stream = TcpStream::connect(addr).await.unwrap();
    match tokio_tungstenite::client_async(request, stream).await {
        Ok((ws, response)) => {
            assert_eq!(response.headers()["sec-websocket-protocol"], wire::PROTOCOL);
            Ok(ws)
        }
        Err(WsError::Http(response)) => {
            assert!(response.body().as_ref().is_none_or(Vec::is_empty));
            Err(response.status().as_u16())
        }
        Err(e) => panic!("{e}"),
    }
}

/// A home's control connection that offers `protocols`.
pub async fn connect_as(addr: SocketAddr, token: &str, protocols: &'static str) -> Ws {
    let mut request = format!("ws://{addr}{}", wire::PATH)
        .into_client_request()
        .unwrap();
    let headers = request.headers_mut();
    headers.insert(
        "sec-websocket-protocol",
        HeaderValue::from_static(protocols),
    );
    let bearer = HeaderValue::from_str(&format!("Bearer {token}")).unwrap();
    headers.insert("authorization", bearer);
    let stream = TcpStream::connect(addr).await.unwrap();
    tokio_tungstenite::client_async(request, stream)
        .await
        .unwrap()
        .0
}

/// The status a raw request gets, and whether its answer had no body.
pub async fn raw(addr: SocketAddr, request: &str) -> (u16, bool) {
    let mut stream = TcpStream::connect(addr).await.unwrap();
    stream.write_all(request.as_bytes()).await.unwrap();
    let mut answer = String::new();
    let _ = tokio::time::timeout(WAIT, stream.read_to_string(&mut answer)).await;
    let status = answer
        .split(' ')
        .nth(1)
        .and_then(|s| s.parse().ok())
        .unwrap_or(0);
    (
        status,
        answer.ends_with("\r\n\r\n") && answer.contains("Content-Length: 0"),
    )
}

/// The next message, within [`WAIT`].
pub async fn next(ws: &mut Ws) -> Option<Message> {
    loop {
        match tokio::time::timeout(WAIT, ws.next())
            .await
            .expect("a message in time")
        {
            Some(Ok(Message::Ping(_) | Message::Pong(_))) => {}
            Some(Ok(m)) => return Some(m),
            Some(Err(_)) | None => return None,
        }
    }
}

/// The close code a connection ends with (None when it broke without one).
pub async fn close_code(ws: &mut Ws) -> Option<u16> {
    loop {
        if let Message::Close(frame) = next(ws).await? {
            return frame.map(|f| u16::from(f.code));
        }
    }
}

pub async fn send_json<T: serde::Serialize>(ws: &mut Ws, value: &T) {
    ws.send(Message::text(serde_json::to_string(value).unwrap()))
        .await
        .unwrap();
}

pub async fn read_json(ws: &mut Ws) -> ToHome {
    match next(ws).await {
        Some(Message::Text(t)) => serde_json::from_str(t.as_str()).unwrap(),
        other => panic!("not a control message: {other:?}"),
    }
}

/// The home's control connection, past its hello.
pub async fn home(relay: &Relay) -> Ws {
    let mut ws = connect(relay.addr, &relay.home_token, None, &[])
        .await
        .unwrap();
    assert!(matches!(
        read_json(&mut ws).await,
        ToHome::Hello { proto: 1, .. }
    ));
    ws
}

/// A new device token, listed (with the others given) by the home's control connection.
pub async fn list(control: &mut Ws, tokens: &[(&str, &str)]) {
    let tokens = tokens
        .iter()
        .map(|(id, t)| DeviceToken {
            id: (*id).to_owned(),
            hash: token::hash(t),
        })
        .collect();
    send_json(control, &FromHome::Devices { tokens }).await;
    tokio::time::sleep(Duration::from_millis(100)).await; // the relay takes it in
}

/// A device joined to the home: (the device's side, the home's accept side).
pub async fn join(relay: &Relay, control: &mut Ws, device_token: &str) -> (Ws, Ws) {
    let (addr, t) = (relay.addr, device_token.to_owned());
    let device = tokio::spawn(async move { connect(addr, &t, None, &[]).await });
    let ToHome::Incoming { id, .. } = read_json(control).await else {
        panic!("no incoming");
    };
    let accept = connect(relay.addr, &relay.home_token, Some(&id), &[])
        .await
        .unwrap();
    (device.await.unwrap().unwrap(), accept)
}
