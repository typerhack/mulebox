//! The messages the gateway answers itself (allow.rs, `GATEWAY_MESSAGES`; `remote_page.rs`): a
//! reply in the envelope of the coordinator's (common/protocol.py), so that a client reads it as
//! any other.

use std::sync::Arc;
use std::time::Instant;

use mulebox_remote::frames::Exit;
use serde_json::{Value, json};

use super::Shared;
use super::exec::refusal;
use super::state::Snapshot;
use crate::Error;
use crate::devices::Device;
use crate::relay_uses;
use crate::remote_page::{self, Live, MAX_BYTES};
use crate::store::Store;

/// The version of the envelope, as common/protocol.py has it.
const PROTOCOL: u64 = 1;
const MAX_ID: usize = 200;

/// One message, on one line and no longer than it needs to be.
///
/// # Errors
/// A line over [`MAX_BYTES`], or anything after it.
pub fn whole(line: &[u8], rest: &[u8]) -> Result<(), Exit> {
    if line.len() > MAX_BYTES {
        let why = format!("a message about remote access is {MAX_BYTES} bytes at most");
        return Err(refusal("remote.request_invalid", why));
    }
    if rest.iter().any(|b| !b.is_ascii_whitespace()) {
        let why = "a message about remote access comes alone";
        return Err(refusal("remote.request_invalid", why));
    }
    Ok(())
}

/// The answer's line, and whether the session ends with it.
///
/// # Errors
/// The refusal to send back.
pub async fn answer(
    shared: &Arc<Shared>,
    device: &Device,
    relay: &str,
    asked: &Value,
) -> Result<(Vec<u8>, bool), Exit> {
    let id = asked["request_id"].as_str().unwrap_or_default().to_owned();
    if asked["v"] != PROTOCOL || id.is_empty() || id.len() > MAX_ID {
        return Err(refusal(
            "remote.request_invalid",
            "the request is not a mulebox message",
        ));
    }
    let kind = asked["type"].as_str().unwrap_or_default();
    let (dir, device, body) = (shared.dir.clone(), device.clone(), asked["body"].clone());
    let (now, settings, held) = (
        shared.now(),
        shared.config.settings,
        live(shared, &device.name, relay),
    );
    let (by, asks) = (relay.to_owned(), kind.to_owned());
    let service = shared.clone();
    let done = tokio::task::spawn_blocking(move || {
        if asks == "relays" {
            let have = relay_uses::held(&body)?;
            let store = Store::open(&dir)?;
            // Under the store's lock, as a revoke is.
            let snap = Snapshot::load(&dir, now, &settings);
            snap.admits(&device, &by)?;
            let lacks = relay_uses::lacks(snap.check(&device.fingerprint)?, &have, &snap.relays);
            if lacks > 0 && !(service.flood).may_give(&device.name, lacks, Instant::now()) {
                return Err(Error::refused(
                    "remote.limit",
                    "this machine was given new relay tokens too often today",
                ));
            }
            let told = relay_uses::tell(&store, &device.fingerprint, &have, now)?;
            return Ok((told, false));
        }
        if asks == "remote_read" {
            remote_page::screen_read(&body)?;
            let read = remote_page::read(&dir, &device, &held, now, &settings)?;
            return Ok((read, false));
        }
        let change = remote_page::screen(&body)?;
        let store = Store::open(&dir)?;
        let changed = remote_page::change(&store, &device, &by, &change, now, &settings)?;
        let ends = change.what.ends();
        let said = json!({"change": body["change"], "changed": changed, "ends": ends});
        Ok((said, ends))
    })
    .await
    .map_err(|e| refusal("remote.internal", e.to_string()))?;
    let (body, ends) = done.map_err(|e: crate::Error| refusal(e.code(), e.to_string()))?;
    let reply =
        json!({"v": PROTOCOL, "type": format!("{kind}_ok"), "request_id": id, "body": body});
    let mut line = serde_json::to_vec(&reply).unwrap_or_default();
    line.push(b'\n');
    Ok((line, ends))
}

fn live(shared: &Shared, name: &str, relay: &str) -> Live {
    let held = shared.registry.held().into_iter().find(|h| h.0 == name);
    let (uploads, watches) = held.map_or((0, 0), |h| (h.1, h.2));
    let lines = (shared.snapshot.borrow().relays.iter())
        .map(|r| {
            let link = shared.links.of(&r.id);
            (r.id.clone(), (link.connected_since, link.ends))
        })
        .collect();
    Live {
        by: relay.to_owned(),
        lines,
        sessions: (shared.registry.sessions().into_iter())
            .filter(|(device, _)| device == name)
            .map(|(_, since)| since)
            .collect(),
        uploads,
        watches,
    }
}
