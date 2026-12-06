//! The root, its certificates and the key files.

mod common;

use common::{key, now, root};
use mulebox_tls::{Algorithm, Key, MAX_LEAF_DAYS, PublicKey, Role, TrustRoot};

#[test]
fn a_certificate_lasts_one_to_ninety_days() {
    let root = root();
    let device = key(Algorithm::Ed25519).public();
    for days in [0, MAX_LEAF_DAYS + 1, 365] {
        assert!(
            root.issue(Role::Device, "d", &device, days, now()).is_err(),
            "{days}"
        );
    }
    for days in [1, MAX_LEAF_DAYS] {
        assert!(
            root.issue(Role::Device, "d", &device, days, now()).is_ok(),
            "{days}"
        );
    }
}

#[test]
fn a_public_key_sent_as_algorithm_and_bits_keeps_its_fingerprint() {
    let device = key(Algorithm::EcdsaP256);
    let sent = device.public();
    let received = PublicKey::new(
        Algorithm::from_name("ecdsa-p256").unwrap(),
        sent.bits().to_vec(),
    );
    assert_eq!(received.fingerprint(), device.fingerprint());
    assert!(
        root()
            .issue(Role::Device, "d", &received, 30, now())
            .is_ok()
    );
}

#[test]
fn algorithms_are_known_by_name() {
    for algorithm in [Algorithm::Ed25519, Algorithm::EcdsaP256] {
        assert_eq!(Algorithm::from_name(algorithm.name()), Some(algorithm));
    }
    assert_eq!(Algorithm::from_name("rsa"), None);
}

#[test]
fn a_root_reads_back_with_its_own_key_only() {
    let root_key = key(Algorithm::Ed25519);
    let pem = root_key.pem();
    let root = TrustRoot::generate(root_key, now()).unwrap();
    let again = TrustRoot::from_pem(
        root.cert_pem(),
        Key::from_pem(&pem, Algorithm::Ed25519).unwrap(),
    )
    .unwrap();
    assert_eq!(again.fingerprint(), root.fingerprint());
    assert!(TrustRoot::from_pem(root.cert_pem(), key(Algorithm::Ed25519)).is_err());
}

#[test]
fn a_fingerprint_reads_as_sha256_hex() {
    let text = key(Algorithm::Ed25519).fingerprint().text();
    assert!(
        text.starts_with("sha256:") && text.len() == 7 + 64,
        "{text}"
    );
}

#[test]
fn a_key_file_is_its_owners_alone_and_never_written_over() {
    use std::os::unix::fs::{PermissionsExt, symlink};
    let dir = std::env::temp_dir().join(format!("mulebox-tls-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("device.key");
    let device = key(Algorithm::Ed25519);
    device.write_private(&path).unwrap();
    let mode = std::fs::metadata(&path).unwrap().permissions().mode() & 0o777;
    assert_eq!(mode, 0o600);
    let back = Key::from_pem(&std::fs::read_to_string(&path).unwrap(), Algorithm::Ed25519).unwrap();
    assert_eq!(back.fingerprint(), device.fingerprint());
    assert!(device.write_private(&path).is_err());
    let link = dir.join("link.key");
    symlink(dir.join("elsewhere"), &link).unwrap();
    assert!(device.write_private(&link).is_err());
    assert!(!dir.join("elsewhere").exists());
    std::fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_certificate_spans_at_most_its_days_and_names_its_role() {
    use x509_parser::prelude::{FromDer, X509Certificate};
    let root = root();
    let device = key(Algorithm::Ed25519);
    let der = root
        .issue(Role::Device, "d", &device.public(), MAX_LEAF_DAYS, now())
        .unwrap();
    let (_, cert) = X509Certificate::from_der(&der).unwrap();
    let span = cert.validity().not_after.timestamp() - cert.validity().not_before.timestamp();
    assert_eq!(span, i64::from(MAX_LEAF_DAYS) * 86_400);
    assert!(!cert.is_ca());
    let usage = cert.extended_key_usage().unwrap().unwrap().value;
    assert!(usage.client_auth && !usage.server_auth);
    assert!(cert.key_usage().unwrap().unwrap().value.digital_signature());
    let aki = x509_parser::oid_registry::OID_X509_EXT_AUTHORITY_KEY_IDENTIFIER;
    assert!(cert.extensions().iter().any(|e| e.oid == aki));
}

#[test]
fn a_short_fingerprint_is_the_first_eight_bytes_in_four_groups() {
    let fingerprint = key(Algorithm::Ed25519).fingerprint();
    let short = fingerprint.short();
    assert_eq!(short.len(), 19, "{short}");
    assert_eq!(short.replace(' ', ""), fingerprint.text()[7..23]);
}
