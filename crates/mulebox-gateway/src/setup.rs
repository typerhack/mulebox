//! `init`, the last command of the one-time sudo step (docs/install.md, Pairing a dev machine):
//! run by the owner as the gateway's user, at the node's terminal, it makes the trust root and the
//! owner's 2FA secret, shows the secret as a QR code and as text, and keeps it only once the
//! first code from the app came back. Pairing never makes a secret in the gateway's own store,
//! so nothing running as the node's user, a job included, can set 2FA up before the owner does
//! (design.md, Pairing as built).

use std::path::Path;

use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::authority::{self, Authority};
use crate::store::Store;
use crate::two_factor::{self, TwoFactor};
use crate::{Error, Now, pairing};

/// Codes the owner may type before `init` gives up, keeping nothing.
pub const TRIES: u32 = 3;
const BY: &str = "the gateway's user on the node, at init";

/// The person at the terminal: what `init` shows them and the codes they type.
pub trait Owner {
    fn show(&mut self, text: &str);
    /// The next code typed, or None when no more input comes.
    fn code(&mut self) -> Option<String>;
}

fn state(authority: &Authority, made: bool) -> Value {
    json!({
        "two_factor": "set",
        "made": made,
        "root": authority.root.fingerprint().text(),
        "gateway_pin": authority.gateway_pin.text(),
        "gateway_short": authority.gateway_pin.short(),
    })
}

fn confirmed(store: &Store) -> Result<bool, Error> {
    let found: Option<TwoFactor> = store.read_json(two_factor::FILE)?;
    Ok(found.is_some_and(|f| f.confirmed))
}

/// Sets the store up: the trust root, then a 2FA secret confirmed by a code. A store whose 2FA is
/// set up already is left as it is (`made: false`); `reset-2fa` first to make a new secret.
///
/// # Errors
/// No code given or too many wrong ones (`remote.code_needed`, `remote.code_wrong`: nothing is
/// kept but the root), or a store that cannot be used.
pub fn init(
    dir: &Path,
    label: &str,
    owner: &mut impl Owner,
    clock: &dyn Fn() -> Now,
) -> Result<Value, Error> {
    let mut fresh = {
        let store = Store::open(dir)?;
        let authority = authority::load_or_make(&store, clock(), BY)?;
        if confirmed(&store)? {
            return Ok(state(&authority, false));
        }
        TwoFactor::new(clock())?
    }; // the store's lock is let go while the owner scans
    let picture = mulebox_common::qr::draw(&fresh.uri(label))
        .map_err(|e| Error::refused("remote.internal", format!("the QR code: {e}")))?;
    owner.show("Scan this QR code with your authenticator app (any TOTP app):");
    owner.show(&picture);
    owner.show(&format!(
        "or type this secret into it: {}",
        fresh.secret_text()
    ));
    for tried in 1..=TRIES {
        let Some(code) = owner.code() else {
            return Err(Error::refused(
                "remote.code_needed",
                "no code was given, so no 2FA secret was kept: run init again",
            ));
        };
        if fresh.confirm_first(&code, clock()) {
            break;
        }
        if tried == TRIES {
            return Err(Error::refused(
                "remote.code_wrong",
                format!(
                    "{TRIES} codes were not the app's, so no 2FA secret was kept: run init again"
                ),
            ));
        }
        owner.show(&format!(
            "that is not the code the app shows now; {} more tries",
            TRIES - tried
        ));
    }
    let store = Store::open(dir)?;
    if confirmed(&store)? {
        return Err(Error::Store(
            "2FA was set up by another init meanwhile; this secret was not kept".into(),
        ));
    }
    let mut record = Record::new(clock(), "two_factor_set");
    record.by = Some(BY);
    audit::write(&store, &record)?;
    store.write_json(two_factor::FILE, &fresh)?;
    store.remove(pairing::PENDING)?;
    let authority = authority::load(&store)?
        .ok_or_else(|| Error::Store("the trust root went missing during init".into()))?;
    Ok(state(&authority, true))
}
