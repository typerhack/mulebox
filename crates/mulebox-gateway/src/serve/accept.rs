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
    let ws = match dial::dial(&target, &home_token, Some(&id)).await {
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
