//! Which relays a device or a node in another place uses (design.md, Several relays): its own, then perhaps
//! a backup, as the owner picked them; and the tokens it is handed for them.
//!
//! A device hears of its relays from the gateway: through any relay that lets it in (`relays`, over the
//! inner TLS, for the device of the session alone), or at home over the owner's ssh. It says the hashes of
//! the tokens it holds, and gets a new token for each of its relays where none of them fits. Each token is
//! for one relay, which sees it when it is shown and could pose with it nowhere else.

use std::collections::BTreeMap;

use mulebox_relay::token::{self, Kind};
use serde::Deserialize;
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::devices::{Device, Role};
use crate::relays::{self, FIRST, Relay};
use crate::store::Store;
use crate::{Error, Now, Settings, exposure, nodes, relay_link, reserve, table};

/// Named in `away_status`, in the entry's header and in `remote_read`'s answer.
pub const FEATURE: &str = "relays-v1";
/// Its own and a backup.
pub const MOST: usize = 2;
/// A device holds a token a relay; more hashes than this are not one's.
const MOST_HASHES: usize = 16;

#[derive(Deserialize)]
pub struct Uses {
    pub name: String,
    /// The ids, its own first; left out, they are only read.
    #[serde(default)]
    pub set: Option<Vec<String>>,
    /// The address each of them was shown with, by id (`relay_request.rs`).
    #[serde(default)]
    pub urls: BTreeMap<String, String>,
    #[serde(default)]
    pub code: Option<String>,
}

fn invalid(why: impl Into<String>) -> Error {
    Error::refused("remote.request_invalid", why)
}

fn not_paired() -> Error {
    Error::refused(
        "remote.not_paired",
        "no paired device or node is called that",
    )
}

/// Whether being given `relay` lets a key of `role` in now.
fn open(relay: &Relay, role: Role, nodes_on: bool) -> bool {
    match role {
        Role::Device => relay.open,
        Role::Node => nodes_on,
    }
}

/// Sets which relays the live device or node of that name uses. One it did not use whose lock is open lets it
/// in at once, so that takes the owner's code; taking one off, or another order, takes none.
///
/// # Errors
/// `remote.not_paired`, `remote.relay_unset`, a list that is not one, the code's refusals.
pub fn set(store: &Store, ask: &Uses, by: &str, now: Now, s: &Settings) -> Result<Value, Error> {
    let mut table = table::read(store)?;
    let device = table.live(&ask.name).ok_or_else(not_paired)?;
    let Some(wanted) = &ask.set else {
        return Ok(json!({"device": device.name, "relays": device.picked()}));
    };
    if wanted.len() > MOST || (wanted.len() == MOST && wanted[0] == wanted[1]) {
        return Err(invalid(
            "a device uses one relay, and another one as its backup",
        ));
    }
    let nodes_on = nodes::peek(store.dir())?;
    let mut opens = false;
    for id in wanted {
        if !relays::valid(id) {
            return Err(invalid("that is not a relay's id"));
        }
        let relay = relays::one(store.dir(), id, now)?;
        if !device.uses(id) {
            relay_link::as_shown(Some(&relay), ask.urls.get(id).map(String::as_str))?;
            opens |= open(&relay, device.role, nodes_on);
        }
    }
    if opens {
        let what = "letting a device use a relay that is on";
        exposure::require_code(store, ask.code.as_deref(), what, by, now, s)?;
    }
    let detail = format!("relays: {}", names(store, wanted, now)?);
    let device = table.live_mut(&ask.name).ok_or_else(not_paired)?;
    let gives = wanted.iter().any(|id| !device.uses(id));
    device.pick(wanted);
    let fingerprint = device.fingerprint.clone();
    let mut record = Record::new(now, "device_relays");
    record.device = Some(&ask.name);
    record.fingerprint = Some(&fingerprint);
    record.by = Some(by);
    record.detail = Some(&detail);
    if gives {
        reserve::give(store, &record, || table::keep(store, &table))?;
    } else {
        reserve::take_away(store, &record, || table::write(store, &table))?;
    }
    Ok(json!({"device": ask.name, "relays": wanted}))
}

fn names(store: &Store, ids: &[String], now: Now) -> Result<String, Error> {
    let all = relays::load(store.dir(), now)?;
    let named: Vec<String> = (ids.iter())
        .filter_map(|id| all.iter().find(|r| r.id == *id).map(Relay::name))
        .collect();
    Ok(if named.is_empty() {
        "none".to_owned()
    } else {
        named.join(", ")
    })
}

/// The hashes of the tokens a device says it holds.
///
/// # Errors
/// Anything else than a short list of them.
pub fn held(body: &Value) -> Result<Vec<String>, Error> {
    let wrong = || invalid("`relays` takes `have`: the hashes of the tokens this device holds");
    let have: Vec<String> = serde_json::from_value(body["have"].clone()).map_err(|_| wrong())?;
    if have.len() > MOST_HASHES || !have.iter().all(|h| token::is_hash(h)) {
        return Err(wrong());
    }
    Ok(have)
}

/// The relay `id` of `all`, when a device can be told of it.
fn told<'a>(all: &'a [Relay], id: &str) -> Option<&'a Relay> {
    all.iter().find(|r| r.id == id && r.broken.is_none())
}

/// How many new tokens [`tell`] would make `device`: one for each of its relays where it holds none that fits.
#[must_use]
pub fn lacks(device: &Device, have: &[String], all: &[Relay]) -> u32 {
    let holds = |id: &str| (device.token_hash(id)).is_some_and(|hash| have.contains(hash));
    (device.picked().into_iter())
        .filter(|id| told(all, id).is_some() && !holds(id))
        .fold(0, |count, _| count + 1)
}

/// What the live device or node of `fingerprint` is told of its relays, in the order it uses them: each
/// one's id, name and address, and the hash of the token it holds for it, or a new `token`.
///
/// # Errors
/// `remote.not_paired`, or a store that cannot be written.
pub fn tell(store: &Store, fingerprint: &str, have: &[String], now: Now) -> Result<Value, Error> {
    let mut table = table::read(store)?;
    let device = (table.by_fingerprint(fingerprint))
        .filter(|d| d.revoked_at.is_none())
        .ok_or_else(|| Error::refused("remote.not_paired", "this key is not paired"))?;
    let (name, picked) = (device.name.clone(), owned(device));
    let all = relays::load(store.dir(), now)?;
    let (mut rows, mut made) = (Vec::new(), false);
    for id in &picked {
        let Some(relay) = told(&all, id) else {
            continue;
        };
        let device = table.live_mut(&name).ok_or_else(not_paired)?;
        let mut row = json!({"id": relay.id, "name": relay.name(), "url": relay.config.url});
        if let Some(hash) = device.token_hash(id).filter(|hash| have.contains(hash)) {
            row["hash"] = json!(hash);
        } else {
            let token = token::generate(Kind::Device);
            device.set_token_hash(id, Some(token::hash(&token)));
            row["token"] = json!(token);
            let mut record = Record::new(now, "relay_token_given");
            record.device = Some(&name);
            record.fingerprint = Some(fingerprint);
            record.relay = Some(id);
            audit::write(store, &record)?;
            made = true;
        }
        rows.push(row);
    }
    if made {
        table::keep(store, &table)?;
    }
    Ok(json!({"features": crate::remote_page::FEATURES, "relays": rows}))
}

/// The relays of a machine that is being paired, its own first, and that one's address if it is set.
pub struct Paired {
    pub picked: Vec<String>,
    pub url: Option<String>,
}

/// Paired again, a machine keeps the relays the owner picked for it; a new one uses the first there is. It
/// gets a token for its own relay at once, and hears of a backup when it asks ([`tell`]).
///
/// # Errors
/// A store that does not read.
pub fn at_pairing(store: &Store, before: Option<&Device>, now: Now) -> Result<Paired, Error> {
    let all = relays::load(store.dir(), now)?;
    let mut picked = before.map_or_default(owned);
    picked.retain(|id| all.iter().any(|r| r.id == *id));
    if picked.is_empty() {
        picked.push(
            all.first()
                .map_or_else(|| FIRST.to_owned(), |r| r.id.clone()),
        );
    }
    let url = all.iter().find(|r| r.id == picked[0]);
    Ok(Paired {
        url: url.map(|r| r.config.url.clone()),
        picked,
    })
}

fn owned(device: &Device) -> Vec<String> {
    device.picked().into_iter().map(str::to_owned).collect()
}
