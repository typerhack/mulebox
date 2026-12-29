//! A device's connection: an accept connection to the relay, the inner TLS ended here as its
//! server (mulebox-tls), and the device's certificate checked against the devices table, and
//! against the name the relay gave its token, before its session (session.rs) begins.

use std::sync::Arc;
use std::time::{Duration, Instant};

use mulebox_remote::dial;
use mulebox_remote::wsio::WsIo;

use super::log::{self, Line};
use super::registry::{Count, Held};
use super::session::{Session, bye, mark_used};
use super::{Shared, flood};
use crate::relays::Relay;

/// A device a relay announced: the id it waits under, whose token it showed, and from where, as the relay
/// says. Nothing of it is believed before the certificate.
pub struct Waiting {
    pub id: String,
    pub label: String,
    pub from: String,
}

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

/// A session refused, in both logs. Before a certificate is seen (no `fingerprint`) anyone may be behind it, the
/// relay itself too, so those have a line now and then and a limit (flood.rs). `whose` is the device as the relay
/// named it, from where, and that relay's name.
async fn refuse(
    shared: &Arc<Shared>,
    id: &str,
    whose: (&str, &str, Option<&str>),
    fingerprint: Option<&str>,
    why: &str,
) {
    let mut why = why.to_owned();
    if fingerprint.is_none() {
        let now = Instant::now();
        let rests = shared.flood.failed(id, now);
        let Some(count) = shared.flood.line(flood::Kind::Failed, id, rests, now) else {
            return;
        };
        why = flood::counted(&why, count);
        if rests {
            why += "; it announced so many that it is not listened to for a minute";
        }
    }
    let (label, from) = (whose.0.to_owned(), whose.1.to_owned());
    let (relay, key) = (whose.2.map(str::to_owned), fingerprint.map(str::to_owned));
    let shared = shared.clone();
    // Written off the service's own threads, which wait for no disk here.
    let _ = tokio::task::spawn_blocking(move || {
        let line = Line {
            at: shared.now(),
            event: "session_refused",
            device: Some(&label),
            fingerprint: key.as_deref(),
            from: Some(&from),
            error: Some(&why),
            relay: relay.as_deref(),
            ..Line::default()
        };
        log::write(&shared.dir, &line);
        log::say(&format!("refused a session as {label} from {from}: {why}"));
    })
    .await;
}

/// Answers the device that waits at `relay`. `pending` counts it as the relay's own until the certificate
/// says whose it is.
pub async fn accept(
    shared: Arc<Shared>,
    target: dial::Target,
    relay: Relay,
    waiting: Waiting,
    pending: Held,
) {
    let Waiting { id, label, from } = waiting;
    // Named in the log once there are several.
    let several = shared.snapshot.borrow().relays.len() > 1;
    let through = several.then(|| relay.name());
    let refused = async |fingerprint: Option<&str>, why: &str| {
        let whose = (label.as_str(), from.as_str(), through.as_deref());
        refuse(&shared, &relay.id, whose, fingerprint, why).await;
    };
    let ws = match reach(&target, &relay.config.home_token, &id).await {
        Ok(ws) => ws,
        Err(e) => return refused(None, &format!("the accept connection: {e}")).await,
    };
    let acceptor = tokio_rustls::TlsAcceptor::from(shared.tls());
    let mut tls = match tokio::time::timeout(HANDSHAKE_WAIT, acceptor.accept(WsIo::new(ws))).await {
        Ok(Ok(tls)) => tls,
        Ok(Err(e)) => return refused(None, &format!("the inner TLS: {e}")).await,
        Err(_) => return refused(None, "the inner TLS took too long").await,
    };
    let (_, conn) = tls.get_ref();
    let fingerprint =
        match mulebox_tls::check_session(conn).and_then(|()| mulebox_tls::peer_fingerprint(conn)) {
            Ok(fp) => fp.text(),
            Err(e) => return refused(None, &e.to_string()).await,
        };
    let snap = shared.snapshot.borrow().clone();
    let checked = snap
        .check(&fingerprint)
        .and_then(|d| snap.admits(d, &relay.id).map(|()| d));
    let device = match checked {
        Ok(d) if d.name == label => d.clone(),
        Ok(d) => {
            let why = format!("the relay named {label}, the certificate {}", d.name);
            let _ = bye(&mut tls, "remote.not_paired", &why).await;
            return refused(Some(&fingerprint), &why).await;
        }
        Err(e) => {
            let _ = bye(&mut tls, e.code(), &e.to_string()).await;
            return refused(Some(&fingerprint), e.code()).await;
        }
    };
    let limit = snap.limits.sessions;
    let session = (shared.registry).take(Count::Session, &device.name, limit, shared.now());
    drop(pending);
    let Some(held) = session else {
        let why = format!("{} holds all the sessions it may have", device.name);
        let _ = bye(&mut tls, "remote.limit", &why).await;
        return refused(Some(&fingerprint), &why).await;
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
            relay: through.as_deref(),
            ..Line::default()
        },
    );
    let mut session = Session::new(shared.clone(), tls, device, &relay, held);
    let why = session.run().await;
    log::write(
        &shared.dir,
        &Line {
            at: shared.now(),
            event: "session_end",
            device: Some(&session.device().name),
            from: Some(&from),
            error: Some(&why),
            relay: through.as_deref(),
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
