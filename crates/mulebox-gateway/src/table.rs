//! The devices table on the disk: `devices.json`, and beside it `picks.json` with the relays each device or node
//! was given and the hashes of its tokens at the further ones (design.md, Several relays).
//!
//! They are apart as a gateway from before several relays, put back by a failed upgrade, writes `devices.json`
//! whole with the fields it knows. It never writes `picks.json`, so a device the owner gave to another relay, or
//! to none, is not on the first again after it. Without a line there a device uses the first.

use std::collections::BTreeMap;
use std::path::Path;

use serde::{Deserialize, Serialize};

use crate::devices::{Device, Devices, FILE};
use crate::relays::FIRST;
use crate::store::{Store, peek_json};
use crate::{Error, reserve};

pub const PICKS: &str = "picks.json";

/// What one key was given, as [`Device`] has it.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
struct Pick {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    relays: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    hashes: BTreeMap<String, String>,
}

type Picks = BTreeMap<String, Pick>;

/// The table, read without the store's lock.
///
/// # Errors
/// A file that does not read.
pub fn peek(dir: &Path) -> Result<Devices, Error> {
    let mut table: Devices = peek_json(dir, FILE)?.unwrap_or_default();
    let picks: Picks = peek_json(dir, PICKS)?.unwrap_or_default();
    for device in table.all_mut() {
        if let Some(pick) = picks.get(&device.fingerprint) {
            overlay(device, pick);
        }
    }
    Ok(table)
}

fn overlay(device: &mut Device, pick: &Pick) {
    device.relays.clone_from(&pick.relays);
    device.relay_hashes.clone_from(&pick.hashes);
    if !device.uses(FIRST) {
        device.relay_hash = None; // given by a gateway that knew the first alone
    }
}

/// The table of an open store.
///
/// # Errors
/// As [`peek`].
pub fn read(store: &Store) -> Result<Devices, Error> {
    peek(store.dir())
}

/// Writes `table`: the picks first, so that a crash between the two never leaves a device on a relay it was
/// taken from.
///
/// # Errors
/// A store that cannot be written.
pub fn write(store: &Store, table: &Devices) -> Result<(), Error> {
    let before: Option<Picks> = store.read_json(PICKS)?;
    let mut picks = Picks::new();
    for device in table.all() {
        let Some(newest) = table.by_fingerprint(&device.fingerprint) else {
            continue;
        };
        let pick = Pick {
            relays: newest.relays.clone(),
            hashes: newest.relay_hashes.clone(),
        };
        if pick != Pick::default() {
            picks.insert(device.fingerprint.clone(), pick);
        }
    }
    // One relay, as most have, needs no such file.
    if before
        .as_ref()
        .map_or(!picks.is_empty(), |was| *was != picks)
    {
        store.write_json(PICKS, &picks)?;
    }
    let text =
        serde_json::to_string_pretty(table).map_err(|e| Error::Store(format!("{FILE}: {e}")))?;
    if store.read(FILE)?.as_ref() == Some(&text) {
        return Ok(()); // a change of the picks alone needs no room for this one
    }
    store.write(FILE, &text)
}

/// [`write`] for all that is no taking away, with the reserve made anew where it was given up (reserve.rs).
///
/// # Errors
/// As [`write`].
pub fn keep(store: &Store, table: &Devices) -> Result<(), Error> {
    write(store, table)?;
    reserve::keep(store);
    Ok(())
}
