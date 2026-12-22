//! The trust root and the gateway's own key, made at the first pairing and kept in the store
//! (design.md, Encryption). The dev machine pins the gateway's key; the root signs every device.

use mulebox_tls::{Algorithm, Fingerprint, Key, MAX_LEAF_DAYS, Role, TrustRoot};
use rustls::pki_types::pem::PemObject as _;
use rustls::pki_types::{CertificateDer, PrivateKeyDer};
use serde::{Deserialize, Serialize};
use time::OffsetDateTime;

use crate::audit::{self, Record};
use crate::store::Store;
use crate::{DAY, Error, Now};

pub const FILE: &str = "authority.json";
const ROOT_KEY: &str = "root.key";
const ROOT_CERT: &str = "root.crt";
const GATEWAY_KEY: &str = "gateway.key";
const GATEWAY_CERT: &str = "gateway.crt";

#[derive(Serialize, Deserialize)]
struct Saved {
    algorithm: String,
    root: String,
    gateway: String,
    made_at: Now,
    /// When the gateway's certificate ends (since 1.70.0, which renews it; before, 90 days after
    /// `made_at`).
    #[serde(default)]
    gateway_until: Option<Now>,
}

/// Renewed when this little of the gateway's certificate, or a node's (renewal.rs), is left.
pub const RENEW_DAYS: i64 = 30;

/// What the gateway's TLS serves with.
pub struct Identity {
    pub root: CertificateDer<'static>,
    pub cert: CertificateDer<'static>,
    pub key: PrivateKeyDer<'static>,
    pub cert_until: Now,
}

pub struct Authority {
    pub root: TrustRoot,
    pub gateway_pin: Fingerprint,
}

/// A Unix time as the certificates take it.
///
/// # Errors
/// When the time is out of range.
pub fn at(now: Now) -> Result<OffsetDateTime, Error> {
    OffsetDateTime::from_unix_timestamp(now).map_err(|e| Error::Store(format!("time: {e}")))
}

/// The authority in the store, or None before the first pairing.
///
/// # Errors
/// When its files do not read, or the keys are not their certificates'.
pub fn load(store: &Store) -> Result<Option<Authority>, Error> {
    let Some(record) = store.read_json::<Saved>(FILE)? else {
        return Ok(None);
    };
    let algorithm = Algorithm::from_name(&record.algorithm)
        .ok_or_else(|| Error::Store(format!("unknown algorithm {}", record.algorithm)))?;
    let read = |name: &str| {
        store
            .read(name)?
            .ok_or_else(|| Error::Store(format!("{name} is missing")))
    };
    let root = TrustRoot::from_pem(
        &read(ROOT_CERT)?,
        Key::from_pem(&read(ROOT_KEY)?, algorithm)?,
    )?;
    let gateway = Key::from_pem(&read(GATEWAY_KEY)?, algorithm)?;
    if root.fingerprint().text() != record.root || gateway.fingerprint().text() != record.gateway {
        return Err(Error::Store(format!(
            "{FILE} does not name the keys beside it"
        )));
    }
    Ok(Some(Authority {
        root,
        gateway_pin: gateway.fingerprint(),
    }))
}

/// The authority, made now if there is none: a new root and a gateway key with its certificate.
///
/// # Errors
/// When the keys cannot be made or written.
pub fn load_or_make(store: &Store, now: Now, by: &str) -> Result<Authority, Error> {
    if let Some(found) = load(store)? {
        return Ok(found);
    }
    let algorithm = Algorithm::Ed25519;
    let root = TrustRoot::generate(Key::generate(algorithm)?, at(now)?)?;
    let gateway = Key::generate(algorithm)?;
    let cert = root.issue(
        Role::Gateway,
        "gateway",
        &gateway.public(),
        MAX_LEAF_DAYS,
        at(now)?,
    )?;
    let root_text = root.fingerprint().text();
    let mut record = Record::new(now, "root_made");
    record.fingerprint = Some(&root_text);
    record.by = Some(by);
    audit::write(store, &record)?;
    store.write(ROOT_KEY, &root.key_pem())?;
    store.write(ROOT_CERT, root.cert_pem())?;
    store.write(GATEWAY_KEY, &gateway.pem())?;
    store.write(GATEWAY_CERT, &pem("CERTIFICATE", &cert))?;
    store.write_json(
        FILE,
        &Saved {
            algorithm: algorithm.name().into(),
            root: root_text,
            gateway: gateway.fingerprint().text(),
            made_at: now,
            gateway_until: Some(until(now)),
        },
    )?;
    Ok(Authority {
        gateway_pin: gateway.fingerprint(),
        root,
    })
}

/// When a certificate made at `now` for [`MAX_LEAF_DAYS`] ends (issue starts it 5 minutes back).
pub(crate) fn until(now: Now) -> Now {
    now - 300 + i64::from(MAX_LEAF_DAYS) * DAY
}

/// The gateway's certificate, key and root, to serve the inner TLS with. A certificate with
/// [`RENEW_DAYS`] or fewer left is renewed first, for the same key, so devices' pins still hold.
///
/// # Errors
/// No authority yet (`remote.two_factor_unset`: the init step makes it), or files that do not
/// read.
pub fn identity(store: &Store, now: Now) -> Result<Identity, Error> {
    let mut saved: Saved = store.read_json(FILE)?.ok_or_else(|| {
        Error::refused(
            "remote.two_factor_unset",
            "the gateway has no trust root yet: the owner runs its init step first",
        )
    })?;
    let authority = load(store)?.ok_or_else(|| Error::Store(format!("{FILE} is missing")))?;
    let algorithm = Algorithm::from_name(&saved.algorithm)
        .ok_or_else(|| Error::Store(format!("unknown algorithm {}", saved.algorithm)))?;
    let read = |name: &str| {
        store
            .read(name)?
            .ok_or_else(|| Error::Store(format!("{name} is missing")))
    };
    let key = Key::from_pem(&read(GATEWAY_KEY)?, algorithm)?;
    let mut cert_until = saved.gateway_until.unwrap_or_else(|| until(saved.made_at));
    if cert_until - now <= RENEW_DAYS * DAY {
        let cert = authority.root.issue(
            Role::Gateway,
            "gateway",
            &key.public(),
            MAX_LEAF_DAYS,
            at(now)?,
        )?;
        let mut record = Record::new(now, "gateway_cert_renewed");
        record.fingerprint = Some(&saved.gateway);
        audit::write(store, &record)?;
        store.write(GATEWAY_CERT, &pem("CERTIFICATE", &cert))?;
        cert_until = until(now);
        saved.gateway_until = Some(cert_until);
        store.write_json(FILE, &saved)?;
    }
    let cert = CertificateDer::from_pem_slice(read(GATEWAY_CERT)?.as_bytes())
        .map_err(|e| Error::Store(format!("{GATEWAY_CERT}: {e}")))?;
    Ok(Identity {
        root: authority.root.cert().clone(),
        cert,
        key: key.der(),
        cert_until,
    })
}

/// DER as PEM, for a certificate sent back at pairing.
#[must_use]
pub fn pem(label: &str, der: &[u8]) -> String {
    const B64: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut body = String::new();
    for chunk in der.chunks(3) {
        let n = chunk
            .iter()
            .enumerate()
            .fold(0u32, |n, (i, &b)| n | (u32::from(b) << (16 - 8 * i)));
        for i in 0..4 {
            if i <= chunk.len() {
                body.push(char::from(B64[((n >> (18 - 6 * i)) & 63) as usize]));
            } else {
                body.push('=');
            }
        }
    }
    let lines: Vec<&str> = body
        .as_bytes()
        .chunks(64)
        .map(|c| std::str::from_utf8(c).unwrap_or_default())
        .collect();
    format!(
        "-----BEGIN {label}-----\n{}\n-----END {label}-----\n",
        lines.join("\n")
    )
}
