//! Admission tokens: 32 random bytes in hex behind a prefix that says whose they are. Only their
//! SHA-256 is kept; a shown token is hashed and looked up, so nothing compares secrets byte by
//! byte. A token admits to the relay only and gives no right in mulebox (design.md, The relay).

use aws_lc_rs::{digest, rand};

/// A home's token: its coordinator's control and accept connections.
pub const HOME: &str = "mbh1_";
/// A device's token, made and listed by its home's gateway.
pub const DEVICE: &str = "mbd1_";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Home,
    Device,
}

/// A new token of `kind`.
///
/// # Panics
/// When the system has no randomness to give, where nothing safe can be made.
#[must_use]
pub fn generate(kind: Kind) -> String {
    let mut bytes = [0u8; 32];
    rand::fill(&mut bytes).expect("the system's random numbers");
    let prefix = match kind {
        Kind::Home => HOME,
        Kind::Device => DEVICE,
    };
    format!("{prefix}{}", mulebox_common::hex::encode(&bytes))
}

/// What a shown token is, by its shape alone; None for anything that is not a token.
#[must_use]
pub fn kind(token: &str) -> Option<Kind> {
    let (kind, rest) = if let Some(rest) = token.strip_prefix(HOME) {
        (Kind::Home, rest)
    } else {
        (Kind::Device, token.strip_prefix(DEVICE)?)
    };
    is_hex(rest, 64).then_some(kind)
}

/// The SHA-256 of a token, in lowercase hex: what is kept and compared.
#[must_use]
pub fn hash(token: &str) -> String {
    mulebox_common::hex::encode(digest::digest(&digest::SHA256, token.as_bytes()).as_ref())
}

/// Whether `text` is a hash as [`hash`] gives it.
#[must_use]
pub fn is_hash(text: &str) -> bool {
    is_hex(text, 64)
}

/// A short, safe form of a hash for logs: never the token, never the whole hash.
#[must_use]
pub fn short(hash: &str) -> &str {
    hash.get(..12).unwrap_or(hash)
}

/// Whether a name or label is 1 to 64 of letters, digits, dots, dashes and underscores.
#[must_use]
pub fn is_label(text: &str) -> bool {
    (1..=64).contains(&text.len())
        && text
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-' | b'_'))
}

fn is_hex(text: &str, len: usize) -> bool {
    text.len() == len && text.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

#[cfg(test)]
mod tests {
    use super::{Kind, generate, hash, is_hash, is_label, kind};

    #[test]
    fn a_token_says_whose_it_is_and_hashes_to_hex() {
        let home = generate(Kind::Home);
        let device = generate(Kind::Device);
        assert_eq!(kind(&home), Some(Kind::Home));
        assert_eq!(kind(&device), Some(Kind::Device));
        assert_ne!(home, generate(Kind::Home));
        assert!(is_hash(&hash(&home)));
        assert_ne!(hash(&home), hash(&device));
    }

    #[test]
    fn anything_else_is_no_token() {
        for text in [
            "",
            "mbh1_",
            "mbh1_abc",
            "mbx1_00",
            "Bearer x",
            &"a".repeat(69),
        ] {
            assert_eq!(kind(text), None, "{text}");
        }
        let upper = format!("mbh1_{}", "A".repeat(64));
        assert_eq!(kind(&upper), None);
    }

    #[test]
    fn labels_are_short_and_plain() {
        assert!(is_label("home-1.a_b"));
        assert!(!is_label(""));
        assert!(!is_label("a b"));
        assert!(!is_label(&"a".repeat(65)));
    }
}
