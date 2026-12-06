//! Time-based one-time codes (RFC 6238 over RFC 4226): HMAC-SHA1, 6 digits, 30 s steps, as every
//! authenticator app reads an `otpauth://` address.

use aws_lc_rs::{constant_time, hmac, rand};

use crate::{Error, Now};

pub const STEP_S: i64 = 30;
pub const DIGITS: usize = 6;
/// 160 bits, the size RFC 4226 recommends for SHA-1.
pub const SECRET_BYTES: usize = 20;

/// The 30 s step a time falls in.
#[must_use]
pub fn step_of(now: Now) -> i64 {
    now.div_euclid(STEP_S)
}

/// A new secret from the system's randomness.
///
/// # Errors
/// When the system gives no randomness.
pub fn new_secret() -> Result<Vec<u8>, Error> {
    let mut secret = vec![0u8; SECRET_BYTES];
    rand::fill(&mut secret).map_err(|_| Error::Store("no randomness from the system".into()))?;
    Ok(secret)
}

/// The code for one step (RFC 4226's dynamic truncation), as the app shows it.
#[must_use]
pub fn code_at(secret: &[u8], step: i64) -> String {
    let key = hmac::Key::new(hmac::HMAC_SHA1_FOR_LEGACY_USE_ONLY, secret);
    let counter = u64::try_from(step).unwrap_or(0).to_be_bytes();
    let tag = hmac::sign(&key, &counter);
    let mac = tag.as_ref();
    let offset = usize::from(mac[mac.len() - 1] & 0x0f);
    let bin = u32::from_be_bytes([
        mac[offset] & 0x7f,
        mac[offset + 1],
        mac[offset + 2],
        mac[offset + 3],
    ]);
    format!("{:06}", bin % 1_000_000)
}

/// What a code given at `now` is.
#[derive(Debug, PartialEq, Eq)]
pub enum Match {
    /// Right, for this step, which was never used.
    Fresh(i64),
    /// Right, but for a step already used: a code works once.
    Used,
    Wrong,
}

/// Checks `code` against the step before, the step of and the step after `now` (clocks a few
/// seconds apart, and a code typed as its step ends), refusing a step at or before `last_used`.
#[must_use]
pub fn check(secret: &[u8], code: &str, now: Now, last_used: Option<i64>) -> Match {
    let code = code.trim();
    if code.len() != DIGITS || !code.bytes().all(|b| b.is_ascii_digit()) {
        return Match::Wrong;
    }
    let step = step_of(now);
    let mut found = None;
    for s in [step - 1, step, step + 1] {
        // Every step is compared, in constant time, whatever matched before.
        if constant_time::verify_slices_are_equal(code_at(secret, s).as_bytes(), code.as_bytes())
            .is_ok()
        {
            found = Some(s);
        }
    }
    match found {
        Some(s) if last_used.is_some_and(|last| s <= last) => Match::Used,
        Some(s) => Match::Fresh(s),
        None => Match::Wrong,
    }
}

const BASE32: &[u8; 32] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

/// RFC 4648 base32 with no padding, as `otpauth://` addresses carry a secret.
#[must_use]
pub fn base32(bytes: &[u8]) -> String {
    let mut out = String::new();
    let (mut buffer, mut bits) = (0u32, 0u32);
    for &b in bytes {
        buffer = (buffer << 8) | u32::from(b);
        bits += 8;
        while bits >= 5 {
            bits -= 5;
            out.push(char::from(BASE32[((buffer >> bits) & 31) as usize]));
        }
    }
    if bits > 0 {
        out.push(char::from(BASE32[((buffer << (5 - bits)) & 31) as usize]));
    }
    out
}

/// Base32 back to bytes; None for a character it does not use.
#[must_use]
pub fn from_base32(text: &str) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let (mut buffer, mut bits) = (0u32, 0u32);
    for c in text.bytes().filter(|&c| c != b'=') {
        let value = BASE32.iter().position(|&x| x == c.to_ascii_uppercase())?;
        buffer = (buffer << 5) | u32::try_from(value).ok()?;
        bits += 5;
        if bits >= 8 {
            bits -= 8;
            out.push(u8::try_from((buffer >> bits) & 0xff).ok()?);
        }
    }
    Some(out)
}

/// The address an authenticator app takes from the QR code: `otpauth://totp/mulebox:<label>`.
#[must_use]
pub fn uri(secret: &[u8], label: &str) -> String {
    let label: String = label
        .bytes()
        .map(|b| {
            if b.is_ascii_alphanumeric() || b"-._".contains(&b) {
                char::from(b).to_string()
            } else {
                format!("%{b:02X}")
            }
        })
        .collect();
    format!(
        "otpauth://totp/mulebox:{label}?secret={}&issuer=mulebox&algorithm=SHA1&digits={DIGITS}&period={STEP_S}",
        base32(secret)
    )
}
