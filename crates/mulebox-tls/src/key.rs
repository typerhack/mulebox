//! A key of a device, node, gateway or root: made where it is used, named with its algorithm (so a
//! later move to post-quantum signatures is a re-pairing), and known by its fingerprint.

use std::fmt;
use std::io::Write;
use std::path::Path;

use aws_lc_rs::digest;
use rcgen::{KeyPair, PublicKeyData};
use rustls::pki_types::PrivateKeyDer;

use crate::Error;

/// The signature algorithm of a key. Ed25519 by default; ECDSA P-256 where the key lives in
/// hardware (a Secure Enclave or a TPM), which has no Ed25519.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Algorithm {
    Ed25519,
    EcdsaP256,
}

impl Algorithm {
    /// The name kept beside a key and in pairing records.
    #[must_use]
    pub fn name(self) -> &'static str {
        match self {
            Self::Ed25519 => "ed25519",
            Self::EcdsaP256 => "ecdsa-p256",
        }
    }

    /// The algorithm a name stands for, or None for one mulebox does not know.
    #[must_use]
    pub fn from_name(name: &str) -> Option<Self> {
        [Self::Ed25519, Self::EcdsaP256]
            .into_iter()
            .find(|a| a.name() == name)
    }

    fn rcgen(self) -> &'static rcgen::SignatureAlgorithm {
        match self {
            Self::Ed25519 => &rcgen::PKCS_ED25519,
            Self::EcdsaP256 => &rcgen::PKCS_ECDSA_P256_SHA256,
        }
    }
}

/// The SHA-256 of a public key's `SubjectPublicKeyInfo`: how the gateway knows a device and how the
/// dev machine pins the gateway.
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
pub struct Fingerprint(pub [u8; 32]);

impl Fingerprint {
    /// The fingerprint of a `SubjectPublicKeyInfo` in DER.
    #[must_use]
    pub fn of_spki(spki_der: &[u8]) -> Self {
        let mut out = [0u8; 32];
        out.copy_from_slice(digest::digest(&digest::SHA256, spki_der).as_ref());
        Self(out)
    }

    /// The fingerprint as `sha256:<hex>`, as shown to a person on both ends at pairing.
    #[must_use]
    pub fn text(&self) -> String {
        use std::fmt::Write as _;
        self.0.iter().fold(String::from("sha256:"), |mut out, b| {
            let _ = write!(out, "{b:02x}");
            out
        })
    }

    /// The first 8 bytes in four groups, `3f2a 91bc 0d4e 77a1`: what a person compares on the
    /// dev machine and the node at pairing. The whole fingerprint is compared by the code.
    #[must_use]
    pub fn short(&self) -> String {
        self.0[..8]
            .chunks(2)
            .map(|pair| format!("{:02x}{:02x}", pair[0], pair[1]))
            .collect::<Vec<_>>()
            .join(" ")
    }
}

impl fmt::Debug for Fingerprint {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.text())
    }
}

/// A private key and its algorithm.
pub struct Key {
    pair: KeyPair,
    algorithm: Algorithm,
}

impl Key {
    /// A new key, made here with the system's randomness.
    ///
    /// # Errors
    /// When the crypto library cannot make one.
    pub fn generate(algorithm: Algorithm) -> Result<Self, Error> {
        Ok(Self {
            pair: KeyPair::generate_for(algorithm.rcgen())?,
            algorithm,
        })
    }

    /// A key read back from its PEM, with the algorithm kept beside it.
    ///
    /// # Errors
    /// When the PEM is not a key of that algorithm.
    pub fn from_pem(pem: &str, algorithm: Algorithm) -> Result<Self, Error> {
        let pair = KeyPair::from_pem_and_sign_algo(pem, algorithm.rcgen())?;
        Ok(Self { pair, algorithm })
    }

    #[must_use]
    pub fn algorithm(&self) -> Algorithm {
        self.algorithm
    }

    #[must_use]
    pub fn fingerprint(&self) -> Fingerprint {
        Fingerprint::of_spki(&self.pair.subject_public_key_info())
    }

    /// The private key as PEM, for [`write_private`](Self::write_private) only.
    #[must_use]
    pub fn pem(&self) -> String {
        self.pair.serialize_pem()
    }

    /// The private key for rustls.
    #[must_use]
    pub fn der(&self) -> PrivateKeyDer<'static> {
        PrivateKeyDer::Pkcs8(self.pair.serialize_der().into())
    }

    /// Writes the key's PEM to a new file only its owner can read. Refuses a file already there,
    /// so a key is never written over, and never follows a link to somewhere else.
    ///
    /// # Errors
    /// When the file exists or cannot be written.
    pub fn write_private(&self, path: &Path) -> Result<(), Error> {
        use std::os::unix::fs::OpenOptionsExt;
        let mut file = std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(path)?;
        file.write_all(self.pem().as_bytes())?;
        file.sync_all()?;
        Ok(())
    }

    /// The public half, for the root to issue a certificate to.
    #[must_use]
    pub fn public(&self) -> PublicKey {
        PublicKey {
            bits: self.pair.der_bytes().to_vec(),
            algorithm: self.algorithm,
        }
    }

    pub(crate) fn pair(&self) -> &KeyPair {
        &self.pair
    }
}

/// A public key, as a device sends it to be issued a certificate: its algorithm and its key bits,
/// never the private key.
pub struct PublicKey {
    bits: Vec<u8>,
    algorithm: Algorithm,
}

impl PublicKey {
    /// A public key from its algorithm and key bits, as sent at pairing (M27.4).
    #[must_use]
    pub fn new(algorithm: Algorithm, bits: Vec<u8>) -> Self {
        Self { bits, algorithm }
    }

    #[must_use]
    pub fn algorithm(&self) -> Algorithm {
        self.algorithm
    }

    #[must_use]
    pub fn bits(&self) -> &[u8] {
        &self.bits
    }

    #[must_use]
    pub fn fingerprint(&self) -> Fingerprint {
        Fingerprint::of_spki(&self.subject_public_key_info())
    }
}

impl PublicKeyData for PublicKey {
    fn der_bytes(&self) -> &[u8] {
        &self.bits
    }

    fn algorithm(&self) -> &'static rcgen::SignatureAlgorithm {
        self.algorithm.rcgen()
    }
}
