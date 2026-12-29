//! An upgrade of the node asked from away (design.md, Upgrading the node from away, M27.20).
//!
//! A device's `upgrade` message may be `release`, with exactly the version and the node and the
//! owner's 2FA code, or `follow`, with a job id: nothing else. For `release` the gateway first asks
//! the coordinator whether it may be asked at all (`release_check`: the node can, and the version
//! is newer), so no code is spent on a node that cannot; then it checks the code itself
//! (exposure.rs, counted with every other code) and writes what it confirmed in its audit log, the
//! device, the node and the version; only then does the request go on, without the code. The
//! coordinator stamps the row with the device's key, and only that key follows it.

use mulebox_remote::frames::{self, Exit, Frame, Kind, Open};
use serde_json::{Map, Value, json};

use super::entry;
use super::exec::{Ctx, refusal};
use super::state::Snapshot;
use crate::audit::{self, Record};
use crate::exposure;
use crate::store::Store;

/// What a device asked to be confirmed before its `release` goes on.
pub struct Asked {
    pub node: String,
    pub version: String,
    pub code: Option<String>,
    /// The request's line with `release_check` in place of its body, for the coordinator.
    pub check: Value,
}

const DEV_MACHINE: &str = "dev_machine";

fn invalid(why: &str) -> Exit {
    refusal(
        "remote.request_invalid",
        format!("an upgrade from away {why}"),
    )
}

/// A canonical MAJOR.MINOR.PATCH: digits only, no leading zero, six digits a part at most.
#[must_use]
pub fn canonical(version: &str) -> bool {
    let parts: Vec<&str> = version.split('.').collect();
    parts.len() == 3
        && parts.iter().all(|p| {
            (1..=6).contains(&p.len())
                && p.bytes().all(|b| b.is_ascii_digit())
                && (p.len() == 1 || !p.starts_with('0'))
        })
}

fn plain(word: &str) -> bool {
    (1..=64).contains(&word.len())
        && word
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
}

fn text<'a>(body: &'a Map<String, Value>, key: &str) -> Option<&'a str> {
    body.get(key).and_then(Value::as_str)
}

/// Checks an `upgrade` request's `line`, rewriting its body to what goes on; for a `release`,
/// what to confirm first.
///
/// # Errors
/// A body that is not one of the two shapes, word for word.
pub fn screen(line: &mut Value) -> Result<Option<Asked>, Exit> {
    let body = line["body"]
        .as_object()
        .cloned()
        .ok_or_else(|| invalid("has no body"))?;
    // every request of a dev machine says its mulebox, which the coordinator reads and takes off
    // (coordinator/clients.py, `heard`): passed on as it is, and never counted as a field here
    let said = body.get(DEV_MACHINE).cloned();
    let keys: Vec<&str> = body
        .keys()
        .map(String::as_str)
        .filter(|k| *k != DEV_MACHINE)
        .collect();
    match text(&body, "action") {
        Some("follow") => {
            if keys.len() != 2 || !text(&body, "job_id").is_some_and(plain) {
                return Err(invalid("follows with `job_id` alone"));
            }
            Ok(None)
        }
        Some("release") => {
            let mut sorted = keys.clone();
            sorted.sort_unstable();
            if sorted != ["action", "code", "node", "version"] {
                return Err(invalid(
                    "to a release takes exactly `version`, `node` and `code`",
                ));
            }
            let (Some(version), Some(node)) = (text(&body, "version"), text(&body, "node")) else {
                return Err(invalid("names its version and node as text"));
            };
            if !canonical(version) || !plain(node) {
                return Err(invalid(
                    "names a version as MAJOR.MINOR.PATCH and a node by name",
                ));
            }
            let code = text(&body, "code").map(str::to_owned);
            line["body"] = json!({"action": "release", "worker": node, "version": version});
            if let Some(said) = said {
                line["body"][DEV_MACHINE] = said;
            }
            let mut check = line.clone();
            check["body"]["action"] = json!("release_check");
            Ok(Some(Asked {
                node: node.to_owned(),
                version: version.to_owned(),
                code,
                check,
            }))
        }
        _ => Err(invalid("is `release` or `follow` only")),
    }
}

/// The coordinator's answer to `release_check`: whether every part on the node can.
async fn node_can(asked: &Asked, ctx: &Ctx<'_>) -> Result<(), Exit> {
    let queued = ctx.shared.snapshot.borrow().limits.queued_jobs;
    let open = Open {
        op: "rpc".into(),
        args: Vec::new(),
    };
    let down = |e: &dyn std::fmt::Display| entry::down(&e.to_string());
    let (mut from, mut to) = entry::open(&ctx.shared.config.entry, &open, ctx.device, queued)
        .await
        .map_err(|e| down(&e))?;
    let mut line = serde_json::to_vec(&asked.check).unwrap_or_default();
    line.push(b'\n');
    frames::write(&mut to, &Frame::new(Kind::Data, line))
        .await
        .map_err(|e| down(&e))?;
    // The line is all it needs: it may have answered and closed by now, so what counts is the
    // answer read below, not whether this end still reached it.
    let _ = frames::write(&mut to, &Frame::new(Kind::End, Vec::new())).await;
    let mut said = Vec::new();
    loop {
        match frames::read(&mut from).await.map_err(|e| down(&e))? {
            Some(frame) if frame.kind == Kind::Data => said.extend_from_slice(&frame.body),
            Some(frame) if frame.kind == Kind::Exit => {
                let exit: Exit = frame.parse().map_err(|e| down(&e))?;
                if said.is_empty() && exit.error.is_some() {
                    return Err(exit); // the entry refused before the coordinator was asked
                }
                break;
            }
            Some(_) => {}
            None => return Err(entry::down("it ended without an exit")),
        }
        if said.len() > 1 << 16 {
            return Err(entry::down("its answer is too long"));
        }
    }
    let first = said.split(|b| *b == b'\n').next().unwrap_or_default();
    let reply: Value = serde_json::from_slice(first).unwrap_or(Value::Null);
    if reply["type"] == "upgrade_ok" && reply["body"]["can"] == true {
        return Ok(());
    }
    let code = reply["body"]["error_code"].as_str().unwrap_or_default();
    let message = reply["body"]["message"].as_str().unwrap_or("no answer");
    if code.starts_with("upgrade.") || code.starts_with("remote.") {
        return Err(refusal(code, message));
    }
    Err(refusal(
        "upgrade.unsupported",
        format!(
            "the node's mulebox cannot upgrade itself from a release ({message}); upgrade it \
             once at home with `mulebox setup`"
        ),
    ))
}

/// Confirms `asked`: the node can, then the owner's code, then the audit record.
///
/// # Errors
/// The node's refusal, `remote.code_needed`, a wrong or used code, a lock-out.
pub async fn confirm(asked: Asked, ctx: &Ctx<'_>) -> Result<(), Exit> {
    node_can(&asked, ctx).await?;
    let (dir, device) = (ctx.shared.dir.clone(), ctx.device.clone());
    let (now, settings) = (ctx.shared.now(), ctx.shared.config.settings);
    let done = tokio::task::spawn_blocking(move || {
        let store = Store::open(&dir)?;
        // Under the store's lock, as a revoke is: none comes between this and the record.
        Snapshot::load(&dir, now, &settings).admits(&device)?;
        let by = format!("{} from away", device.name);
        exposure::require_code(
            &store,
            asked.code.as_deref(),
            "upgrading the node from away",
            &by,
            now,
            &settings,
        )?;
        let detail = format!("upgrade {} to {}", asked.node, asked.version);
        let mut record = Record::new(now, "upgrade_asked");
        record.device = Some(&device.name);
        record.fingerprint = Some(&device.fingerprint);
        record.by = Some(&by);
        record.detail = Some(&detail);
        audit::write(&store, &record)
    })
    .await
    .map_err(|e| refusal("remote.internal", e.to_string()))?;
    done.map_err(|e| refusal(e.code(), e.to_string()))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn line(body: &Value) -> Value {
        json!({"v": 1, "type": "upgrade", "request_id": "r1", "body": body})
    }

    #[test]
    fn a_release_loses_its_code_and_gets_a_check() {
        let mut said = line(&json!({"action": "release", "version": "1.160.0",
                                    "node": "build-1", "code": "123456"}));
        let asked = screen(&mut said).unwrap().unwrap();
        assert_eq!(
            said["body"],
            json!({"action": "release", "worker": "build-1", "version": "1.160.0"})
        );
        assert_eq!(asked.code.as_deref(), Some("123456"));
        assert_eq!(asked.check["body"]["action"], "release_check");
        assert_eq!(asked.check["request_id"], "r1");
        assert!(!said.to_string().contains("123456"));
    }

    #[test]
    fn anything_but_the_two_shapes_is_refused() {
        for body in [
            json!({"action": "release", "version": "1.160.0", "node": "build-1"}),
            json!({"action": "release", "version": "1.160.0", "node": "build-1",
                   "code": "1", "first": false}),
            json!({"action": "release", "version": "latest", "node": "build-1", "code": "1"}),
            json!({"action": "release", "version": "1.160.0", "node": "../x", "code": "1"}),
            json!({"action": "queue", "version": "1.160.0", "worker": "build-1"}),
            json!({"action": "follow", "job_id": "job-1", "extra": 1}),
            json!({"action": "done", "job_id": "job-1", "passed": true}),
        ] {
            assert!(screen(&mut line(&body)).is_err(), "{body}");
        }
        let mut follow = line(&json!({"action": "follow", "job_id": "job-01ABC",
                                      "dev_machine": {"version": "1.160.0"}}));
        assert!(screen(&mut follow).unwrap().is_none());
        let mut said = line(
            &json!({"action": "release", "version": "1.160.0", "node": "build-1",
                                    "code": "1", "dev_machine": {"version": "1.160.0"}}),
        );
        screen(&mut said).unwrap();
        assert_eq!(said["body"]["dev_machine"]["version"], "1.160.0");
    }

    #[test]
    fn versions_are_canonical() {
        assert!(canonical("1.160.0") && canonical("0.0.1"));
        for bad in ["1.160", "01.1.1", "1.1.1.1", "1.a.1", "", "1234567.0.0"] {
            assert!(!canonical(bad), "{bad}");
        }
    }
}
