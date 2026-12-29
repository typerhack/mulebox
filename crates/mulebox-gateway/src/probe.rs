//! `relay_probe` (design.md, Always connected, and on from the dashboard): whether a relay that is set answers
//! this node, looked at before a code is asked. It is the one time the gateway dials while a lock is shut,
//! only when asked, and it lists no device there, so nobody gets in.
//!
//! While the relay's lock is open the service dials, and is asked instead: a second line would take the place
//! of its own. That is looked at just before dialling, under the store's lock, where the probe is written
//! down too: one a relay in [`EVERY_S`], whose answer serves whoever asks again before that.

use std::collections::BTreeMap;
use std::path::Path;
use std::time::Duration;

use mulebox_remote::dial;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::audit::{self, Record};
use crate::relays::{self, Relay};
use crate::serve::hello::{self, Ends};
use crate::serve::state::Snapshot;
use crate::store::{Store, peek_json};
use crate::trial::{failed, of};
use crate::{Error, Now, Settings, away};

const FILE: &str = "probed.json";
/// A relay is dialled for a probe at most this often: the node's user may ask with no code.
const EVERY_S: i64 = 10;

/// The last probe of one relay: when it began, of which token, and what came of it once it ended.
#[derive(Serialize, Deserialize)]
struct Probed {
    at: Now,
    set_at: Now,
    url: String,
    #[serde(default)]
    said: Option<Value>,
}

/// Whether the relay `id` answers this node: `answers`, and until when it runs.
///
/// # Errors
/// `remote.relay_unset`, a store that does not read; or why it does not answer.
pub fn answer(dir: &Path, id: &str, now: Now, s: &Settings) -> Result<Value, Error> {
    let relay = {
        let store = Store::open(dir)?;
        let relay = relays::one(dir, id, now)?;
        let snap = Snapshot::load(dir, now, s);
        if let Some(why) = snap.broken {
            return Err(Error::Store(why));
        }
        if snap.dial(id) {
            return from_service(dir, id);
        }
        let mut all: BTreeMap<String, Probed> = store.read_json(FILE)?.unwrap_or_default();
        let last = all
            .get(id)
            .filter(|p| (p.set_at, &p.url) == (relay.config.set_at, &relay.config.url));
        if let Some(last) = last.filter(|p| (0..EVERY_S).contains(&(now - p.at))) {
            return last.said.clone().ok_or_else(|| {
                let why = "the relay is being asked already: look again in a few seconds";
                Error::refused("remote.relay_unreachable", why)
            });
        }
        let mut record = Record::new(now, "relay_probed");
        record.detail = Some(&relay.config.url);
        record.relay = Some(id);
        audit::write(&store, &record)?;
        keep(&store, &mut all, &relay, now, None)?;
        relay
    };
    let ends = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(knock(dir, &relay));
    let said = match ends {
        Ok(ends) => {
            let mut said = json!({"ok": true, "answers": true});
            ends.tell(&mut said);
            said
        }
        Err(why) => crate::request::reply_error(&why),
    };
    let store = Store::open(dir)?;
    let mut all: BTreeMap<String, Probed> = store.read_json(FILE)?.unwrap_or_default();
    keep(&store, &mut all, &relay, now, Some(said.clone()))?;
    Ok(said)
}

/// Writes the probe down, and drops those of relays that are gone.
fn keep(
    store: &Store,
    all: &mut BTreeMap<String, Probed>,
    relay: &Relay,
    at: Now,
    said: Option<Value>,
) -> Result<(), Error> {
    let there = relays::load(store.dir(), at)?;
    all.retain(|id, _| there.iter().any(|r| r.id == *id));
    let (set_at, url) = (relay.config.set_at, relay.config.url.clone());
    let probed = Probed {
        at,
        set_at,
        url,
        said,
    };
    all.insert(relay.id.clone(), probed);
    store.write_json(FILE, all)
}

fn from_service(dir: &Path, id: &str) -> Result<Value, Error> {
    let status: Value = peek_json(dir, away::STATUS)?.unwrap_or_default();
    let said = of(&status, id);
    if said["connected"] != true && said["last_error"].is_string() {
        return Err(failed(&said));
    }
    Ok(json!({"ok": true, "answers": said["connected"] == true,
              "relay_until": said["relay_until"], "relay_says": said["relay_says"]}))
}

/// One line to the relay, up to its hello, and closed.
async fn knock(dir: &Path, relay: &Relay) -> Result<Ends, Error> {
    let refused =
        |kind: &str, why: String| failed(&json!({"last_error_kind": kind, "last_error": why}));
    let target = dial::parse(&relay.config.url).map_err(|e| refused("address", e.to_string()))?;
    let (mut ws, version) = dial::dial_home(&target, &relay.config.home_token)
        .await
        .map_err(|e| {
            let lost = hello::lost(&e, hello::worked(dir, relay));
            refused(lost.kind, lost.why)
        })?;
    let ends = hello::take(&mut ws, version).await;
    let _ = tokio::time::timeout(Duration::from_secs(2), ws.close(None)).await;
    ends.map_err(|lost| refused(lost.kind, lost.why))
}
