//! One request in, one reply out, as JSON lines: how the coordinator asks the gateway over SSH at
//! pairing (`mulebox-gateway --store <dir> request`), and later over the gateway's own socket.
//!
//! ```text
//! {"command": "pair_begin", "by": "...", "name": ..., "algorithm": ..., "public_key": ...}
//! {"command": "pair_finish", "by": "...", "pairing": ..., "code": ...}
//! {"command": "list"}
//! {"command": "revoke", "by": "...", "name": ...}
//! ```
//!
//! A reply is `{"ok": true, ...}` or `{"ok": false, "error": "<code>", "message": "..."}`.
//! Setting 2FA up and resetting it are not requests: only the gateway's user runs them (`init`,
//! `reset-2fa`).

use serde::Deserialize;
use serde_json::{Value, json};

use crate::admin;
use crate::pairing::{self, Begin, Finish};
use crate::store::Store;
use crate::{Error, Now, Settings};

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
        other => Err(invalid(format!("unknown command {other:?}"))),
    }
}
