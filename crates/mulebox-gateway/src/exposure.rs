//! What raises exposure needs the owner's 2FA code (design.md, Away mode, two locks): turning away
//! mode on, and raising a limit. The node's user may run the gateway's `request` as the gateway's
//! user through sudo, and jobs run as the node's user too, so that rule alone must not let a job
//! open the node to the relay: only what lowers exposure (away off, revoke, lower limits, reads)
//! passes without a code. Wrong codes count under `home`, with pairing's, so one lock-out covers
//! both. A code sent from away counts for the device that sent it (`require_code_from`), over all its
//! messages together, and never locks out `home` or another device.
//!
//! The coordinator asks the owner's word the same way for what an agent may not do alone, such as
//! a third boost in a row of one project's jobs (M16.13): `confirm` takes one code for it and
//! records what it was for. Its wrong codes count per asker the coordinator names (a dev machine's
//! key), under `steer <asker>`, apart from `home`, so a key that guesses can lock out only its own
//! confirmations: never another device's, pairing or away mode.
//! A code works once whatever it was for: the step used is the secret's, not an asker's.

use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::devices::Device;
use crate::pairing::{self, HOME};
use crate::store::Store;
use crate::two_factor::{self, TwoFactor};
use crate::{Error, Now, Settings};

/// Takes `code` for `what` (such as "turning away mode on"), or refuses.
///
/// # Errors
/// No code (`remote.code_needed`), no 2FA set up (`remote.two_factor_unset`), a wrong or used
/// code (`remote.code_wrong`) or a lock-out (`remote.code_locked`).
pub fn require_code(
    store: &Store,
    code: Option<&str>,
    what: &str,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<(), Error> {
    code_as(store, HOME, None, code, what, by, now, s)
}

/// Takes `code`, sent by `device` from away, for `what`, or refuses as [`require_code`] does.
///
/// # Errors
/// Those of [`require_code`].
pub fn require_code_from(
    store: &Store,
    device: &Device,
    code: Option<&str>,
    what: &str,
    now: Now,
    s: &Settings,
) -> Result<(), Error> {
    let (asker, by) = (
        two_factor::away_asker(&device.fingerprint),
        from_away(&device.name),
    );
    code_as(store, &asker, Some(&device.name), code, what, &by, now, s)
}

/// Who asked, in the audit log, for what the device `name` did from away.
#[must_use]
pub fn from_away(name: &str) -> String {
    format!("{name} from away")
}

/// The prefix of who asks a confirmation, for the count of wrong codes: never `home`.
pub const STEER: &str = "steer";

#[allow(clippy::too_many_arguments)]
fn code_as(
    store: &Store,
    asker: &str,
    device: Option<&str>,
    code: Option<&str>,
    what: &str,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<(), Error> {
    let factor: Option<TwoFactor> = store.read_json(two_factor::FILE)?;
    let Some(mut factor) = factor.filter(|f| f.confirmed) else {
        return Err(Error::refused(
            "remote.two_factor_unset",
            format!("{what} needs a 2FA code, and 2FA is not set up on the node"),
        ));
    };
    let Some(code) = code.map(str::trim).filter(|c| !c.is_empty()) else {
        return Err(Error::refused(
            "remote.code_needed",
            format!("{what} needs a code from your authenticator app (`--code`)"),
        ));
    };
    let outcome = factor.check(asker, code, now, s);
    if outcome.counts() {
        store.write_json(two_factor::FILE, &factor)?;
    }
    pairing::code_outcome(store, &outcome, device, by, now)
}

/// The longest `what` a confirmation records; longer is cut.
const MAX_WHAT: usize = 200;

/// Takes `code` as the owner's word for `what` (such as "boosting job j-1 of example-app"), and
/// records it in the audit log; nothing else changes here.
///
/// # Errors
/// An empty `what` (`remote.request_invalid`), and every refusal of [`require_code`].
pub fn confirm(
    store: &Store,
    code: Option<&str>,
    what: &str,
    asker: &str,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<Value, Error> {
    let what: String = what
        .chars()
        .filter(|c| !c.is_control())
        .take(MAX_WHAT)
        .collect();
    if what.trim().is_empty() {
        return Err(Error::refused(
            "remote.request_invalid",
            "a confirmation names what it is for (`what`)",
        ));
    }
    let asker: String = asker
        .chars()
        .filter(|c| !c.is_control())
        .take(MAX_WHAT)
        .collect();
    let asker = if asker.trim().is_empty() {
        STEER.to_owned()
    } else {
        format!("{STEER} {asker}")
    };
    code_as(store, &asker, None, code, &what, by, now, s)?;
    let mut record = Record::new(now, "confirmed");
    record.by = Some(by);
    record.detail = Some(&what);
    audit::write(store, &record)?;
    Ok(json!({"confirmed": what}))
}
