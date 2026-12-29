//! `status.json` in the store: what the service holds now, for `away_status` (`mulebox
//! remote-gateway away status`). The relay's address without its token, the sessions by device and
//! what each holds (uploads, live views); nothing secret.

use std::sync::Arc;
use std::time::Duration;

use serde_json::json;

use super::Shared;
use super::log;
use crate::away::STATUS;
use crate::store::write_whole;

/// Writes it now: `running` false as the service stops.
pub fn write(shared: &Shared, running: bool) {
    let snap = shared.snapshot.borrow().clone();
    let link = shared.link();
    let sessions: Vec<_> = shared
        .registry
        .sessions()
        .into_iter()
        .map(|(device, since)| json!({"device": device, "since": since}))
        .collect();
    let held: Vec<_> = shared
        .registry
        .held()
        .into_iter()
        .map(|(device, uploads, watches)| json!({"device": device, "uploads": uploads, "watches": watches}))
        .collect();
    let mut said = json!({
        "running": running,
        "pid": std::process::id(),
        "version": mulebox_common::VERSION,
        "at": shared.now(),
        "away": snap.away_on,
        "nodes": snap.nodes_on,
        "always": snap.always.is_some(),
        "relay": snap.relay.as_ref().map(|r| r.url.clone()),
        "connected": link.connected_since.is_some(),
        "connected_since": link.connected_since,
        "last_error": link.last_error,
        "last_error_kind": link.last_error_kind,
        "last_error_at": link.last_error_at,
        "relay_set_at": link.relay_set_at,
        "devices_listed": link.listed,
        "sessions": sessions,
        "held": held,
        "store": snap.broken,
    });
    link.ends.tell(&mut said);
    if let Err(e) = write_whole(&shared.dir, STATUS, &said.to_string()) {
        log::say(&format!("status.json could not be written: {e}"));
    }
}

pub async fn keep_writing(shared: Arc<Shared>) {
    let mut tick = tokio::time::interval(Duration::from_secs(5));
    loop {
        tokio::select! {
            _ = tick.tick() => {}
            () = shared.told.notified() => {}
        }
        let s = shared.clone();
        let _ = tokio::task::spawn_blocking(move || write(&s, true)).await;
    }
}
