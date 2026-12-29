//! The `audit` request (M27.10): the newest lines of both logs, read for the owner's dashboard. The
//! pairing log (`audit.jsonl`: pairings, revocations, codes, away mode, limits) and the requests
//! log (`requests.jsonl`: every session and request from away) merged, newest first, each line
//! tagged with its log. Only the end of each file is read, so a long log costs no more than a
//! short one; lines that do not parse are skipped. Neither log holds a key, a code or a payload.
//!
//! `own` is what one device reads of them from away (`remote_page.rs`): its own lines, no other's.

use std::fs::{self, File};
use std::io::{Read as _, Seek as _, SeekFrom};
use std::path::Path;

use serde_json::{Value, json};

use crate::devices::Device;
use crate::serve::log;
use crate::store::Store;
use crate::{Error, audit, exposure};

/// Lines given at most in one answer, and when none is asked.
pub const MOST: usize = 500;
pub const USUAL: usize = 100;
/// How much of the end of each log is read.
pub const TAIL_BYTES: u64 = 4 * 1024 * 1024;

/// The newest `limit` lines older than `before` (all when None), and whether earlier ones were
/// left out of this answer.
///
/// # Errors
/// When a log is a link or cannot be read.
pub fn read(store: &Store, limit: Option<usize>, before: Option<i64>) -> Result<Value, Error> {
    let limit = limit.unwrap_or(USUAL).clamp(1, MOST);
    let mut rows = lines(&store.path(audit::FILE), "pairing", |_| true)?;
    rows.extend(lines(&store.path(log::FILE), "requests", |_| true)?);
    rows.retain(|r| before.is_none_or(|b| at(r) < b));
    rows.sort_by_key(|r| std::cmp::Reverse(at(r)));
    // A page never splits one second: `before` is a whole second, so lines of the second cut at
    // the edge would be skipped by the next page. They go to the next page instead, or, when the
    // whole page is that second, all of them come in this one.
    let mut end = rows.len().min(limit);
    if rows.len() > limit {
        let edge = at(&rows[limit]);
        end = rows[..limit].iter().take_while(|r| at(r) > edge).count();
        if end == 0 {
            end = rows.iter().take_while(|r| at(r) >= edge).count();
        }
    }
    let more = rows.len() > end;
    rows.truncate(end);
    Ok(json!({"entries": rows, "more": more}))
}

/// The newest [`USUAL`] lines about `device`, or of what it did from away, newest first; none from
/// before it was paired, as its name may have been another machine's then.
///
/// # Errors
/// As [`read`].
pub fn own(dir: &Path, device: &Device) -> Result<Vec<Value>, Error> {
    let by = exposure::from_away(&device.name);
    let mine = |row: &Value| {
        let about = match row["fingerprint"].as_str() {
            Some(key) => key == device.fingerprint,
            None => row["device"] == device.name.as_str(),
        };
        at(row) >= device.paired_at && (about || row["by"] == by.as_str())
    };
    // Most lines are other machines': only one with its name in it is worth parsing.
    let named = |line: &str| line.contains(&device.name);
    let mut rows = lines(&dir.join(audit::FILE), "pairing", named)?;
    rows.extend(lines(&dir.join(log::FILE), "requests", named)?);
    rows.retain(mine);
    for row in &mut rows {
        // The line of a machine this one revoked: its name is known here, its key is not.
        if row["fingerprint"] != device.fingerprint.as_str()
            && let Some(fields) = row.as_object_mut()
        {
            fields.remove("fingerprint");
        }
    }
    rows.sort_by_key(|r| std::cmp::Reverse(at(r)));
    rows.truncate(USUAL);
    Ok(rows)
}

/// The lines of the audit log from `since` on, newest first (permission.rs).
///
/// # Errors
/// As [`read`].
pub fn recent(dir: &Path, since: i64) -> Result<Vec<Value>, Error> {
    let mut rows = lines(&dir.join(audit::FILE), "pairing", |_| true)?;
    rows.retain(|r| at(r) >= since);
    rows.reverse(); // written in order; two of one second keep theirs
    Ok(rows)
}

fn at(row: &Value) -> i64 {
    row.get("at").and_then(Value::as_i64).unwrap_or(0)
}

/// The parsed `wanted` lines at the end of one log, each tagged `log`; none when it does not exist.
fn lines(path: &Path, tag: &str, wanted: impl Fn(&str) -> bool) -> Result<Vec<Value>, Error> {
    let Some(text) = tail(path, TAIL_BYTES)? else {
        return Ok(Vec::new());
    };
    Ok(text
        .lines()
        .filter(|line| wanted(line))
        .filter_map(|line| serde_json::from_str::<Value>(line).ok())
        .filter_map(|mut row| {
            row.as_object_mut()?.insert("log".into(), tag.into());
            Some(row)
        })
        .collect())
}

/// The last `most` bytes of `path`, from its first whole line; None when there is no file.
pub(crate) fn tail(path: &Path, most: u64) -> Result<Option<String>, Error> {
    match fs::symlink_metadata(path) {
        Err(_) => return Ok(None),
        Ok(meta) if !meta.is_file() => {
            return Err(Error::Store(format!(
                "{} is not a plain file",
                path.display()
            )));
        }
        Ok(_) => {}
    }
    let mut file = File::open(path)?;
    let size = file.metadata()?.len();
    let start = size.saturating_sub(most);
    file.seek(SeekFrom::Start(start))?;
    let mut bytes = Vec::new();
    file.read_to_end(&mut bytes)?;
    let text = String::from_utf8_lossy(&bytes);
    let whole = if start > 0 {
        text.split_once('\n').map_or("", |(_, rest)| rest)
    } else {
        &text
    };
    Ok(Some(whole.to_owned()))
}
