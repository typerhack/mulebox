//! Remote access turned on from the dashboard, tried before it counts (design.md, Always connected, and
//! on from the dashboard, M36.2). A request that opens the lock or sets the relay may say `wait_s`: the
//! gateway then waits that long for its service to reach the relay, and if it does not, puts the
//! lock and the relay back as they were and says which step failed. It does so itself, not whoever
//! asked, as opening a lock again would take a code. A word said meanwhile stands: only what this
//! request wrote is put back.
//!
//! `relay_probe` looks first whether the relay answers, so that no code is spent on one that is off:
//! the one time the gateway dials while its lock is shut, only when asked, and only the relay that is
//! set. It lists no device there, so nobody gets in. While the lock is open the service dials, and is
//! asked instead: a second line would take the place of its own.

use std::path::Path;
use std::time::{Duration, Instant};

use mulebox_remote::dial;
use serde::Deserialize;
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::relay_link::{self, RelayConfig};
use crate::serve::hello::{self, Ends};
use crate::serve::state::Snapshot;
use crate::store::{Store, peek_json};
use crate::{Error, Now, Settings, always, away, request};

/// The longest a request waits for the line.
const MOST_S: u64 = 30;
const LOOK: Duration = Duration::from_millis(200);
/// The service writes its status every 5 s, and at once when its line changes.
const FRESH_S: i64 = 20;
const OPENS: [&str; 3] = ["away_on", "always_on", "relay_set"];

#[derive(Deserialize)]
struct Head {
    #[serde(default)]
    command: String,
    #[serde(default)]
    wait_s: Option<u64>,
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
    let wait = match head {
        Some(head) if head.command == "relay_probe" => {
            let said = probe(dir, clock(), settings);
            return Ok(said.unwrap_or_else(|e| request::reply_error(&e)));
        }
        Some(head) if OPENS.contains(&head.command.as_str()) => head.wait_s,
        _ => None,
    };
    let store = Store::open(dir)?;
    let Some(wait) = wait else {
        return Ok(request::answer(&store, line, clock(), settings));
    };
    let (before, begun) = (Kept::read(&store)?, clock());
    let said = request::answer(&store, line, begun, settings);
    if said["ok"] != true {
        return Ok(said);
    }
    let written = Kept::read(&store)?;
    drop(store);
    match reached(dir, begun, Duration::from_secs(wait.min(MOST_S))) {
        Ok(()) => {
            let mut now = away::status(&Store::open(dir)?, clock())?;
            now["ok"] = true.into();
            Ok(now)
        }
        Err(why) => {
            let store = Store::open(dir)?;
            let back = Kept::read(&store)? == written;
            if back {
                before.write(&store, clock(), why.code())?;
            }
            let mut refused = request::reply_error(&why);
            refused["step"] = "connect".into();
            refused["put_back"] = back.into();
            Ok(refused)
        }
    }
}

/// The lock and the relay as the store has them, to put back.
#[derive(PartialEq)]
struct Kept([Option<String>; 3]);

impl Kept {
    const FILES: [&'static str; 3] = [always::FILE, away::FILE, relay_link::FILE];

    fn read(store: &Store) -> Result<Self, Error> {
        let [a, b, c] = Self::FILES.map(|name| store.read(name));
        Ok(Self([a?, b?, c?]))
    }

    /// Written with a line in the audit log that says how the lock is now, in the words [`always::settle`] reads.
    fn write(&self, store: &Store, now: Now, why: &str) -> Result<(), Error> {
        let event = match &self.0 {
            [Some(_), ..] => "always_on",
            [_, Some(_), _] => "away_on",
            _ => "away_off",
        };
        let mut record = Record::new(now, event);
        let until = self.0[1]
            .as_deref()
            .and_then(|text| serde_json::from_str::<away::Away>(text).ok())
            .map(|away| away.until.to_string());
        let by = format!("the gateway, put back as it was: {why}");
        record.by = Some(&by);
        record.detail = until.as_deref();
        audit::write(store, &record)?;
        for (name, text) in Self::FILES.iter().zip(&self.0) {
            match text {
                Some(text) => store.write(name, text)?,
                None => store.remove(name)?,
            }
        }
        Ok(())
    }
}

/// Waits until the service says that it holds the line to the relay that is set now; else why not, as
/// soon as the relay refused the token.
fn reached(dir: &Path, begun: Now, wait: Duration) -> Result<(), Error> {
    let ends = Instant::now() + wait;
    loop {
        let relay: Option<RelayConfig> = peek_json(dir, relay_link::FILE)?;
        let said: Value = peek_json(dir, away::STATUS)?.unwrap_or_default();
        let here = said["relay_set_at"] == json!(relay.as_ref().map(|r| r.set_at));
        if here && said["running"] == true && said["connected"] == true {
            return Ok(());
        }
        let new = here && said["last_error_at"].as_i64().is_some_and(|at| at >= begun);
        let over = Instant::now() >= ends;
        if new && (over || said["last_error_kind"] == hello::OFF) {
            return Err(failed(&said));
        }
        if over {
            let alive = said["running"] == true
                && said["at"].as_i64().is_some_and(|at| at >= begun - FRESH_S);
            return Err(Error::refused(
                "remote.relay_unreachable",
                if alive {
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

/// The service's last error as a refusal.
fn failed(said: &Value) -> Error {
    let code = if said["last_error_kind"] == hello::OFF {
        "remote.relay_off"
    } else {
        "remote.relay_unreachable"
    };
    Error::refused(code, said["last_error"].as_str().unwrap_or("unreachable"))
}

/// Whether the relay that is set answers this node: `answers`, and until when it runs.
fn probe(dir: &Path, now: Now, settings: &Settings) -> Result<Value, Error> {
    let snap = Snapshot::load(dir, now, settings);
    if let Some(why) = snap.broken {
        return Err(Error::Store(why));
    }
    let Some(relay) = snap.relay.clone() else {
        return Err(Error::refused(
            "remote.relay_unset",
            "no relay is set on the node yet",
        ));
    };
    if snap.dial() {
        let said: Value = peek_json(dir, away::STATUS)?.unwrap_or_default();
        if said["connected"] != true && said["last_error"].is_string() {
            return Err(failed(&said));
        }
        return Ok(json!({"ok": true, "answers": said["connected"] == true,
                         "relay_until": said["relay_until"], "relay_says": said["relay_says"]}));
    }
    let ends = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(knock(dir, &relay))?;
    let mut said = json!({"ok": true, "answers": true});
    ends.tell(&mut said);
    Ok(said)
}

/// One line to the relay, up to its hello, and closed.
async fn knock(dir: &Path, relay: &RelayConfig) -> Result<Ends, Error> {
    let refused =
        |kind: &str, why: String| failed(&json!({"last_error_kind": kind, "last_error": why}));
    let target = dial::parse(&relay.url).map_err(|e| refused("address", e.to_string()))?;
    let (mut ws, version) = dial::dial_home(&target, &relay.home_token)
        .await
        .map_err(|e| {
            let lost = hello::lost(&e, hello::worked(dir, relay));
            refused(lost.kind, lost.why)
        })?;
    let ends = hello::take(&mut ws, version).await;
    let _ = tokio::time::timeout(Duration::from_secs(2), ws.close(None)).await;
    ends.map_err(|lost| refused(lost.kind, lost.why))
}
