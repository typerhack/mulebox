//! mulebox's own trust root (design.md, Encryption): made on the coordinator, kept by the gateway,
//! and the only issuer either end accepts. It can be replaced by a new one (design.md,
//! Post-quantum): every end then trusts the new root alone, and devices pair again at home.

use rcgen::{
    BasicConstraints, CertificateParams, DistinguishedName, DnType, ExtendedKeyUsagePurpose, IsCa,
    Issuer, KeyUsagePurpose, SanType,
};
use rustls::pki_types::CertificateDer;
use time::{Duration, OffsetDateTime};

use crate::{Error, Fingerprint, GATEWAY_NAME, Key, MAX_LEAF_DAYS, PublicKey};

/// How long a root lasts. Long, as replacing it means pairing every device again; replaced sooner
/// by hand when the owner wants to (a move to post-quantum signatures, a key feared lost).
const ROOT_DAYS: i64 = 5 * 365;

/// What a certificate lets its key do. Each role gets its own extended key usage, so a device's
/// certificate cannot serve as the gateway, and the gateway's cannot log in as a device.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Role {
    /// A dev machine: logs in to the gateway.
    Device,
    /// One of the owner's nodes away from home (M27.11): logs in to the gateway.
    Node,
    /// The coordinator's gateway: serves.
    Gateway,
}

impl Role {
    fn name(self) -> &'static str {
        match self {
            Self::Device => "device",
            Self::Node => "node",
            Self::Gateway => "gateway",
        }
    }
}

/// The root: its key and its own certificate.
pub struct TrustRoot {
    key: Key,
    cert: CertificateDer<'static>,
    cert_pem: String,
}

impl TrustRoot {
    /// A new root, valid from `now` for five years.
    ///
    /// # Errors
    /// When the certificate cannot be made.
    pub fn generate(key: Key, now: OffsetDateTime) -> Result<Self, Error> {
        let mut params = root_params(&key)?;
        params.not_before = now - Duration::minutes(5);
        params.not_after = now + Duration::days(ROOT_DAYS);
        let cert = params.self_signed(key.pair())?;
        Ok(Self {
            cert_pem: cert.pem(),
            cert: cert.der().clone(),
            key,
        })
    }

    /// A root read back from its certificate's PEM and its key.
    ///
    /// # Errors
    /// When the PEM is not a certificate, or the key is not the certificate's.
    pub fn from_pem(cert_pem: &str, key: Key) -> Result<Self, Error> {
        let der = rustls::pki_types::pem::PemObject::from_pem_slice(cert_pem.as_bytes())
            .map_err(|e| Error::Certificate(format!("the root's certificate: {e}")))?;
        let root = Self {
            key,
            cert: der,
            cert_pem: cert_pem.to_owned(),
        };
        let spki = webpki::EndEntityCert::try_from(&root.cert)
            .map_err(|e| Error::Certificate(format!("the root's certificate: {e}")))?
            .subject_public_key_info();
        if Fingerprint::of_spki(spki.as_ref()) != root.key.fingerprint() {
            return Err(Error::Certificate(
                "the key is not the root certificate's".into(),
            ));
        }
        Ok(root)
    }

    #[must_use]
    pub fn cert(&self) -> &CertificateDer<'static> {
        &self.cert
    }

    #[must_use]
    pub fn cert_pem(&self) -> &str {
        &self.cert_pem
    }

    /// The root's private key as PEM, for the gateway's store only (`Key::write_private` rules
    /// there: its own user, 0600).
    #[must_use]
    pub fn key_pem(&self) -> String {
        self.key.pem()
    }

    /// The root's key fingerprint: what tells one root from the one that replaced it.
    #[must_use]
    pub fn fingerprint(&self) -> Fingerprint {
        self.key.fingerprint()
    }

    /// A certificate for `subject`'s public key, in `role`, named `label` (for people; ends know
    /// each other by key fingerprint), valid from `now` for `days`, at most [`MAX_LEAF_DAYS`].
    ///
    /// # Errors
    /// When `days` is 0 or past the limit, or the certificate cannot be made.
    pub fn issue(
        &self,
        role: Role,
        label: &str,
        subject: &PublicKey,
        days: u32,
        now: OffsetDateTime,
    ) -> Result<CertificateDer<'static>, Error> {
        if days == 0 || days > MAX_LEAF_DAYS {
            return Err(Error::Certificate(format!(
                "{days} days: a certificate lasts 1 to {MAX_LEAF_DAYS} days"
            )));
        }
        let mut params = CertificateParams::new(Vec::<String>::new())?;
        params.distinguished_name = name(label, role.name());
        params.is_ca = IsCa::ExplicitNoCa;
        params.key_usages = vec![KeyUsagePurpose::DigitalSignature];
        params.use_authority_key_identifier_extension = true;
        // A few minutes' slack for clocks behind, counted inside the days, never added to them.
        params.not_before = now - Duration::minutes(5);
        params.not_after = params.not_before + Duration::days(i64::from(days));
        params.extended_key_usages = vec![match role {
            Role::Gateway => ExtendedKeyUsagePurpose::ServerAuth,
            Role::Device | Role::Node => ExtendedKeyUsagePurpose::ClientAuth,
        }];
        if role == Role::Gateway {
            params.subject_alt_names = vec![SanType::DnsName(GATEWAY_NAME.try_into()?)];
        }
        // The issuer's name and key are all signing needs, and both are fixed: no need to parse
        // the root's certificate back.
        let issuer = Issuer::new(root_params(&self.key)?, self.key.pair());
        Ok(params.signed_by(subject, &issuer)?.der().clone())
    }
}

fn name(common: &str, unit: &str) -> DistinguishedName {
    let mut dn = DistinguishedName::new();
    dn.push(DnType::OrganizationName, "mulebox");
    dn.push(DnType::OrganizationalUnitName, unit);
    dn.push(DnType::CommonName, common);
    dn
}

/// The root's fixed fields. Its name carries its key's fingerprint, so a certificate of another
/// root, or of the one this replaced, is plainly of an unknown issuer.
fn root_params(key: &Key) -> Result<CertificateParams, Error> {
    let mut params = CertificateParams::new(Vec::<String>::new())?;
    let short = &key.fingerprint().text()[7..23];
    params.distinguished_name = name(&format!("mulebox root {short}"), "root");
    params.is_ca = IsCa::Ca(BasicConstraints::Constrained(0));
    params.key_usages = vec![KeyUsagePurpose::KeyCertSign, KeyUsagePurpose::CrlSign];
    Ok(params)
}
