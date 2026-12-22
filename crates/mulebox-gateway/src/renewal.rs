//! A node in another place keeps its certificate by itself (design.md, Nodes in other places): no
//! one is there to pair it again every 90 days, as a dev machine is. Once a day it asks with
//! `renew <when the one it holds ends>`; with [`RENEW_DAYS`] or fewer left it gets a new one for
//! the same key, name and role, and nothing else changes. What it holds is its own word, so one it
//! could not save is made again on a later day; a word that is not true gets it only what it may
//! have anyway, at most once a day. A node revoked, or unused for 30 days, asks nothing.

use mulebox_tls::{MAX_LEAF_DAYS, Role as CertRole};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::authority::{self, RENEW_DAYS};
use crate::devices::{self, Devices, Role};
use crate::pairing::public_key;
use crate::store::Store;
use crate::{DAY, Error, Now, Settings};

pub const OP: &str = "renew";

/// The answer to a node's `renew`: a certificate and when it ends, or `certificate: null` while
/// the one it holds lasts.
///
/// # Errors
/// A key that is no trusted node's, or a store that does not read or write.
pub fn renew(
    store: &Store,
    fingerprint: &str,
    held_until: &str,
    now: Now,
    settings: &Settings,
) -> Result<Value, Error> {
    let held: Now = held_until.parse().map_err(|_| {
        Error::refused(
            "remote.request_invalid",
            "give when the certificate ends, in seconds since 1970",
        )
    })?;
    let mut table: Devices = store.read_json(devices::FILE)?.unwrap_or_default();
    let node = table.admit(fingerprint, now, settings)?.clone();
    let key = match (node.role, node.public_key.as_deref()) {
        (Role::Node, Some(bits)) => public_key(&node.algorithm, bits)?,
        _ => {
            return Err(Error::refused(
                "remote.not_allowed",
                "only a node in another place renews its certificate",
            ));
        }
    };
    let whole = i64::from(MAX_LEAF_DAYS) * DAY;
    let made_today = node.cert_until > now + whole - DAY;
    if held - now > RENEW_DAYS * DAY || made_today {
        store.write_json(devices::FILE, &table)?; // used today, which keeps its trust
        return Ok(json!({"certificate": null, "until": node.cert_until}));
    }
    let authority = authority::load(store)?
        .ok_or_else(|| Error::Store(format!("{} is missing", authority::FILE)))?;
    let cert = authority.root.issue(
        CertRole::Node,
        &node.name,
        &key,
        MAX_LEAF_DAYS,
        authority::at(now)?,
    )?;
    let mut record = Record::new(now, "node_cert_renewed");
    record.device = Some(&node.name);
    record.fingerprint = Some(&node.fingerprint);
    audit::write(store, &record)?;
    let until = authority::until(now);
    if let Some(kept) = table.live_mut(&node.name) {
        kept.cert_until = until;
    }
    store.write_json(devices::FILE, &table)?;
    Ok(json!({"certificate": authority::pem("CERTIFICATE", &cert), "until": until}))
}
