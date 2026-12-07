//! What raises exposure needs the owner's 2FA code (design.md, Away mode, two locks): turning away
//! mode on, and raising a limit. The node's user may run the gateway's `request` as the gateway's
//! user through sudo, and jobs run as the node's user too, so that rule alone must not let a job
//! open the node to the relay: only what lowers exposure (away off, revoke, lower limits, reads)
//! passes without a code. Wrong codes count under `home`, with pairing's, so one lock-out covers
//! both.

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
    let outcome = factor.check(HOME, code, now, s);
    store.write_json(two_factor::FILE, &factor)?;
    pairing::code_outcome(store, &outcome, None, by, now, s)
}
