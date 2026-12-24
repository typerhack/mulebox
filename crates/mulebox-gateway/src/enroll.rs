//! 2FA set up on the dashboard's page (design.md, 2FA without a relay). `offer` is the end of the
//! one sudo step (`init --on-page`), run by the owner as the gateway's user at the node's
//! terminal: it shows a one-time key and keeps its hash. `begin` and `finish` are requests, which
//! anything running as the node's user may send, a job included: without the key they show and
//! change nothing. Whoever gives it is shown a new secret, kept once its first code came back.

use aws_lc_rs::{constant_time, digest, rand};
use mulebox_common::{hex, qr};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::store::Store;
use crate::two_factor::{self, TwoFactor};
use crate::{Error, Now, authority, pairing, totp};

pub const FILE: &str = "enroll.json";
/// How long a key works, for one setup.
pub const MINUTES: i64 = 15;
/// Wrong keys before it is gone.
pub const TRIES: u32 = 5;
/// 80 bits: 16 characters to type, in groups of four.
const KEY_BYTES: usize = 10;
const BY: &str = "the gateway's user on the node, at init";

#[derive(Serialize, Deserialize)]
struct Offer {
    key_hash: String,
    until: Now,
    tries_left: u32,
    label: String,
    /// The secret shown for the key, so a page loaded again shows the same one.
    #[serde(default)]
    fresh: Option<TwoFactor>,
}

fn plain(key: &str) -> String {
    key.chars()
        .filter(char::is_ascii_alphanumeric)
        .map(|c| c.to_ascii_uppercase())
        .collect()
}

fn hash(key: &str) -> String {
    hex::encode(digest::digest(&digest::SHA256, plain(key).as_bytes()).as_ref())
}

/// Whether 2FA is in force: a secret whose first code came back.
///
/// # Errors
/// When the store does not read.
pub fn confirmed(store: &Store) -> Result<bool, Error> {
    let found: Option<TwoFactor> = store.read_json(two_factor::FILE)?;
    Ok(found.is_some_and(|f| f.confirmed))
}

/// Until when a one-time key waits to be typed, for the page to ask for it.
///
/// # Errors
/// When the store does not read.
pub fn waiting(store: &Store, now: Now) -> Result<Option<Now>, Error> {
    let offer: Option<Offer> = store.read_json(FILE)?;
    Ok(offer.map(|o| o.until).filter(|until| now < *until))
}

/// A new one-time key, in groups of four, in place of any before; None when 2FA is set up
/// already, which it never changes.
///
/// # Errors
/// No randomness, or a store that cannot be written.
pub fn offer(store: &Store, label: &str, now: Now) -> Result<Option<String>, Error> {
    authority::load_or_make(store, now, BY)?;
    if confirmed(store)? {
        return Ok(None);
    }
    let mut bytes = [0u8; KEY_BYTES];
    rand::fill(&mut bytes).map_err(|_| Error::Store("no randomness from the system".into()))?;
    let key = totp::base32(&bytes);
    store.write_json(
        FILE,
        &Offer {
            key_hash: hash(&key),
            until: now + MINUTES * 60,
            tries_left: TRIES,
            label: label.to_owned(),
            fresh: None,
        },
    )?;
    let mut record = Record::new(now, "two_factor_offered");
    record.by = Some(BY);
    audit::write(store, &record)?;
    let groups: Vec<String> = key
        .as_bytes()
        .chunks(4)
        .map(|c| String::from_utf8_lossy(c).into_owned())
        .collect();
    Ok(Some(groups.join("-")))
}

/// The offer `key` opens, counting a wrong key; the last wrong one ends it.
fn opened(store: &Store, key: &str, by: &str, now: Now) -> Result<Offer, Error> {
    if confirmed(store)? {
        store.remove(FILE)?;
        return Err(Error::refused(
            "remote.two_factor_set",
            "2FA is set up already: nothing changed",
        ));
    }
    let offer: Option<Offer> = store.read_json(FILE)?;
    let Some(mut offer) = offer.filter(|o| now < o.until) else {
        store.remove(FILE)?;
        return Err(Error::refused(
            "remote.setup_key_expired",
            "no one-time key is waiting: it was never made, was used, or ran out",
        ));
    };
    let given = hash(key);
    if constant_time::verify_slices_are_equal(given.as_bytes(), offer.key_hash.as_bytes()).is_ok() {
        return Ok(offer);
    }
    offer.tries_left = offer.tries_left.saturating_sub(1);
    let left = offer.tries_left;
    if left == 0 {
        store.remove(FILE)?;
    } else {
        store.write_json(FILE, &offer)?;
    }
    let mut record = Record::new(now, "two_factor_key_wrong");
    record.by = Some(by);
    audit::write(store, &record)?;
    Err(if left == 0 {
        Error::refused(
            "remote.setup_key_expired",
            "that was the last wrong key: this one-time key is gone, make a new one",
        )
    } else {
        Error::refused(
            "remote.setup_key_wrong",
            format!("that is not the one-time key; {left} more tries"),
        )
    })
}

#[derive(Deserialize)]
pub struct Begin {
    #[serde(default)]
    pub key: String,
}

#[derive(Deserialize)]
pub struct Finish {
    #[serde(default)]
    pub key: String,
    #[serde(default)]
    pub code: String,
}

/// The new secret for whoever holds the key: as text, and as a QR code's rows of 0 and 1.
///
/// # Errors
/// A wrong, used or expired key, 2FA set up already, or a store that cannot be used.
pub fn begin(store: &Store, ask: &Begin, by: &str, now: Now) -> Result<Value, Error> {
    let mut offer = opened(store, &ask.key, by, now)?;
    let fresh = match offer.fresh.take() {
        Some(kept) => kept,
        None => TwoFactor::new(now)?,
    };
    let rows = qr::rows(&fresh.uri(&offer.label))
        .map_err(|e| Error::refused("remote.internal", format!("the QR code: {e}")))?;
    let reply = json!({
        "secret": fresh.secret_text(), "qr": rows, "label": offer.label, "until": offer.until,
    });
    offer.fresh = Some(fresh);
    store.write_json(FILE, &offer)?;
    Ok(reply)
}

/// Keeps the secret once `code` proves the app has it; the key is then used up.
///
/// # Errors
/// As [`begin`], or a code the app does not show now (`remote.code_wrong`: try the next one).
pub fn finish(store: &Store, ask: &Finish, by: &str, now: Now) -> Result<Value, Error> {
    let offer = opened(store, &ask.key, by, now)?;
    let Some(mut fresh) = offer.fresh else {
        return Err(Error::refused(
            "remote.request_invalid",
            "no secret was shown for this key yet",
        ));
    };
    if !fresh.confirm_first(&ask.code, now) {
        return Err(Error::refused(
            "remote.code_wrong",
            "that is not the code the app shows now",
        ));
    }
    let mut record = Record::new(now, "two_factor_set");
    record.by = Some(by);
    audit::write(store, &record)?;
    store.write_json(two_factor::FILE, &fresh)?;
    store.remove(FILE)?;
    store.remove(pairing::PENDING)?;
    Ok(json!({"two_factor": "set"}))
}
