//! The owner's one 2FA secret (design.md, 2FA, asked once; Decided, 4): one entry in the app for
//! all their devices. Made by `init` (setup.rs), or by the first pairing when trying it out, and
//! in force once its first code came back; a code works once; wrong codes are counted per asker,
//! and too many lock that asker out. A device away has all day to guess, so each of its lock-outs in
//! a row lasts twice as long as the one before, up to a day (design.md, Always connected).

use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

use crate::totp::{self, Match};
use crate::{DAY, Error, Now, Settings};

pub const FILE: &str = "two_factor.json";

#[derive(Serialize, Deserialize)]
pub struct TwoFactor {
    /// Base32, as the app has it.
    secret: String,
    /// False until a first code proved the app has it.
    pub confirmed: bool,
    pub made_at: Now,
    /// The last step a code was taken for: no code of it or before works again.
    last_step: Option<i64>,
    /// Wrong codes by asker: `home`, `steer <key>` (exposure.rs) or [`away_asker`].
    #[serde(default)]
    failures: BTreeMap<String, Failures>,
}

#[derive(Default, Serialize, Deserialize)]
struct Failures {
    count: u32,
    locked_until: Option<Now>,
    /// Lock-outs in a row, with no right code between them.
    #[serde(default)]
    in_a_row: u32,
    /// Whether a code came during this lock-out: only the first is written down.
    #[serde(default)]
    tried: bool,
}

/// What a device away counts under: its certificate's key, never the name it goes by.
const AWAY: &str = "away ";

/// Who asks when the device of `fingerprint` sends a code from away.
#[must_use]
pub fn away_asker(fingerprint: &str) -> String {
    format!("{AWAY}{fingerprint}")
}

/// How long `who`'s next lock-out lasts, after `in_a_row` before it.
fn lock_s(who: &str, in_a_row: u32, settings: &Settings) -> i64 {
    let first = settings.lock_minutes * 60;
    if !who.starts_with(AWAY) {
        return first;
    }
    first.saturating_mul(1 << in_a_row.min(16)).min(DAY)
}

/// How a code went.
#[derive(Debug, PartialEq, Eq)]
pub enum Outcome {
    Right,
    /// Wrong or already used; `left` more before a lock-out of `lock_s`.
    Wrong {
        used: bool,
        left: u32,
        lock_s: i64,
    },
    /// This one locked the asker out, until then.
    NowLocked {
        until: Now,
    },
    /// Locked out before this code, which was not looked at.
    Locked {
        until: Now,
        first: bool,
    },
}

impl Outcome {
    /// Whether it is written down, in the state and the audit log. A code sent again and again during
    /// a lock-out changes nothing, and would push other lines out of the owner's view.
    #[must_use]
    pub fn counts(&self) -> bool {
        !matches!(self, Self::Locked { first: false, .. })
    }
}

impl TwoFactor {
    /// A new secret, not yet confirmed.
    ///
    /// # Errors
    /// When the system gives no randomness.
    pub fn new(now: Now) -> Result<Self, Error> {
        Ok(Self {
            secret: totp::base32(&totp::new_secret()?),
            confirmed: false,
            made_at: now,
            last_step: None,
            failures: BTreeMap::new(),
        })
    }

    /// The `otpauth://` address for the QR code.
    #[must_use]
    pub fn uri(&self, label: &str) -> String {
        totp::uri(&self.bytes(), label)
    }

    /// The secret as base32, for typing into an app that cannot scan.
    #[must_use]
    pub fn secret_text(&self) -> &str {
        &self.secret
    }

    fn bytes(&self) -> Vec<u8> {
        totp::from_base32(&self.secret).unwrap_or_default()
    }

    /// Takes the first code from the app the owner just set up at `init`, which proves the app
    /// has the secret: then it is confirmed, and that code's step used. Wrong codes are not
    /// counted: whoever runs `init` is the gateway's user already.
    pub fn confirm_first(&mut self, code: &str, now: Now) -> bool {
        if let Match::Fresh(step) = totp::check(&self.bytes(), code, now, self.last_step) {
            self.last_step = Some(step);
            self.confirmed = true;
            return true;
        }
        false
    }

    /// Checks a code from `who` at `now`, counting a wrong one. The caller saves this state
    /// for every outcome that [`Outcome::counts`], so a count or lock-out survives the request.
    pub fn check(&mut self, who: &str, code: &str, now: Now, settings: &Settings) -> Outcome {
        let entry = self.failures.entry(who.to_owned()).or_default();
        if let Some(until) = entry.locked_until {
            if now < until {
                let first = !std::mem::replace(&mut entry.tried, true);
                return Outcome::Locked { until, first };
            }
            entry.locked_until = None;
        }
        let found = totp::check(&self.bytes(), code, now, self.last_step);
        let entry = self.failures.entry(who.to_owned()).or_default();
        if let Match::Fresh(step) = found {
            self.last_step = Some(step);
            self.failures.remove(who);
            return Outcome::Right;
        }
        entry.count += 1;
        let lock_s = lock_s(who, entry.in_a_row, settings);
        if entry.count >= settings.wrong_codes {
            let until = now + lock_s;
            *entry = Failures {
                count: 0,
                locked_until: Some(until),
                in_a_row: entry.in_a_row.saturating_add(1),
                tried: false,
            };
            return Outcome::NowLocked { until };
        }
        Outcome::Wrong {
            used: found == Match::Used,
            left: settings.wrong_codes - entry.count,
            lock_s,
        }
    }

    /// Until when no code of `who`'s is looked at, if so at `now`.
    #[must_use]
    pub fn locked_until(&self, who: &str, now: Now) -> Option<Now> {
        self.failures.get(who)?.locked_until.filter(|u| now < *u)
    }
}
