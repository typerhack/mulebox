//! A manifest's signature: Ed25519 over a domain prefix and the manifest's exact bytes, so a
//! signature made for anything else never passes as one. Its file, `<manifest>.sig`:
//!
//! ```text
//! mulebox-release-signature 1
//! key <16 hex: the key's id>
//! sig <128 hex>
//! ```

use aws_lc_rs::rand::SystemRandom;
use aws_lc_rs::signature::{ED25519, Ed25519KeyPair, KeyPair as _, UnparsedPublicKey};
use mulebox_common::hex;

use crate::keys::TrustedKey;

const DOMAIN: &[u8] = b"mulebox-release-manifest-v1\n";
const HEADER: &str = "mulebox-release-signature 1";

/// A key's id: the first 8 bytes of the SHA-256 of its public key, as hex.
#[must_use]
pub fn key_id(public: &[u8]) -> String {
    crate::sha256_hex(public)[..16].to_owned()
}

/// Checks `sig_text` over `manifest` with one of `keys`; the id of the key that signed it.
///
/// # Errors
/// Not a signature file, a key not trusted, or a signature that does not match.
pub fn verify(manifest: &[u8], sig_text: &str, keys: &[TrustedKey]) -> Result<String, String> {
    let lines: Vec<&str> = sig_text.lines().collect();
    let [HEADER, key, sig] = lines.as_slice() else {
        return Err("not a mulebox release signature".into());
    };
    let (Some(id), Some(sig)) = (key.strip_prefix("key "), sig.strip_prefix("sig ")) else {
        return Err("not a mulebox release signature".into());
    };
    let trusted = keys
        .iter()
        .find(|k| key_id(k.public) == id)
        .ok_or_else(|| {
            format!("the release was signed by key {id}, which this program does not trust")
        })?;
    let sig = hex::decode(sig)
        .filter(|s| s.len() == 64)
        .ok_or("the signature is not 64 bytes of hex")?;
    UnparsedPublicKey::new(&ED25519, trusted.public)
        .verify(&signed(manifest), &sig)
        .map_err(|_| "the signature does not match the manifest".to_owned())?;
    Ok(id.to_owned())
}

/// Signs `manifest` with the key in `pkcs8` (the maintainer's, never CI's); the signature file.
///
/// # Errors
/// Not an Ed25519 key.
pub fn sign(manifest: &[u8], pkcs8: &[u8]) -> Result<String, String> {
    let pair = Ed25519KeyPair::from_pkcs8(pkcs8).map_err(|e| format!("the key: {e}"))?;
    let sig = pair.sign(&signed(manifest));
    Ok(format!(
        "{HEADER}\nkey {}\nsig {}\n",
        key_id(pair.public_key().as_ref()),
        hex::encode(sig.as_ref())
    ))
}

/// A new key: its PKCS#8 private document and its public key.
///
/// # Errors
/// The system's randomness failing.
pub fn generate() -> Result<(Vec<u8>, Vec<u8>), String> {
    let doc = Ed25519KeyPair::generate_pkcs8(&SystemRandom::new()).map_err(|e| e.to_string())?;
    let pair = Ed25519KeyPair::from_pkcs8(doc.as_ref()).map_err(|e| e.to_string())?;
    Ok((doc.as_ref().to_vec(), pair.public_key().as_ref().to_vec()))
}

fn signed(manifest: &[u8]) -> Vec<u8> {
    [DOMAIN, manifest].concat()
}
