//! Pairing a device at home (design.md, Pairing, at home only) over the SSH the dev machine trusts:
//! `begin` takes the device's public key, `finish` the app's code, and signs its certificate. The
//! root and 2FA secret are `init`'s (setup.rs), the first pairing's only when trying it out.

use std::collections::BTreeMap;

use mulebox_tls::{Algorithm, MAX_LEAF_DAYS, PublicKey, Role as CertRole};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::authority::{self, Authority};
use crate::devices::{self, Device, Devices, Role};
use crate::relay_link;
use crate::relay_uses;
use crate::store::Store;
use crate::two_factor::{self, Outcome, TwoFactor};
use crate::{DAY, Error, Now, Settings};
use mulebox_common::hex;

pub(crate) const PENDING: &str = "pending.json";
/// Wrong codes at home are counted under one name: a new key per try must not buy more tries.
pub const HOME: &str = "home";
const MAX_PROJECTS: usize = 1000;

#[derive(Deserialize)]
pub struct Begin {
    pub name: String,
    pub algorithm: String,
    /// The public key's bits, hex.
    pub public_key: String,
    #[serde(default)]
    pub projects: Vec<String>,
    /// A dev machine, or a node in another place. The reply says it back: a gateway from before
    /// nodes ignores it, so who pairs a node goes on only when the reply says `node`.
    #[serde(default)]
    pub role: Role,
    /// How the authenticator app names the entry: the node, as the dev machine calls it.
    #[serde(default)]
    pub label: String,
    /// False where no person sees the screen: then a 2FA secret is never made or shown.
    #[serde(default)]
    pub setup_ok: bool,
}

#[derive(Deserialize)]
pub struct Finish {
    pub pairing: String,
    pub code: String,
}

#[derive(Serialize, Deserialize)]
struct Pending {
    id: String,
    name: String,
    algorithm: String,
    public_key: String,
    fingerprint: String,
    projects: Vec<String>,
    #[serde(default)]
    role: Role,
    by: String,
    expires_at: Now,
    setup: bool,
}

fn refused(code: &'static str, message: impl Into<String>) -> Error {
    Error::refused(code, message)
}

pub(crate) fn public_key(algorithm: &str, bits_hex: &str) -> Result<PublicKey, Error> {
    let invalid = |why: &str| refused("remote.device_invalid", why.to_owned());
    let algorithm = Algorithm::from_name(algorithm).ok_or_else(|| invalid("unknown algorithm"))?;
    let bits = hex::decode(bits_hex).ok_or_else(|| invalid("the public key is not hex"))?;
    let fits = match algorithm {
        Algorithm::Ed25519 => bits.len() == 32,
        Algorithm::EcdsaP256 => bits.len() == 65 && bits[0] == 4,
    };
    if !fits {
        return Err(invalid("the public key is not a key of its algorithm"));
    }
    Ok(PublicKey::new(algorithm, bits))
}

pub(crate) fn checked_projects(projects: Vec<String>) -> Result<Vec<String>, Error> {
    let fine = |p: &String| !p.is_empty() && p.len() <= 200 && !p.chars().any(char::is_control);
    if projects.len() > MAX_PROJECTS || !projects.iter().all(fine) {
        return Err(refused(
            "remote.device_invalid",
            "the project list is not valid",
        ));
    }
    Ok(projects)
}

/// A name about to be given to a device passes the rule of `project:` in `.mulebox.yml`
/// (`config_reader.py`, `NAME_RE`), so that what the owner reads is what they allow: no spaces, no marks
/// that turn the text around, no letters that only look alike. A name on a list already is not asked.
pub(crate) fn new_name(project: &str) -> Result<(), Error> {
    let plain = |c: char| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-');
    if project.len() <= 200
        && project.starts_with(|c: char| c.is_ascii_alphanumeric())
        && project.chars().all(plain)
    {
        return Ok(());
    }
    Err(refused(
        "remote.device_invalid",
        "a project's name begins with a letter or digit and has only letters, digits, '.', '_' and \
         '-', as in .mulebox.yml",
    ))
}

fn new_id() -> Result<String, Error> {
    let mut id = [0u8; 16];
    aws_lc_rs::rand::fill(&mut id).map_err(|_| Error::Store("no randomness".into()))?;
    Ok(hex::encode(&id))
}

/// Begins a pairing; one begun before and not finished is dropped.
///
/// # Errors
/// A device name or key that is not valid, a key paired under another name, 2FA not set up by
/// `init` (`remote.two_factor_unset`), or, trying it out, no person to set it up
/// (`remote.code_needed`).
pub fn begin(store: &Store, ask: Begin, by: &str, now: Now, s: &Settings) -> Result<Value, Error> {
    if !devices::valid_name(&ask.name) {
        return Err(refused(
            "remote.device_invalid",
            format!("bad device name {:?}", ask.name),
        ));
    }
    let key = public_key(&ask.algorithm, &ask.public_key)?;
    let fingerprint = key.fingerprint();
    let projects = checked_projects(ask.projects)?;
    let table: Devices = store.read_json(devices::FILE)?.unwrap_or_default();
    if let Some(other) = table.live(&ask.name)
        && other.role != ask.role
    {
        return Err(refused(
            "remote.device_invalid",
            format!("{} is paired already, as a {}", ask.name, other.role.name()),
        ));
    }
    if let Some(other) = table.by_fingerprint(&fingerprint.text())
        && other.name != ask.name
        && other.revoked_at.is_none()
    {
        return Err(refused(
            "remote.device_invalid",
            format!("this key is paired already, as {}", other.name),
        ));
    }
    let found: Option<TwoFactor> = store.read_json(two_factor::FILE)?;
    let setup = !found.as_ref().is_some_and(|t| t.confirmed);
    if setup && !s.setup_at_pairing {
        return Err(refused(
            "remote.two_factor_unset",
            "2FA is not set up on the node: the owner runs the gateway's init step there once",
        ));
    }
    if setup && !ask.setup_ok {
        return Err(refused(
            "remote.code_needed",
            "2FA is not set up yet: your user pairs this device at a terminal, where its QR code shows",
        ));
    }
    let authority: Authority = authority::load_or_make(store, now, by)?;
    let mut reply = json!({
        "device": ask.name,
        "role": ask.role.name(),
        "fingerprint": fingerprint.text(),
        "short": fingerprint.short(),
        "gateway_pin": authority.gateway_pin.text(),
        "gateway_short": authority.gateway_pin.short(),
        "root": authority.root.fingerprint().text(),
        "needs": if setup { "setup" } else { "code" },
    });
    if setup {
        let fresh = TwoFactor::new(now)?;
        let label = if ask.label.is_empty() {
            "home"
        } else {
            &ask.label
        };
        reply["otpauth"] = Value::String(fresh.uri(label));
        reply["secret"] = Value::String(fresh.secret_text().to_owned());
        store.write_json(two_factor::FILE, &fresh)?;
    }
    let pending = Pending {
        id: new_id()?,
        name: ask.name,
        algorithm: ask.algorithm,
        public_key: ask.public_key,
        fingerprint: fingerprint.text(),
        projects,
        role: ask.role,
        by: by.to_owned(),
        expires_at: now + s.pairing_minutes * 60,
        setup,
    };
    let mut record = Record::new(now, "pairing_begun");
    record.device = Some(&pending.name);
    record.fingerprint = Some(&pending.fingerprint);
    record.by = Some(by);
    audit::write(store, &record)?;
    store.write_json(PENDING, &pending)?;
    reply["pairing"] = Value::String(pending.id);
    reply["expires_at"] = json!(pending.expires_at);
    Ok(reply)
}

/// Finishes the pairing `ask.pairing` with a code from the app: the device's certificate.
///
/// # Errors
/// No such pairing waiting (`remote.pairing_expired`), a wrong or used code
/// (`remote.code_wrong`), or a lock-out (`remote.code_locked`).
pub fn finish(
    store: &Store,
    ask: &Finish,
    by: &str,
    now: Now,
    s: &Settings,
) -> Result<Value, Error> {
    let gone = || {
        refused(
            "remote.pairing_expired",
            "no pairing waits for a code; pair again",
        )
    };
    let pending: Pending = store.read_json(PENDING)?.ok_or_else(gone)?;
    if pending.id != ask.pairing {
        return Err(gone());
    }
    if now >= pending.expires_at {
        store.remove(PENDING)?;
        return Err(gone());
    }
    let mut factor: TwoFactor = store.read_json(two_factor::FILE)?.ok_or_else(gone)?;
    if factor.confirmed == pending.setup {
        return Err(gone()); // 2FA changed since this pairing began
    }
    let outcome = factor.check(HOME, &ask.code, now, s);
    if outcome.counts() {
        store.write_json(two_factor::FILE, &factor)?;
    }
    code_outcome(store, &outcome, Some(&pending.name), by, now)?;
    let authority = authority::load(store)?.ok_or_else(gone)?;
    let key = public_key(&pending.algorithm, &pending.public_key)?;
    let days = u32::try_from(s.total_days)
        .unwrap_or(MAX_LEAF_DAYS)
        .min(MAX_LEAF_DAYS);
    let kind = match pending.role {
        Role::Device => CertRole::Device,
        Role::Node => CertRole::Node,
    };
    let cert = authority
        .root
        .issue(kind, &pending.name, &key, days, authority::at(now)?)?;
    // Its relay token, made now and shown only in this reply; the store keeps its hash.
    let (relay_token, relay_hash) = relay_link::device_token();
    let mut table: Devices = store.read_json(devices::FILE)?.unwrap_or_default();
    let relay = relay_uses::at_pairing(store, table.live(&pending.name), now)?;
    let mut device = Device {
        name: pending.name,
        role: pending.role,
        fingerprint: pending.fingerprint,
        algorithm: pending.algorithm,
        projects: pending.projects,
        paired_at: now,
        last_used: now,
        cert_until: now - 300 + i64::from(days) * DAY,
        revoked_at: None,
        revoked_why: None,
        relay_hash: None,
        compose: Vec::new(),
        // Kept for a node alone, whose certificate is made again without it (renewal.rs).
        public_key: (pending.role == Role::Node).then_some(pending.public_key),
        relays: None,
        relay_hashes: BTreeMap::new(),
    };
    device.pick(&relay.picked);
    device.set_token_hash(&relay.picked[0], Some(relay_hash));
    let mut record = Record::new(now, "paired");
    record.device = Some(&device.name);
    record.fingerprint = Some(&device.fingerprint);
    record.by = Some(by);
    record.detail = pending.setup.then_some("2FA set up");
    audit::write(store, &record)?;
    if pending.setup {
        factor.confirmed = true;
        store.write_json(two_factor::FILE, &factor)?;
    }
    table.add(device.clone(), now);
    store.write_json(devices::FILE, &table)?;
    store.remove(PENDING)?;
    Ok(json!({
        "device": device.name,
        "role": device.role.name(),
        "fingerprint": device.fingerprint,
        "certificate": authority::pem("CERTIFICATE", &cert),
        "root_certificate": authority.root.cert_pem(),
        "root": authority.root.fingerprint().text(),
        "gateway_pin": authority.gateway_pin.text(),
        "projects": device.projects,
        "paired_at": device.paired_at,
        "trust_ends": device.trust_ends(s),
        "certificate_ends": device.cert_until,
        "unused_days": s.unused_days,
        "total_days": s.total_days,
        "relay": relay.url,
        "relays": relay.picked,
        "relay_token": relay_token,
    }))
}

/// Records a wrong code or a lock-out, and turns it into its refusal.
pub(crate) fn code_outcome(
    store: &Store,
    outcome: &Outcome,
    device: Option<&str>,
    by: &str,
    now: Now,
) -> Result<(), Error> {
    let (event, error) = match *outcome {
        Outcome::Right => return Ok(()),
        Outcome::Wrong { used, left, lock_s } => (
            "code_wrong",
            refused(
                "remote.code_wrong",
                format!(
                    "{}; {left} more wrong and codes are locked for {} minutes",
                    if used {
                        "that code was used already, wait for the next"
                    } else {
                        "that code is wrong"
                    },
                    lock_s / 60
                ),
            ),
        ),
        Outcome::NowLocked { until } | Outcome::Locked { until, .. } => (
            if matches!(outcome, Outcome::NowLocked { .. }) {
                "locked_out"
            } else {
                "code_while_locked"
            },
            refused(
                "remote.code_locked",
                format!("too many wrong codes: none is taken for {} s", until - now),
            ),
        ),
    };
    if outcome.counts() {
        let mut record = Record::new(now, event);
        record.device = device;
        record.by = Some(by);
        audit::write(store, &record)?;
    }
    Err(error)
}
