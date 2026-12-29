//! `status.json` in the store: what the service holds now, for `away_status` (`mulebox
//! remote-gateway away status`). The relay's address without its token, the sessions by device and
//! what each holds (uploads, live views); nothing secret.

use std::sync::Arc;
use std::time::Duration;

use serde_json::{Value, json};

use super::Shared;
use super::lines::Link;
use super::log;
use crate::away::STATUS;
use crate::relays::FIRST;
use crate::store::write_whole;

fn line(link: &Link) -> Value {
    let mut said = json!({
        "connected": link.connected_since.is_some(),
        "connected_since": link.connected_since,
        "last_error": link.last_error,
        "last_error_kind": link.last_error_kind,
        "last_error_at": link.last_error_at,
        "relay_set_at": link.relay_set_at,
        "devices_listed": link.listed,
        "decoy_listed": link.decoy,
    });
    link.ends.tell(&mut said);
    said
}

/// Writes it now: `running` false as the service stops.
pub fn write(shared: &Shared, running: bool) {
    let snap = shared.snapshot.borrow().clone();
    let first = snap.relays.first();
    let line = |id: &str| line(&shared.links.of(id));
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
    let relays: Vec<Value> = (snap.relays.iter())
        .map(|r| {
            let mut row = line(&r.id);
            row["decoy_refused"] = shared.decoys.left_out(&snap, &r.id).into();
            row["id"] = r.id.as_str().into();
            row
        })
        .collect();
    let mut said = json!({
        "running": running,
        "pid": std::process::id(),
        "version": mulebox_common::VERSION,
        "at": shared.now(),
        "away": first.is_some_and(|r| r.open),
        "nodes": snap.nodes_on,
        "always": first.is_some_and(|r| r.lock.always.is_some()),
        "relay": first.map(|r| r.config.url.clone()),
        "relays": relays,
        "sessions": sessions,
        "held": held,
        "store": snap.broken,
    });
    // The first relay's line, for a reader from before there were several.
    let of_first = line(first.map_or(FIRST, |r| r.id.as_str()));
    if let (Some(said), Value::Object(of_first)) = (said.as_object_mut(), of_first) {
        said.extend(of_first);
    }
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
        let _ = tokio::task::spawn_blocking(move || {
            s.keep_decoys(false);
            write(&s, true);
        })
        .await;
    }
}
