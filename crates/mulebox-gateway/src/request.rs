//! One request in, one reply out, as JSON lines: how the coordinator asks the gateway over SSH at
//! pairing (`mulebox-gateway --store <dir> request`), and later over the gateway's own socket.
//!
//! ```text
//! {"command": "pair_begin", "by": "...", "name": ..., "algorithm": ..., "public_key": ...}
//! {"command": "pair_finish", "by": "...", "pairing": ..., "code": ...}
//! {"command": "list"}
//! {"command": "revoke", "by": "...", "name": ...}
//! {"command": "away_on", "by": "...", "seconds": 43200, "code": "123456"}   (M27.6; `mulebox away` is M27.9)
//! {"command": "always_on", "by": "...", "code": "123456"}   (until it is shut; M36.2)
//! {"command": "relay_set", "by": "...", "url": ..., "token": ..., "always": true | "seconds": ..., "code": ...}
//! {"command": "relay_probe"}   (trial.rs, which takes `"wait_s": 20` of those three requests too)
//! {"command": "away_off", "by": "..."}   (both kinds)
//! {"command": "away_status"}
//! {"command": "nodes_on", "by": "...", "code": "123456"}   (M27.11; `nodes_off`, `nodes_status` take none)
//! {"command": "audit", "limit": 100, "before": 1767000000}   (both logs, newest first; M27.10)
//! {"command": "limits", "by": "...", "set": {"uploads": 2, ...}, "code": ...}   (`set` left out: read them)
//! {"command": "relay_forget", "by": "..."}
//! {"command": "projects", "by": "...", "name": ..., "set": [...], "code": ...}   (`set` left out: read them; M27.14)
//! {"command": "projects", "by": "...", "name": ..., "compose": [...], "code": ...}   (M27.8)
//! {"command": "confirm", "by": "...", "what": "boost of job j-1", "asker": "device ...", "code": ...}   (M16.13)
//! {"command": "two_factor_begin", "by": "...", "key": "ABCD-..."}   (M35.3; `two_factor_finish` with "code")
//! {"command": "allow" | "take" | "news", ...}   (a permission a dev machine asked for; permission.rs, M36.5)
//! ```
//!
//! What raises exposure (`away_on`, `always_on`, `relay_set`, `nodes_on`, a `limits` change that raises any limit, a `projects` list
//! that adds one, `allow`) needs the owner's 2FA code in `code` (exposure.rs): the node's user, jobs
//! included, may send any request through sudo, so only what lowers exposure passes without one.
//!
//! The relay's home token comes with `relay_set` from the owner's dashboard at home, once, with a code, or
//! from the gateway's user (`relay set`); no answer, log line or refusal has it.
//!
//! A reply is `{"ok": true, ...}` or `{"ok": false, "error": "<code>", "message": "..."}`.
//! Setting 2FA up and resetting it are the gateway's user's (`init`, `reset-2fa`); a request can
//! only go on from `init --on-page`, with the one-time key it showed (enroll.rs).

use serde::Deserialize;
use serde_json::{Value, json};

use crate::enroll;
use crate::pairing::{self, Begin, Finish};
use crate::store::Store;
use crate::{Error, Now, Settings};
use crate::{
    admin, always, audit_read, away, exposure, limits, nodes, permission, projects, relay_link,
};

/// Requests are small; anything longer is refused before it is parsed.
pub const MAX_BYTES: usize = 64 * 1024;

#[derive(Deserialize)]
struct Head {
    command: String,
    #[serde(default)]
    by: String,
}

#[derive(Deserialize)]
struct Named {
    name: String,
}

#[derive(Deserialize)]
struct AwayOn {
    seconds: Option<i64>,
    #[serde(default)]
    code: Option<String>,
}

/// A relay with the home's token, and how long the lock opens with it. Its shape is told without what
/// was sent, as one of its fields is a secret.
#[derive(Deserialize)]
struct RelayAsk {
    url: String,
    token: String,
    #[serde(default)]
    always: bool,
    #[serde(default)]
    seconds: Option<i64>,
    #[serde(default)]
    code: Option<String>,
}

#[derive(Deserialize)]
struct CodeAsk {
    #[serde(default)]
    code: Option<String>,
}

#[derive(Deserialize)]
struct ProjectsAsk {
    name: String,
    #[serde(default)]
    set: Option<Vec<String>>,
    /// The compose projects instead (M27.8).
    #[serde(default)]
    compose: Option<Vec<String>>,
    #[serde(default)]
    code: Option<String>,
}

#[derive(Deserialize)]
struct ConfirmAsk {
    #[serde(default)]
    what: String,
    /// Whose wrong codes these count as: one dev machine's key (M16.13).
    #[serde(default)]
    asker: String,
    #[serde(default)]
    code: Option<String>,
}

#[derive(Deserialize)]
struct AuditAsk {
    #[serde(default)]
    limit: Option<usize>,
    #[serde(default)]
    before: Option<i64>,
}

#[derive(Deserialize)]
struct LimitsAsk {
    #[serde(default)]
    set: Option<Value>,
    #[serde(default)]
    code: Option<String>,
}

fn invalid(why: impl Into<String>) -> Error {
    Error::refused("remote.request_invalid", why)
}

fn parse<T: for<'de> Deserialize<'de>>(line: &str) -> Result<T, Error> {
    serde_json::from_str(line).map_err(|e| invalid(format!("the request: {e}")))
}

/// Who asked, cleaned for the audit log: printable, at most 200 characters.
fn by_of(head: &Head) -> String {
    let clean: String = head
        .by
        .chars()
        .filter(|c| !c.is_control())
        .take(200)
        .collect();
    if clean.is_empty() {
        "unnamed".into()
    } else {
        clean
    }
}

/// Answers one request line.
#[must_use]
pub fn answer(store: &Store, line: &str, now: Now, settings: &Settings) -> Value {
    match run(store, line, now, settings) {
        Ok(Value::Object(mut fields)) => {
            fields.insert("ok".into(), Value::Bool(true));
            Value::Object(fields)
        }
        Ok(other) => json!({"ok": true, "value": other}),
        Err(e) => reply_error(&e),
    }
}

#[must_use]
pub fn reply_error(e: &Error) -> Value {
    json!({"ok": false, "error": e.code(), "message": e.to_string()})
}

fn run(store: &Store, line: &str, now: Now, s: &Settings) -> Result<Value, Error> {
    if line.len() > MAX_BYTES {
        return Err(invalid("the request is too long"));
    }
    let head: Head = parse(line)?;
    let by = by_of(&head);
    match head.command.as_str() {
        "pair_begin" => pairing::begin(store, parse::<Begin>(line)?, &by, now, s),
        "pair_finish" => pairing::finish(store, &parse::<Finish>(line)?, &by, now, s),
        "list" => admin::list(store, now, s),
        "revoke" => admin::revoke(store, &parse::<Named>(line)?.name, &by, now),
        "away_on" => {
            let ask = parse::<AwayOn>(line)?;
            away::length(ask.seconds)?; // before the code, so a wrong length does not use it up
            exposure::require_code(
                store,
                ask.code.as_deref(),
                "turning away mode on",
                &by,
                now,
                s,
            )?;
            away::on(store, ask.seconds, &by, now)
        }
        "always_on" => {
            let ask = parse::<CodeAsk>(line)?;
            let what = "always connected";
            exposure::require_code(store, ask.code.as_deref(), what, &by, now, s)?;
            always::on(store, &by, now)
        }
        "relay_set" => relay_set(store, line, &by, now, s),
        "nodes_on" => {
            let ask = parse::<CodeAsk>(line)?;
            let what = "letting in nodes in other places";
            exposure::require_code(store, ask.code.as_deref(), what, &by, now, s)?;
            nodes::on(store, &by, now)
        }
        "nodes_off" => nodes::off(store, &by, now),
        "nodes_status" => nodes::status(store),
        "away_off" => away::off(store, &by, now),
        "away_status" => away::status(store, now),
        "audit" => {
            let ask = parse::<AuditAsk>(line)?;
            audit_read::read(store, ask.limit, ask.before)
        }
        "limits" => {
            let ask = parse::<LimitsAsk>(line)?;
            let Some(change) = ask.set else {
                return limits::load(store).map(|l| json!({"limits": l}));
            };
            let wanted = limits::merged(store, &change)?;
            if wanted.raises(&limits::load(store)?) {
                exposure::require_code(store, ask.code.as_deref(), "raising a limit", &by, now, s)?;
            }
            limits::set(store, wanted, &by, now).map(|l| json!({"limits": l}))
        }
        "two_factor_begin" => enroll::begin(store, &parse::<enroll::Begin>(line)?, &by, now),
        "two_factor_finish" => enroll::finish(store, &parse::<enroll::Finish>(line)?, &by, now),
        "relay_forget" => relay_link::forget(store, &by, now),
        "projects" => {
            let ask = parse::<ProjectsAsk>(line)?;
            let code = ask.code.as_deref();
            match (ask.set, ask.compose) {
                (Some(_), Some(_)) => Err(invalid("give `set` or `compose`, not both")),
                (Some(list), None) => projects::set(store, &ask.name, list, code, &by, now, s),
                (None, Some(list)) => {
                    projects::set_compose(store, &ask.name, list, code, &by, now, s)
                }
                (None, None) => projects::read(store, &ask.name),
            }
        }
        "allow" => permission::allow(store, &parse(line)?, &by, now, s),
        "take" => permission::take(store, &parse(line)?, &by, now, s),
        "news" => permission::news(store, now, s),
        "confirm" => {
            let ask = parse::<ConfirmAsk>(line)?;
            exposure::confirm(
                store,
                ask.code.as_deref(),
                &ask.what,
                &ask.asker,
                &by,
                now,
                s,
            )
        }
        other => Err(invalid(format!("unknown command {other:?}"))),
    }
}

/// Sets the relay and opens the lock with it, by one code; everything is checked before that is used up.
fn relay_set(store: &Store, line: &str, by: &str, now: Now, s: &Settings) -> Result<Value, Error> {
    let ask: RelayAsk = serde_json::from_str(line)
        .map_err(|_| invalid("`relay_set` takes an url, a token, a length and a code"))?;
    if ask.always == ask.seconds.is_some() {
        return Err(invalid("give `always` or `seconds`"));
    }
    relay_link::checked(&ask.url, &ask.token, now)?;
    away::length(ask.seconds)?;
    let what = "setting the relay and turning remote access on";
    exposure::require_code(store, ask.code.as_deref(), what, by, now, s)?;
    relay_link::set(store, &ask.url, &ask.token, by, now)?;
    if ask.always {
        always::on(store, by, now)
    } else {
        away::on(store, ask.seconds, by, now)
    }
}
