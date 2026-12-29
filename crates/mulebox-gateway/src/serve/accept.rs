//! A device's connection: an accept connection to the relay, the inner TLS ended here as its
//! server (mulebox-tls), and the device's certificate checked against the devices table, and
//! against the name the relay gave its token, before its session (session.rs) begins.

use std::sync::Arc;
use std::time::Duration;

use mulebox_remote::dial;
use mulebox_remote::wsio::WsIo;

use super::Shared;
use super::log::{self, Line};
use super::registry::Held;
use super::session::{Session, bye, mark_used};

const HANDSHAKE_WAIT: Duration = Duration::from_secs(15);
/// Tries for one device's accept connection, all begun within [`TRY_WITHIN`]: the relay holds the
/// device for 10 s, and a network that resets one connection often takes the next.
const TRIES: u32 = 4;
const TRY_WITHIN: Duration = Duration::from_secs(8);
const TRY_AGAIN: Duration = Duration::from_millis(500);

/// The accept connection to the relay. Only a network failure is tried again: an answer of the
/// relay's, such as a device that left, would be the same.
async fn reach(target: &dial::Target, token: &str, id: &str) -> Result<dial::Ws, dial::DialError> {
    let begun = tokio::time::Instant::now();
    let mut tried = 1;
    loop {
        match dial::dial(target, token, Some(id)).await {
            Err(cut @ dial::DialError::Unreachable(_)) if tried < TRIES => {
                tokio::time::sleep(TRY_AGAIN).await;
                // Looked at after the sleep, which a busy machine may end late.
                if begun.elapsed() >= TRY_WITHIN {
                    return Err(cut);
                }
                tried += 1;
            }
            done => return done,
        }
    }
}

/// Answers the device the relay holds as `id`, whose token is `label`'s.
pub async fn accept(
    shared: Arc<Shared>,
    target: dial::Target,
    home_token: String,
    id: String,
    label: String,
    from: String,
    held: Held,
) {
    let refused = |fingerprint: Option<&str>, why: &str| {
        log::write(
            &shared.dir,
            &Line {
                at: shared.now(),
                event: "session_refused",
                device: Some(&label),
                fingerprint,
                from: Some(&from),
                error: Some(why),
                ..Line::default()
            },
        );
        log::say(&format!("refused a session as {label} from {from}: {why}"));
    };
    let ws = match reach(&target, &home_token, &id).await {
        Ok(ws) => ws,
        Err(e) => return refused(None, &format!("the accept connection: {e}")),
    };
    let acceptor = tokio_rustls::TlsAcceptor::from(shared.tls());
    let mut tls = match tokio::time::timeout(HANDSHAKE_WAIT, acceptor.accept(WsIo::new(ws))).await {
        Ok(Ok(tls)) => tls,
        Ok(Err(e)) => return refused(None, &format!("the inner TLS: {e}")),
        Err(_) => return refused(None, "the inner TLS took too long"),
    };
    let (_, conn) = tls.get_ref();
    let fingerprint =
        match mulebox_tls::check_session(conn).and_then(|()| mulebox_tls::peer_fingerprint(conn)) {
            Ok(fp) => fp.text(),
            Err(e) => return refused(None, &e.to_string()),
        };
    let snap = shared.snapshot.borrow().clone();
    let checked = snap
        .check(&fingerprint)
        .and_then(|d| snap.lets_in(d.role).map(|()| d));
    let device = match checked {
        Ok(d) if d.name == label => d.clone(),
        Ok(d) => {
            let why = format!("the relay named {label}, the certificate {}", d.name);
            let _ = bye(&mut tls, "remote.not_paired", &why).await;
            return refused(Some(&fingerprint), &why);
        }
        Err(e) => {
            let _ = bye(&mut tls, e.code(), &e.to_string()).await;
            return refused(Some(&fingerprint), e.code());
        }
    };
    mark_used(&shared, &fingerprint);
    log::write(
        &shared.dir,
        &Line {
            at: shared.now(),
            event: "session_open",
            device: Some(&device.name),
            fingerprint: Some(&fingerprint),
            from: Some(&from),
            ..Line::default()
        },
    );
    let mut session = Session::new(shared.clone(), tls, device, held);
    let why = session.run().await;
    log::write(
        &shared.dir,
        &Line {
            at: shared.now(),
            event: "session_end",
            device: Some(&session.device().name),
            from: Some(&from),
            error: Some(&why),
            ..Line::default()
        },
    );
    log::say(&format!(
        "session of {} from {from} ended: {why}",
        session.device().name
    ));
}

#[cfg(test)]
mod tests {
    use super::*;
    use tokio::net::TcpListener;

    /// A relay whose first `cut` connections are dropped, and the rest answered with `status`.
    async fn relay(cut: u32, status: &'static str) -> (dial::Target, tokio::task::JoinHandle<u32>) {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let port = listener.local_addr().unwrap().port();
        let seen = tokio::spawn(async move {
            use tokio::io::{AsyncReadExt as _, AsyncWriteExt as _};
            let mut seen = 0;
            loop {
                let Ok(Ok((mut stream, _))) =
                    tokio::time::timeout(Duration::from_secs(2), listener.accept()).await
                else {
                    return seen;
                };
                seen += 1;
                if seen > cut {
                    let _ = stream.read(&mut [0u8; 2048]).await;
                    let _ = stream.write_all(status.as_bytes()).await;
                }
            }
        });
        let target = dial::parse(&format!("ws://127.0.0.1:{port}")).unwrap();
        (target, seen)
    }

    const GONE: &str = "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n";

    #[tokio::test]
    async fn a_connection_the_network_cut_is_tried_again_an_answer_is_not() {
        let (target, seen) = relay(2, GONE).await;
        let end = reach(&target, "mbh1_x", "a").await.err().unwrap();
        assert!(matches!(end, dial::DialError::Status(404)), "{end}");
        assert_eq!(seen.await.unwrap(), 3);
    }

    #[tokio::test]
    async fn it_gives_up_after_its_tries() {
        let (target, seen) = relay(u32::MAX, GONE).await;
        let end = reach(&target, "mbh1_x", "a").await.err().unwrap();
        assert!(matches!(end, dial::DialError::Unreachable(_)), "{end}");
        assert_eq!(seen.await.unwrap(), TRIES);
    }
}
