//! The relays of this gateway (design.md, Several relays, M36.4): each with its own name, home token, lock and
//! line, and none that knows of another.
//!
//! The first keeps its files where they always were, in the store itself; each further one has a folder,
//! `relays/<id>/`, with the same files, read by the same code. A gateway from before them, put back by a
//! failed upgrade, sees the first alone and works on. `relay.json` makes a relay: a folder without it is
//! none, so adding writes it before any lock and removing takes the locks away before it. A crash between two
//! files then leaves a relay with its lock shut, or no relay.

use std::path::Path;

use mulebox_common::hex;
use mulebox_remote::dial;
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::devices::Devices;
use crate::lock::{self, Lock};
use crate::relay_link::{self, RelayConfig};
use crate::store::{Store, peek_json};
use crate::{Error, Now, always, decoy, reserve, table};

/// The id of the relay whose files are the store's own.
pub const FIRST: &str = "first";
const DIR: &str = "relays";
/// As many as there may be: each holds a line, and a loop of the service, of its own.
pub const MOST: usize = 8;
const LONGEST_NAME: usize = 40;
const ID_BYTES: usize = 8;

/// One relay as the store has it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Relay {
    pub id: String,
    pub config: RelayConfig,
    pub lock: Lock,
    /// Worked out at the time it was read: whether its lock is open.
    pub open: bool,
    /// Why one of its files does not read, or its lock could not be settled (always.rs), if so: it is shut then,
    /// whatever the others say, and nobody comes by it. Of a further relay alone; the store's own files must read.
    pub broken: Option<String>,
}

impl Relay {
    /// The owner's name for it, else its host.
    #[must_use]
    pub fn name(&self) -> String {
        if self.config.url.is_empty() {
            return self.id.clone(); // its `relay.json` does not read
        }
        self.config.shown()
    }
}

/// Whether `id` is one: it becomes a part of a path.
#[must_use]
pub fn valid(id: &str) -> bool {
    id == FIRST
        || (id.len() == 2 * ID_BYTES
            && id
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
}

/// Where the relay `id` keeps `name`, for the store's reads and writes.
#[must_use]
pub fn file(id: &str, name: &str) -> String {
    if id == FIRST {
        name.to_owned()
    } else {
        debug_assert!(valid(id));
        format!("{DIR}/{id}/{name}")
    }
}

/// The ids there is a place for: the first, and each folder, whether or not a relay is in it.
///
/// # Errors
/// A folder that cannot be read, or is a link.
pub fn every_place(dir: &Path) -> Result<Vec<String>, Error> {
    let (all, said) = places(dir);
    said.map(|()| all)
}

/// The same with all that could be listed, the first in any case, beside what could not: for shutting them.
pub fn places(dir: &Path) -> (Vec<String>, Result<(), Error>) {
    let mut further = Vec::new();
    let said = list(&dir.join(DIR), &mut further);
    further.sort();
    further.insert(0, FIRST.to_owned());
    (further, said)
}

fn list(folder: &Path, found: &mut Vec<String>) -> Result<(), Error> {
    match std::fs::symlink_metadata(folder) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(()),
        Ok(meta) if !meta.is_dir() => {
            return Err(Error::Store(format!(
                "{} is not a folder",
                folder.display()
            )));
        }
        other => other?,
    };
    let mut said = Ok(());
    for entry in std::fs::read_dir(folder)? {
        match entry.and_then(|e| Ok((e.file_name(), e.file_type()?))) {
            Ok((name, kind)) => {
                let name = name.to_string_lossy().into_owned();
                if name != FIRST && valid(&name) && kind.is_dir() {
                    found.push(name);
                }
            }
            Err(e) => said = Err(e.into()),
        }
    }
    said
}

/// Every relay, the first one first, then in the order they were added; read without the store's lock. A further
/// one whose files do not read, or whose lock is not settled (always.rs), is there, shut and `broken`, and takes none
/// of the others with it.
///
/// # Errors
/// A file of the first relay that does not read, or a folder that cannot be listed.
pub fn load(dir: &Path, now: Now) -> Result<Vec<Relay>, Error> {
    let (mut found, unsettled) = (Vec::new(), always::unsettled(dir)?);
    for id in every_place(dir)? {
        match (read(dir, &id, now), unsettled.get(&id)) {
            (Ok(Some(_)), Some(why)) if id != FIRST => found.push(shut_as(dir, id, why.clone())),
            (Ok(Some(relay)), _) => found.push(relay),
            (Ok(None), _) => {}
            (Err(e), _) if id != FIRST => found.push(shut_as(dir, id, e.to_string())),
            (Err(e), _) => return Err(e),
        }
    }
    found.sort_by_key(|r| (r.id != FIRST, r.config.set_at, r.id.clone()));
    Ok(found)
}

/// A relay that is shut whatever its lock says, and why.
fn shut_as(dir: &Path, id: String, why: String) -> Relay {
    let config = peek_json(dir, &file(&id, relay_link::FILE)).ok().flatten();
    Relay {
        config: config.unwrap_or_default(),
        lock: Lock::default(),
        open: false,
        broken: Some(why),
        id,
    }
}

fn read(dir: &Path, id: &str, now: Now) -> Result<Option<Relay>, Error> {
    let config: Option<RelayConfig> = peek_json(dir, &file(id, relay_link::FILE))?;
    let Some(config) = config else {
        return Ok(None);
    };
    let lock = Lock::peek(dir, id)?;
    Ok(Some(Relay {
        id: id.to_owned(),
        config,
        open: lock.on(now),
        lock,
        broken: None,
    }))
}

/// The relay `id`.
///
/// # Errors
/// `remote.relay_unset` when there is none.
pub fn one(dir: &Path, id: &str, now: Now) -> Result<Relay, Error> {
    (load(dir, now)?.into_iter())
        .find(|r| r.id == id)
        .ok_or_else(|| unknown(id))
}

fn unknown(id: &str) -> Error {
    if id == FIRST {
        return Error::refused("remote.relay_unset", "no relay is set on the node yet");
    }
    Error::refused(
        "remote.relay_unset",
        "the node has no such relay: it was removed, or never added",
    )
}

/// The id a request names, checked. One that names none is about the first there is, which is the
/// store's own unless that was removed.
///
/// # Errors
/// `remote.relay_unset` for a further relay that is not there.
pub fn asked(store: &Store, id: Option<&str>, now: Now) -> Result<String, Error> {
    let Some(id) = id else {
        let all = load(store.dir(), now)?;
        return Ok((all.into_iter().next()).map_or_else(|| FIRST.to_owned(), |r| r.id));
    };
    if id != FIRST {
        if !valid(id) {
            return Err(unknown(id));
        }
        one(store.dir(), id, now)?;
    }
    Ok(id.to_owned())
}

fn invalid(why: impl Into<String>) -> Error {
    Error::refused("remote.request_invalid", why)
}

/// A name of the owner's own for a relay, or none for an empty one.
///
/// # Errors
/// One that is too long, has other letters than a name on a command line, or is another relay's.
pub fn checked_name(
    name: Option<&str>,
    except: Option<&str>,
    all: &[Relay],
) -> Result<Option<String>, Error> {
    let Some(name) = name.map(str::trim).filter(|n| !n.is_empty()) else {
        return Ok(None);
    };
    let plain = |c: char| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-');
    if name.len() > LONGEST_NAME
        || !name.starts_with(|c: char| c.is_ascii_alphanumeric())
        || !name.chars().all(plain)
    {
        return Err(invalid(format!(
            "a relay's name begins with a letter or digit, has only letters, digits, '.', '_' and '-', and is \
             {LONGEST_NAME} long at most"
        )));
    }
    let taken = |r: &&Relay| Some(r.id.as_str()) != except;
    if (all.iter().filter(taken)).any(|r| r.name().eq_ignore_ascii_case(name) || r.id == name) {
        return Err(invalid(format!("another relay is called {name}")));
    }
    Ok(Some(name.to_owned()))
}

/// That no other relay has the address, the decoy or the home token of `config`: a relay sees the token it is shown, so
/// one that also opened another relay would let the first pose as this home there.
///
/// # Errors
/// `remote.request_invalid`.
pub fn own_alone(config: &RelayConfig, except: Option<&str>, all: &[Relay]) -> Result<(), Error> {
    for other in all.iter().filter(|r| Some(r.id.as_str()) != except) {
        if other.config.url == config.url {
            return Err(invalid(format!(
                "{} has this address already",
                other.name()
            )));
        }
        if other.config.home_token == config.home_token {
            return Err(invalid(format!(
                "{} has this home token already: each relay needs its own (`mulebox-relay home add` there)",
                other.name()
            )));
        }
        if config.decoy.is_some() && other.config.decoy == config.decoy {
            return Err(invalid(format!(
                "{} has this decoy already: each relay's VPS has its own",
                other.name()
            )));
        }
    }
    Ok(())
}

/// Checks a relay to add, before a code is taken.
///
/// # Errors
/// Those of [`relay_link::checked`], [`checked_name`] and [`own_alone`]; more than [`MOST`].
pub fn to_add(
    store: &Store,
    name: Option<&str>,
    url: &str,
    home_token: &str,
    now: Now,
) -> Result<RelayConfig, Error> {
    let all = load(store.dir(), now)?;
    if all.len() >= MOST {
        return Err(invalid(format!("a node has {MOST} relays at most")));
    }
    let mut config = relay_link::checked(url, home_token, now)?;
    own_alone(&config, None, &all)?;
    config.name = checked_name(name, None, &all)?;
    if config.name.is_none() {
        checked_name(Some(&config.shown()), None, &all).map(|_| ())?;
    }
    Ok(config)
}

/// Adds `config`, its lock shut: as the first when there is none, which an older gateway then sees too.
/// Its id.
///
/// # Errors
/// A store that cannot be written.
pub fn add(store: &Store, config: &RelayConfig, by: &str, now: Now) -> Result<String, Error> {
    let id = if store.read(relay_link::FILE)?.is_none() {
        FIRST.to_owned()
    } else {
        new_id()?
    };
    let mut record = Record::new(now, "relay_set");
    record.by = Some(by);
    record.detail = Some(&config.url);
    record.relay = Some(&id);
    audit::write(store, &record)?;
    lock::clear(store, &id)?; // a lock left by an older gateway opens no new relay
    if id == FIRST {
        relay_link::forget_tokens(store)?; // those of a relay that one forgot
    }
    if id != FIRST {
        store.make_folder(DIR)?;
        store.make_folder(&format!("{DIR}/{id}"))?;
    }
    store.write_json(&file(&id, relay_link::FILE), config)?;
    Ok(id)
}

/// A random id: of a relay, or of a decoy each time one is set.
///
/// # Errors
/// No randomness.
pub fn new_id() -> Result<String, Error> {
    let mut id = [0u8; ID_BYTES];
    aws_lc_rs::rand::fill(&mut id).map_err(|_| Error::Store("no randomness".into()))?;
    Ok(hex::encode(&id))
}

/// That the address and token of `relay` could be read, for what goes on with them.
///
/// # Errors
/// `remote.store`, and what to do.
pub fn readable(relay: &Relay) -> Result<&Relay, Error> {
    match &relay.broken {
        Some(why) => Err(Error::refused(
            "remote.store",
            format!("the node cannot read this relay ({why}): remove it, and add it again"),
        )),
        None => Ok(relay),
    }
}

/// Gives the relay `id` another name, or its host's again.
///
/// # Errors
/// `remote.relay_unset`, a name that is not one.
pub fn rename(
    store: &Store,
    id: &str,
    name: Option<&str>,
    by: &str,
    now: Now,
) -> Result<(), Error> {
    let all = load(store.dir(), now)?;
    let found = all.iter().find(|r| r.id == id);
    let mut config = readable(found.ok_or_else(|| unknown(id))?)?.config.clone();
    config.name = checked_name(name, Some(id), &all)?;
    let shown = config.shown();
    let mut record = Record::new(now, "relay_named");
    record.by = Some(by);
    record.detail = Some(&shown);
    record.relay = Some(id);
    audit::write(store, &record)?;
    store.write_json(&file(id, relay_link::FILE), &config)
}

/// Removes the relay `id`: its lock first, then itself, then what each device has of it, so that a device's
/// old token opens nothing at the relay that comes after. No other relay is given in its place, as its
/// lock may be open. Once the last is gone every device is as it was paired: it uses the first.
///
/// # Errors
/// `remote.relay_unset`; [`Error::Unrecorded`]; a store that cannot be written.
pub fn remove(store: &Store, id: &str, by: &str, now: Now) -> Result<(), Error> {
    let all = load(store.dir(), now)?;
    let was = all.iter().find(|r| r.id == id).ok_or_else(|| unknown(id))?;
    lock::clear(store, id)?;
    // The devices before the relay itself: a crash here leaves a relay that is shut and that nobody uses.
    let mut table = table::read(store)?;
    let before = table.clone();
    for device in table.all_mut() {
        device.forget_relay(id);
        if all.len() == 1 {
            device.relays = None;
        }
    }
    if table != before {
        reserve::spend(store, || table::write(store, &table)).map_err(|e| {
            Error::Store(format!(
                "the relay's lock is shut, but the relay is still there: {e}"
            ))
        })?;
    }
    drop_files(store, id)?;
    let mut record = Record::new(now, "relay_forgotten");
    record.by = Some(by);
    record.detail = Some(&was.config.url);
    record.relay = Some(id);
    lock::recorded(store, &record)
}

/// Takes the files of the relay `id` away, its lock's before its own.
///
/// # Errors
/// A file that cannot be removed.
pub fn drop_files(store: &Store, id: &str) -> Result<(), Error> {
    lock::clear(store, id)?;
    store.remove(&file(id, relay_link::FILE))?;
    for name in [
        crate::serve::hello::WORKED,
        decoy::USED,
        decoy::SEEN,
        decoy::WATCHED,
    ] {
        store.remove(&file(id, name))?;
    }
    if id != FIRST {
        // What is left without `relay.json` is no relay, so a folder that stays does no harm.
        let _ = std::fs::remove_dir_all(store.path(&format!("{DIR}/{id}")));
    }
    Ok(())
}

/// The relay as the owner's page and commands read it: never its token. `service` is what the service last
/// said of its line, `status.json`'s row for it.
#[must_use]
pub fn row(relay: &Relay, now: Now, table: &Devices, service: Option<&Value>) -> Value {
    let (away, always) = (&relay.lock.away, &relay.lock.always);
    let timed = away.as_ref().filter(|_| relay.lock.until(now).is_some());
    let users: Vec<Value> = (table.all())
        .filter(|d| d.revoked_at.is_none() && d.uses(&relay.id))
        .map(|d| {
            json!({"name": d.name, "role": d.role.name(),
                        "backup": d.picked().first().is_some_and(|p| *p != relay.id)})
        })
        .collect();
    let host = dial::parse(&relay.config.url).map_or_else(|_| relay.config.url.clone(), |t| t.host);
    json!({
        "id": relay.id,
        "name": relay.name(),
        "named": relay.config.name.is_some(),
        "host": host,
        "url": relay.config.url,
        "set_at": relay.config.set_at,
        "away": relay.open,
        "always": always.is_some(),
        "since": always.as_ref().map(|a| a.since),
        "until": relay.lock.until(now),
        "set_by": always.as_ref().map(|a| &a.by).or(timed.map(|a| &a.by)),
        "users": users,
        "broken": relay.broken,
        "service": service,
    })
}
