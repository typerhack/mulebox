//! A WebSocket to the relay (protocol `mulebox-relay-1`, crates/mulebox-relay, wire.rs): its
//! address, the admission token in `Authorization`, and for a home's accept connection the waiting
//! device's id. The token is sent only to the relay's own address, never logged or shown.

use std::net::IpAddr;
use std::time::Duration;

use mulebox_relay::wire;
use rustls::pki_types::ServerName;
use tokio::net::TcpStream;
use tokio_tungstenite::WebSocketStream;
use tokio_tungstenite::tungstenite::client::IntoClientRequest as _;
use tokio_tungstenite::tungstenite::http::HeaderValue;
use tokio_tungstenite::tungstenite::protocol::WebSocketConfig;
use tokio_tungstenite::tungstenite::{self, Error as WsError};

use crate::outer::{self, Outer};

pub type Ws = WebSocketStream<Outer>;

/// How long a connection to the relay may take, the outer TLS and the upgrade included.
pub const CONNECT_TIMEOUT: Duration = Duration::from_secs(15);

#[derive(Debug)]
pub enum DialError {
    /// The address is not one the relay can have.
    Url(String),
    /// No connection: the network, DNS, the outer TLS.
    Unreachable(String),
    /// The relay answered with this HTTP status: 404 (no such token, or its home is not
    /// connected), 429 (over its limits), 503 (the home did not take it).
    Status(u16),
    /// It answered, but not as a relay.
    Protocol(String),
}

impl std::fmt::Display for DialError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Url(e) => write!(f, "the relay's address: {e}"),
            Self::Unreachable(e) => write!(f, "the relay cannot be reached: {e}"),
            Self::Status(code) => write!(f, "the relay answered {code}"),
            Self::Protocol(e) => write!(f, "the relay did not answer as one: {e}"),
        }
    }
}

impl std::error::Error for DialError {}

/// A relay's address, parsed.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Target {
    pub tls: bool,
    pub host: String,
    pub port: u16,
    pub url: String,
}

/// `wss://<name>[:port][/mulebox/relay]`, or `ws://` to a loopback address only, as the relay
/// listens on one: never plain text over a network. The path is the relay's one path.
///
/// # Errors
/// Anything else.
pub fn parse(url: &str) -> Result<Target, DialError> {
    let bad = |why: &str| DialError::Url(why.to_owned());
    let (tls, rest) = if let Some(rest) = url.strip_prefix("wss://") {
        (true, rest)
    } else if let Some(rest) = url.strip_prefix("ws://") {
        (false, rest)
    } else {
        return Err(bad("it must start with wss://"));
    };
    let (authority, path) = rest.split_once('/').unwrap_or((rest, ""));
    if !(path.is_empty() || format!("/{path}") == wire::PATH) {
        return Err(bad("its path must be /mulebox/relay or none"));
    }
    let (host, port) = match authority.rsplit_once(':') {
        Some((h, p)) if !h.ends_with(']') || h.starts_with('[') => (
            h.trim_matches(['[', ']']),
            p.parse::<u16>()
                .map_err(|_| bad("its port is not a number"))?,
        ),
        _ => (authority, if tls { 443 } else { 80 }),
    };
    let fine = |b: u8| b.is_ascii_alphanumeric() || b".-:".contains(&b);
    if host.is_empty() || host.len() > 253 || !host.bytes().all(fine) {
        return Err(bad("its name is not a host name"));
    }
    if !tls && !is_loopback(host) {
        return Err(bad("ws:// is for a relay on this machine only; use wss://"));
    }
    let shown = if host.contains(':') {
        format!("[{host}]")
    } else {
        host.to_owned()
    };
    let scheme = if tls { "wss" } else { "ws" };
    Ok(Target {
        tls,
        host: host.to_owned(),
        port,
        url: format!("{scheme}://{shown}:{port}{}", wire::PATH),
    })
}

fn is_loopback(host: &str) -> bool {
    host == "localhost" || host.parse::<IpAddr>().is_ok_and(|ip| ip.is_loopback())
}

fn config() -> WebSocketConfig {
    WebSocketConfig::default()
        .max_message_size(Some(wire::MAX_MESSAGE))
        .max_frame_size(Some(wire::MAX_MESSAGE))
}

/// Connects as the home, for its control connection; the version of the relay's protocol it took.
///
/// # Errors
/// As [`dial`].
pub async fn dial_home(target: &Target, token: &str) -> Result<(Ws, u32), DialError> {
    within(connect(target, token, None, wire::OFFER)).await
}

async fn within(
    dialing: impl Future<Output = Result<(Ws, u32), DialError>>,
) -> Result<(Ws, u32), DialError> {
    tokio::time::timeout(CONNECT_TIMEOUT, dialing)
        .await
        .map_err(|_| DialError::Unreachable("it took too long".into()))?
}

/// Connects to the relay at `target` with `token`; `accept` names the device a home's accept
/// connection answers.
///
/// # Errors
/// [`DialError`], each saying which step failed.
pub async fn dial(target: &Target, token: &str, accept: Option<&str>) -> Result<Ws, DialError> {
    within(connect(target, token, accept, wire::PROTOCOL))
        .await
        .map(|(ws, _)| ws)
}

async fn connect(
    target: &Target,
    token: &str,
    accept: Option<&str>,
    offer: &str,
) -> Result<(Ws, u32), DialError> {
    let tcp = TcpStream::connect((target.host.as_str(), target.port))
        .await
        .map_err(|e| DialError::Unreachable(e.to_string()))?;
    let _ = tcp.set_nodelay(true);
    let stream = if target.tls {
        let config = outer::tls_config().map_err(|e| DialError::Unreachable(e.to_string()))?;
        let name =
            ServerName::try_from(target.host.clone()).map_err(|e| DialError::Url(e.to_string()))?;
        let tls = tokio_rustls::TlsConnector::from(config)
            .connect(name, tcp)
            .await
            .map_err(|e| DialError::Unreachable(format!("the outer TLS: {e}")))?;
        Outer::Tls(Box::new(tls))
    } else {
        Outer::Plain(tcp)
    };
    let mut request = target
        .url
        .as_str()
        .into_client_request()
        .map_err(|e| DialError::Url(e.to_string()))?;
    let headers = request.headers_mut();
    let value =
        |text: &str| HeaderValue::from_str(text).map_err(|_| DialError::Url("a header".into()));
    headers.insert("sec-websocket-protocol", value(offer)?);
    headers.insert("authorization", value(&format!("Bearer {token}"))?);
    if let Some(id) = accept {
        headers.insert(wire::ACCEPT_HEADER, value(id)?);
    }
    match tokio_tungstenite::client_async_with_config(request, stream, Some(config())).await {
        Ok((ws, response)) => {
            let said = response.headers().get("sec-websocket-protocol");
            let said = said.and_then(|v| v.to_str().ok()).unwrap_or_default();
            [wire::VERSION_2, wire::VERSION]
                .into_iter()
                .find(|v| wire::protocol(*v) == said && offer.contains(said))
                .map(|version| (ws, version))
                .ok_or_else(|| DialError::Protocol(format!("it did not take {offer}")))
        }
        Err(WsError::Http(response)) => Err(DialError::Status(response.status().as_u16())),
        Err(WsError::Io(e)) => Err(DialError::Unreachable(e.to_string())),
        Err(e @ (tungstenite::Error::Tls(_) | tungstenite::Error::Url(_))) => {
            Err(DialError::Unreachable(e.to_string()))
        }
        Err(e) => Err(DialError::Protocol(e.to_string())),
    }
}

#[cfg(test)]
mod tests {
    use super::parse;

    #[test]
    fn an_address_is_wss_or_loopback_ws_and_the_relays_path() {
        let t = parse("wss://m.example.com").unwrap();
        assert!(t.tls);
        assert_eq!(t.url, "wss://m.example.com:443/mulebox/relay");
        let t = parse("ws://127.0.0.1:8478/mulebox/relay").unwrap();
        assert_eq!((t.tls, t.port), (false, 8478));
        assert!(parse("ws://[::1]:9").is_ok());
        for bad in [
            "http://m.example.com",
            "ws://m.example.com",
            "ws://192.0.2.4:80",
            "wss://m.example.com/other",
            "wss://m.example.com:x",
            "wss://bad name",
            "wss://",
        ] {
            assert!(parse(bad).is_err(), "{bad}");
        }
    }
}
