//! Remote access turned on from the dashboard, tried before it counts (design.md, Always connected, and
//! on from the dashboard, M36.2). A request that opens a lock or sets a relay may say `wait_s`: the
//! gateway then waits that long for its service to reach that relay, and if it does not, puts the
//! lock and the relay back as they were and says which step failed. It does so itself, not whoever
//! asked, as opening a lock again would take a code. A word said meanwhile stands: only what this
//! request wrote is put back. And only towards shut: a lock that was open for longer than what was asked now
//! stays as asked (`put_back` false), or a failed line would open it without a code.
//!
//! `relay_probe` looks first whether a relay answers, so that no code is spent on one that is off (probe.rs).

use std::collections::BTreeMap;
use std::path::Path;
use std::time::{Duration, Instant};

use serde::Deserialize;
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::devices::{self, Device, Devices};
use crate::lock::Lock;
use crate::relays::{self, asked, file};
use crate::serve::hello;
use crate::store::{Store, peek_json};
use crate::{Error, Now, Settings, always, away, lock, probe, relay_link, request};

/// The longest a request waits for the line.
const MOST_S: u64 = 30;
const LOOK: Duration = Duration::from_millis(200);
/// The service writes its status every 5 s, and at once when its line changes.
const FRESH_S: i64 = 20;
const ADDS: &str = "relay_add";
const OPENS: [&str; 4] = ["away_on", "always_on", "relay_set", ADDS];

#[derive(Default, Deserialize)]
struct Head {
    #[serde(default)]
    command: String,
    #[serde(default)]
    wait_s: Option<u64>,
    #[serde(default)]
    relay: Option<String>,
}

/// Answers one request line for the store at `dir`: as [`request::answer`], with a wait or a probe
/// where it asks for one, each without the store's lock.
///
/// # Errors
/// A store that cannot be opened.
pub fn answer(
    dir: &Path,
    line: &str,
    clock: fn() -> Now,
    settings: &Settings,
) -> Result<Value, Error> {
    let head = if line.len() > request::MAX_BYTES {
        None
    } else {
        serde_json::from_str::<Head>(line).ok()
    };
    let head = head.unwrap_or_default();
    if head.command == "relay_probe" {
        let said = Store::open(dir)
            .and_then(|store| asked(&store, head.relay.as_deref(), clock()))
            .and_then(|relay| probe::answer(dir, &relay, clock(), settings));
        return Ok(said.unwrap_or_else(|e| request::reply_error(&e)));
    }
    let store = Store::open(dir)?;
    let wait = (head.wait_s).filter(|_| OPENS.contains(&head.command.as_str()));
    let Some(wait) = wait else {
        return Ok(request::answer(&store, line, clock(), settings));
    };
    let begun = clock();
    let before = match head.command.as_str() {
        ADDS => Kept::default(), // it was not there, whatever an older gateway left in its place
        "relay_set" => Kept::read(&store, relays::FIRST)?,
        _ => match asked(&store, head.relay.as_deref(), begun) {
            Ok(relay) => Kept::read(&store, &relay)?,
            Err(e) => return Ok(request::reply_error(&e)),
        },
    };
    let given = tokens(&store, relays::FIRST)?;
    let said = request::answer(&store, line, begun, settings);
    let Some(relay) = said["relay_id"].as_str().filter(|_| said["ok"] == true) else {
        return Ok(said);
    };
    let written = Kept::read(&store, relay)?;
    drop(store);
    match reached(dir, relay, begun, Duration::from_secs(wait.min(MOST_S))) {
        Ok(()) => {
            let mut now = away::status(&Store::open(dir)?, clock(), settings)?;
            now["ok"] = true.into();
            for kept in ["away", "always", "until", "was_always", "relay_id"] {
                now[kept] = said[kept].clone(); // of the relay that was asked, as in the answer above
            }
            Ok(now)
        }
        Err(why) => {
            let store = Store::open(dir)?;
            let stands = Kept::read(&store, relay)? == written;
            let back = stands && before.no_wider(&written, clock());
            if back {
                before.write(&store, relay, clock(), why.code())?;
                if before.0[2].is_some() && relay == relays::FIRST {
                    give_back(&store, relay, &given)?;
                }
            }
            let mut refused = request::reply_error(&why);
            refused["step"] = "connect".into();
            refused["put_back"] = back.into();
            let left = Lock::peek(dir, relay)?;
            refused["away"] = left.on(clock()).into();
            refused["always"] = left.always.is_some().into();
            refused["until"] = left.until(clock()).into();
            Ok(refused)
        }
    }
}

/// The lock and the relay as the store has them, to put back.
#[derive(Default, PartialEq)]
struct Kept([Option<String>; 3]);

/// The devices' tokens for `relay` by their names: another address takes them away (`relay_link::set`).
fn tokens(store: &Store, relay: &str) -> Result<BTreeMap<String, String>, Error> {
    let table: Devices = store.read_json(devices::FILE)?.unwrap_or_default();
    let of = |d: &Device| Some((d.name.clone(), d.token_hash(relay)?.clone()));
    Ok(table.all().filter_map(of).collect())
}

/// Gives back those that were taken away and not made anew since.
fn give_back(store: &Store, relay: &str, had: &BTreeMap<String, String>) -> Result<(), Error> {
    let mut table: Devices = store.read_json(devices::FILE)?.unwrap_or_default();
    let before = table.clone();
    for device in table.all_mut() {
        if let Some(hash) = had
            .get(&device.name)
            .filter(|_| device.token_hash(relay).is_none())
        {
            device.set_token_hash(relay, Some(hash.clone()));
        }
    }
    if table != before {
        store.write_json(devices::FILE, &table)?;
    }
    Ok(())
}

impl Kept {
    const FILES: [&'static str; 3] = [always::FILE, away::FILE, relay_link::FILE];

    fn read(store: &Store, relay: &str) -> Result<Self, Error> {
        let [a, b, c] = Self::FILES.map(|name| store.read(&file(relay, name)));
        Ok(Self([a?, b?, c?]))
    }

    fn lock(&self) -> Lock {
        Lock {
            always: self.0[0]
                .as_deref()
                .and_then(|t| serde_json::from_str(t).ok()),
            away: self.0[1]
                .as_deref()
                .and_then(|t| serde_json::from_str(t).ok()),
        }
    }

    /// Whether this lock is open for no longer than `other`'s.
    fn no_wider(&self, other: &Self, now: Now) -> bool {
        self.lock().reach(now) <= other.lock().reach(now)
    }

    /// Written with a line in the audit log that says how the lock is now, in the words [`always::settle`] reads.
    fn write(&self, store: &Store, relay: &str, now: Now, why: &str) -> Result<(), Error> {
        if self.0[2].is_none() {
            relays::drop_files(store, relay)?;
        }
        lock::clear(store, relay)?; // first, whatever else fails
        let lock = self.lock();
        let event = match (&lock.always, &lock.away) {
            (Some(_), _) => "always_on",
            (None, Some(_)) => "away_on",
            _ => lock::SHUT,
        };
        let until = lock.away.map(|away| away.until.to_string());
        let by = format!("the gateway, put back as it was: {why}");
        let mut record = Record::new(now, event);
        record.by = Some(&by);
        record.detail = until.as_deref();
        record.relay = Some(relay);
        audit::write(store, &record)?;
        if self.0[2].is_none() {
            return Ok(()); // no relay, so no lock
        }
        for (name, text) in Self::FILES.iter().zip(&self.0) {
            if let Some(text) = text {
                store.write(&file(relay, name), text)?;
            }
        }
        Ok(())
    }
}

/// Waits until the service says that it holds the line to the relay `id` as it is set now, in a word no older
/// than the request; else why not, as soon as the relay refused the token.
fn reached(dir: &Path, id: &str, begun: Now, wait: Duration) -> Result<(), Error> {
    let ends = Instant::now() + wait;
    loop {
        let set_at =
            (relays::load(dir, begun)?.iter().find(|r| r.id == id)).map(|r| r.config.set_at);
        let status: Value = peek_json(dir, away::STATUS)?.unwrap_or_default();
        let running = status["running"] == true;
        let at = status["at"].as_i64().unwrap_or(0);
        let said = of(&status, id);
        let here = said["relay_set_at"] == json!(set_at);
        if here && running && at >= begun && said["connected"] == true {
            return Ok(());
        }
        let new = here && said["last_error_at"].as_i64().is_some_and(|at| at >= begun);
        let over = Instant::now() >= ends;
        if new && (over || said["last_error_kind"] == hello::OFF) {
            return Err(failed(&said));
        }
        if over {
            return Err(Error::refused(
                "remote.relay_unreachable",
                if running && at >= begun - FRESH_S {
                    "the node did not reach the relay in time".to_owned()
                } else {
                    "the gateway's service does not run on the node, so nothing dials the relay"
                        .to_owned()
                },
            ));
        }
        std::thread::sleep(LOOK);
    }
}

/// What the service's `status` says of the line to the relay `id`; nothing when it does not know it yet.
#[must_use]
pub fn of(status: &Value, id: &str) -> Value {
    (status["relays"].as_array().into_iter().flatten())
        .find(|row| row["id"] == id)
        .cloned()
        .unwrap_or_default()
}

/// The service's last error as a refusal.
#[must_use]
pub fn failed(said: &Value) -> Error {
    let code = if said["last_error_kind"] == hello::OFF {
        "remote.relay_off"
    } else {
        "remote.relay_unreachable"
    };
    Error::refused(code, said["last_error"].as_str().unwrap_or("unreachable"))
}
