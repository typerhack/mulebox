//! The one HTTP request the relay reads: a WebSocket upgrade's head, read by hand so the answer
//! can wait for the home (a device is told 101 only once its home accepted it) and so anything
//! that is not exactly right gets the same empty 404 (design.md, The relay).

use std::net::IpAddr;

use tokio::io::{AsyncRead, AsyncReadExt as _, AsyncWrite, AsyncWriteExt as _};

use crate::wire;

/// The longest head taken; a WebSocket upgrade through a CDN is well under this.
pub const MAX_HEAD: usize = 8 * 1024;
const MAX_HEADERS: usize = 48;

/// What the relay needs of a valid upgrade request.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Upgrade {
    pub key: String,
    pub token: String,
    pub accept: Option<String>,
    /// The client's address as the web server saw it (`X-Real-IP`), when it sent one.
    pub real_ip: Option<IpAddr>,
    /// The version of the protocol to speak: the newest offered of those this relay knows.
    pub version: u32,
}

/// Why a head was not an upgrade the relay serves. All answered alike, 404.
#[derive(Debug, PartialEq, Eq)]
pub enum NotOurs {
    Unreadable,
    NotUpgrade,
}

/// Reads one request head, at most [`MAX_HEAD`] bytes; None when it is longer, broken, or more
/// than a head came (a WebSocket client sends nothing before its 101).
pub async fn read_head<S: AsyncRead + Unpin>(stream: &mut S) -> Option<Vec<u8>> {
    let mut head = Vec::with_capacity(1024);
    let mut chunk = [0u8; 1024];
    loop {
        let n = stream.read(&mut chunk).await.ok()?;
        if n == 0 {
            return None;
        }
        head.extend_from_slice(&chunk[..n]);
        if let Some(end) = find_end(&head) {
            return (end == head.len()).then_some(head);
        }
        if head.len() > MAX_HEAD {
            return None;
        }
    }
}

fn find_end(bytes: &[u8]) -> Option<usize> {
    bytes
        .windows(4)
        .position(|w| w == b"\r\n\r\n")
        .map(|i| i + 4)
}

/// The upgrade in a head, or why it is none.
///
/// # Errors
/// [`NotOurs`] for anything but a WebSocket upgrade of [`wire::PATH`] offering
/// [`wire::PROTOCOL`] or its next version with a bearer token.
pub fn parse(head: &[u8]) -> Result<Upgrade, NotOurs> {
    let mut headers = [httparse::EMPTY_HEADER; MAX_HEADERS];
    let mut request = httparse::Request::new(&mut headers);
    match request.parse(head) {
        Ok(httparse::Status::Complete(_)) => {}
        _ => return Err(NotOurs::Unreadable),
    }
    if request.method != Some("GET") || request.path != Some(wire::PATH) {
        return Err(NotOurs::NotUpgrade);
    }
    let get = |name: &str| -> Option<&str> {
        let mut found = request
            .headers
            .iter()
            .filter(|h| h.name.eq_ignore_ascii_case(name));
        let one = found.next()?;
        if found.next().is_some() {
            return None; // a header given twice is not trusted either way
        }
        std::str::from_utf8(one.value).ok().map(str::trim)
    };
    let has_word = |name: &str, word: &str| {
        get(name).is_some_and(|v| v.split(',').any(|w| w.trim().eq_ignore_ascii_case(word)))
    };
    if !has_word("upgrade", "websocket")
        || !has_word("connection", "upgrade")
        || get("sec-websocket-version") != Some("13")
    {
        return Err(NotOurs::NotUpgrade);
    }
    let offered = |version| has_word("sec-websocket-protocol", wire::protocol(version));
    let version = [wire::VERSION_2, wire::VERSION]
        .into_iter()
        .find(|v| offered(*v))
        .ok_or(NotOurs::NotUpgrade)?;
    let key = get("sec-websocket-key").filter(|k| k.len() == 24 && k.ends_with("=="));
    let token = get("authorization").and_then(|v| v.strip_prefix("Bearer "));
    let (Some(key), Some(token)) = (key, token) else {
        return Err(NotOurs::NotUpgrade);
    };
    let named = request
        .headers
        .iter()
        .any(|h| h.name.eq_ignore_ascii_case(wire::ACCEPT_HEADER));
    let accept = if named {
        Some(
            get(wire::ACCEPT_HEADER)
                .ok_or(NotOurs::NotUpgrade)?
                .to_owned(),
        )
    } else {
        None
    };
    Ok(Upgrade {
        key: key.to_owned(),
        token: token.trim().to_owned(),
        accept,
        real_ip: get("x-real-ip").and_then(|v| v.parse().ok()),
        version,
    })
}

/// The answers the relay gives before a WebSocket starts.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Answer {
    /// Anything that is not a valid connection; also what the web server gives while the relay
    /// is stopped.
    NotFound,
    /// A valid token past one of its limits.
    TooMany,
    /// A valid device whose home did not take it in time, or turned it away.
    Unavailable,
}

/// Writes `answer` and nothing more; the connection is closed after it.
pub async fn send<S: AsyncWrite + Unpin>(stream: &mut S, answer: Answer) {
    let text: &[u8] = match answer {
        Answer::NotFound => b"HTTP/1.1 404 Not Found\r\n",
        Answer::TooMany => b"HTTP/1.1 429 Too Many Requests\r\nRetry-After: 60\r\n",
        Answer::Unavailable => b"HTTP/1.1 503 Service Unavailable\r\nRetry-After: 5\r\n",
    };
    // Behind nginx this 404 is replaced by nginx's own page (`proxy_intercept_errors`), the same
    // as for a wrong path or a stopped relay, so nothing tells them apart.
    let tail = b"Content-Type: text/plain\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
    let _ = stream.write_all(&[text, tail].concat()).await;
    let _ = stream.shutdown().await;
}

/// Writes the 101 that starts the WebSocket in `version` of the protocol.
///
/// # Errors
/// When the connection is gone.
pub async fn switch<S: AsyncWrite + Unpin>(
    stream: &mut S,
    key: &str,
    version: u32,
) -> std::io::Result<()> {
    let accept = tokio_tungstenite::tungstenite::handshake::derive_accept_key(key.as_bytes());
    let head = format!(
        "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\
         Sec-WebSocket-Accept: {accept}\r\nSec-WebSocket-Protocol: {}\r\n\r\n",
        wire::protocol(version)
    );
    stream.write_all(head.as_bytes()).await?;
    stream.flush().await
}

#[cfg(test)]
mod tests {
    use super::{NotOurs, parse};

    fn head(extra: &str) -> Vec<u8> {
        format!(
            "GET /mulebox/relay HTTP/1.1\r\nHost: m.example.com\r\nUpgrade: websocket\r\n\
             Connection: keep-alive, Upgrade\r\nSec-WebSocket-Version: 13\r\n\
             Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\
             Sec-WebSocket-Protocol: mulebox-relay-1\r\n{extra}\r\n"
        )
        .into_bytes()
    }

    #[test]
    fn a_full_upgrade_is_read() {
        let up = parse(&head(
            "Authorization: Bearer mbh1_x\r\nMulebox-Accept: a1\r\nX-Real-IP: 203.0.113.7\r\n",
        ))
        .unwrap();
        assert_eq!(up.token, "mbh1_x");
        assert_eq!(up.accept.as_deref(), Some("a1"));
        assert_eq!(up.real_ip, Some("203.0.113.7".parse().unwrap()));
        assert_eq!(up.version, 1);
        let both = String::from_utf8(head("Authorization: Bearer mbh1_x\r\n"))
            .unwrap()
            .replace("mulebox-relay-1", crate::wire::OFFER);
        assert_eq!(parse(both.as_bytes()).unwrap().version, 2);
    }

    #[test]
    fn anything_less_is_not_ours() {
        assert_eq!(parse(&head("")), Err(NotOurs::NotUpgrade));
        let browser = b"GET / HTTP/1.1\r\nHost: m.example.com\r\n\r\n";
        assert_eq!(parse(browser), Err(NotOurs::NotUpgrade));
        let twice = head("Authorization: Bearer a\r\nAuthorization: Bearer b\r\n");
        assert_eq!(parse(&twice), Err(NotOurs::NotUpgrade));
        let other = String::from_utf8(head("Authorization: Bearer a\r\n"))
            .unwrap()
            .replace("mulebox-relay-1", "chat");
        assert_eq!(parse(other.as_bytes()), Err(NotOurs::NotUpgrade));
        assert_eq!(parse(b"\x00\x01garbage\r\n\r\n"), Err(NotOurs::Unreadable));
    }
}
