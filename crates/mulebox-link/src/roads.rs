//! Which relay a session goes through (design.md, Several relays): this machine's own, else its backup, as
//! the owner picked them. `relays.json` has them in that order, beside `relay.json`, which is the own one for an
//! older `mulebox-link`; with one relay there is no `relays.json`, and nothing here changes.
//!
//! The backup is taken at once when the own relay is off, unknown to this token or out of reach, and
//! tried beside it after [`HEAD_START`] with no answer. A relay that holds this machine back for asking too
//! often (429) is no reason for it, and neither is anything the gateway itself says: it would say the same there.
//! All of this is before a session stands. A request that was sent may have reached the node, so it is
//! never sent again by the other way.
//!
//! What worked is used for [`KEPT`], then the own relay is tried first again.

use std::path::Path;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use mulebox_remote::device::{self, CallError, Remote};
use mulebox_remote::dial::{self, DialError, Target};
use serde_json::{Value, json};

use crate::call::{self, Refusal};

const RELAYS: &str = "relays.json";
const RELAY: &str = "relay.json";
/// Which one is in use, for `mulebox remote status` and the page; written with several alone.
const USED: &str = "relay-used.json";
const HEAD_START: Duration = Duration::from_secs(3);
/// How long the backup is used before the own relay is tried first again.
pub const KEPT: Duration = Duration::from_mins(10);

#[derive(Clone, Debug)]
pub struct Road {
    pub id: String,
    pub name: String,
    pub relay: Target,
    pub token: String,
}

/// A session, and whether it goes by the backup.
pub struct Through {
    pub session: Remote,
    pub backup: bool,
}

fn road(row: &Value) -> Option<Road> {
    let relay = dial::parse(row["url"].as_str()?).ok()?;
    Some(Road {
        id: row["id"].as_str().unwrap_or("first").to_owned(),
        name: row["name"].as_str().unwrap_or(&relay.host).to_owned(),
        token: row["token"].as_str()?.to_owned(),
        relay,
    })
}

/// The relays of this machine, its own first.
///
/// # Errors
/// None here, or one that does not read, as `call` says it.
pub fn all(dir: &Path) -> Result<Vec<Road>, Refusal> {
    let read = |name: &str| std::fs::read_to_string(dir.join(name)).ok();
    let one = read(RELAY).ok_or_else(|| {
        (2, "no relay token here: pair again at home once the node's relay is set [remote.not_paired]".to_owned())
    })?;
    let one: Value = serde_json::from_str(&one).map_err(|_| call::bad(dir, RELAY))?;
    if let Some(url) = one["url"].as_str() {
        dial::parse(url).map_err(|e| (2, format!("{e} [relay.unreachable]")))?;
    }
    let own = road(&one).ok_or_else(|| call::bad(dir, RELAY))?;
    let several = read(RELAYS)
        .and_then(|text| serde_json::from_str::<Value>(&text).ok())
        .and_then(|said| {
            let rows = said["relays"].as_array()?.clone();
            rows.iter().map(road).collect::<Option<Vec<Road>>>()
        })
        // An older mulebox that paired again wrote the one file alone: then that is the word.
        .filter(|all| all.first().is_some_and(|r| r.token == own.token));
    Ok(several.unwrap_or_else(|| vec![own]))
}

/// Whether a failed try leaves the other relay to be tried: this one is off, unknown, or not reached.
fn elsewhere(e: &CallError) -> bool {
    match e {
        CallError::Dial(DialError::Status(status)) => *status != 429,
        CallError::Dial(_) => true,
        CallError::Tls(_) | CallError::Broken(_) | CallError::Bye(_) => false,
    }
}

/// Tries `first`, and `second` as the head of this file says: which one answered, else why each did not.
async fn race<T, F>(
    first: F,
    second: Option<F>,
) -> Result<(usize, T), (CallError, Option<CallError>)>
where
    F: Future<Output = Result<T, CallError>>,
{
    let Some(second) = second else {
        return first.await.map(|got| (0, got)).map_err(|e| (e, None));
    };
    let (mut first, mut second) = (Box::pin(first), Box::pin(second));
    let why = tokio::select! {
        got = &mut first => match got {
            Ok(got) => return Ok((0, got)),
            Err(e) if elsewhere(&e) => Some(e),
            Err(e) => return Err((e, None)),
        },
        () = tokio::time::sleep(HEAD_START) => None,
    };
    if let Some(e) = why {
        return second.await.map(|got| (1, got)).map_err(|b| (e, Some(b)));
    }
    tokio::select! {
        got = &mut first => match got {
            Ok(got) => Ok((0, got)),
            Err(e) if elsewhere(&e) => second.await.map(|got| (1, got)).map_err(|b| (e, Some(b))),
            Err(e) => Err((e, None)),
        },
        got = &mut second => match got {
            Ok(got) => Ok((1, got)),
            Err(b) if elsewhere(&b) => first.await.map(|got| (0, got)).map_err(|e| (e, Some(b))),
            Err(b) => Err((b, None)),
        },
    }
}

/// A session through this machine's own relay or its backup.
///
/// # Errors
/// The pairing not readable; or why neither let it in, as `call` says it.
pub async fn connect(dir: &Path) -> Result<Through, Refusal> {
    let mut roads = all(dir)?;
    roads.truncate(2);
    let own = roads[0].id.clone();
    let turned = roads.len() > 1 && by_backup(dir, &roads[1].id, now());
    if turned {
        roads.reverse();
    }
    let mut tries = Vec::new();
    for road in &roads {
        tries.push(device::connect(call::credentials(dir, road)?));
    }
    let second = (tries.len() > 1).then(|| tries.remove(1));
    match race(tries.remove(0), second).await {
        Ok((at, session)) => {
            let used = &roads[at];
            let backup = used.id != own;
            if roads.len() > 1 {
                note(dir, used, backup, now());
            }
            Ok(Through { session, backup })
        }
        Err((e, None)) => Err(call::said(&e)),
        Err((e, Some(other))) => {
            let (own, backup) = if turned { (other, e) } else { (e, other) };
            let name = &roads[usize::from(!turned)].name;
            let (code, why) = call::said(&own);
            // Before the code at its end, which is what `mulebox` reads.
            let (said, coded) = why.rsplit_once(" [").unwrap_or((&why, "remote.session]"));
            Err((
                code,
                format!("{said}; nor its backup, {name}: {backup} [{coded}"),
            ))
        }
    }
}

fn now() -> u64 {
    (SystemTime::now().duration_since(UNIX_EPOCH)).map_or(0, |since| since.as_secs())
}

fn last(dir: &Path) -> Option<Value> {
    serde_json::from_str(&std::fs::read_to_string(dir.join(USED)).ok()?).ok()
}

/// Whether the backup `id` was taken less than [`KEPT`] ago.
fn by_backup(dir: &Path, id: &str, now: u64) -> bool {
    last(dir).is_some_and(|had| {
        had["backup"] == true
            && had["id"] == id
            && (had["at"].as_u64()).is_some_and(|at| (at..at + KEPT.as_secs()).contains(&now))
    })
}

/// Writes down which one is in use: when it is another, or the backup again after its time. A file that cannot be
/// written costs a try of the own relay.
fn note(dir: &Path, road: &Road, backup: bool, now: u64) {
    let same = last(dir).is_some_and(|had| had["id"] == road.id && had["backup"] == backup);
    if same && (!backup || by_backup(dir, &road.id, now)) {
        return;
    }
    let said = json!({"id": road.id, "name": road.name, "backup": backup, "at": now});
    let part = dir.join(format!(".{USED}.{}", std::process::id()));
    if std::fs::write(&part, format!("{said}\n")).is_ok() {
        let _ = std::fs::rename(&part, dir.join(USED));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use mulebox_remote::frames::Bye;
    use std::path::PathBuf;
    use std::pin::Pin;
    use std::sync::Arc;
    use std::sync::atomic::{AtomicUsize, Ordering};
    use tokio::time::Instant;

    type Try = Pin<Box<dyn Future<Output = Result<&'static str, CallError>>>>;

    fn after(s: u64, said: Result<&'static str, CallError>, count: &Arc<AtomicUsize>) -> Try {
        let count = count.clone();
        Box::pin(async move {
            count.fetch_add(1, Ordering::SeqCst);
            tokio::time::sleep(Duration::from_secs(s)).await;
            said
        })
    }

    fn status(code: u16) -> CallError {
        CallError::Dial(DialError::Status(code))
    }

    #[tokio::test(start_paused = true)]
    async fn the_backup_is_taken_when_the_own_relay_is_off_and_never_for_a_refusal() {
        for code in [404, 502, 503] {
            let n = Arc::default();
            let begun = Instant::now();
            let got = race(after(0, Err(status(code)), &n), Some(after(1, Ok("b"), &n))).await;
            assert_eq!(got.unwrap(), (1, "b"));
            assert_eq!(begun.elapsed().as_secs(), 1, "at once");
        }
        let bye = Bye {
            error: "remote.revoked".into(),
            message: "revoked".into(),
        };
        for no in [
            status(429),
            CallError::Bye(bye),
            CallError::Broken("cut".into()),
        ] {
            let n = Arc::default();
            let got = race(after(1, Err(no), &n), Some(after(0, Ok("b"), &n))).await;
            assert!(got.unwrap_err().1.is_none());
            assert_eq!(
                n.load(Ordering::SeqCst),
                1,
                "the backup heard nothing of it"
            );
        }
    }

    #[tokio::test(start_paused = true)]
    async fn an_own_relay_with_no_answer_has_three_seconds_and_may_still_win() {
        let n = Arc::default();
        let begun = Instant::now();
        let got = race(after(15, Ok("own"), &n), Some(after(1, Ok("b"), &n))).await;
        assert_eq!((got.unwrap(), begun.elapsed().as_secs()), ((1, "b"), 4));
        let got = race(after(4, Ok("own"), &n), Some(after(9, Ok("b"), &n))).await;
        assert_eq!(got.unwrap(), (0, "own"));
        let got = race(after(2, Ok("own"), &n), Some(after(0, Ok("b"), &n))).await;
        assert_eq!(got.unwrap(), (0, "own"));
        assert_eq!(
            n.load(Ordering::SeqCst),
            5,
            "the last backup was never asked"
        );
        // Slow, then a refusal: that is the answer, though the backup was asked beside it.
        let got = race(after(4, Err(status(429)), &n), Some(after(9, Ok("b"), &n)));
        assert!(got.await.is_err());
        let got = race(
            after(0, Err(status(404)), &n),
            Some(after(0, Err(status(503)), &n)),
        );
        let (own, backup) = got.await.unwrap_err();
        assert!(own.to_string().contains("404") && backup.is_some());
    }

    fn folder(tag: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("mblr-{}-{tag}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn one_relay_is_as_before_and_an_older_pairing_wins_over_a_stale_list() {
        let dir = folder("files");
        assert!(all(&dir).unwrap_err().1.contains("[remote.not_paired]"));
        let row = |id: &str, token: &str| json!({"id": id, "name": id, "url": "wss://m.example.com", "token": token});
        std::fs::write(dir.join(RELAY), row("x", "t1").to_string()).unwrap();
        assert_eq!(all(&dir).unwrap().len(), 1);
        let list = json!({"relays": [row("first", "t1"), row("0123456789abcdef", "t2")]});
        std::fs::write(dir.join(RELAYS), list.to_string()).unwrap();
        let ids: Vec<String> = all(&dir).unwrap().into_iter().map(|r| r.id).collect();
        assert_eq!(ids, ["first", "0123456789abcdef"]);
        std::fs::write(dir.join(RELAY), row("x", "t3").to_string()).unwrap();
        assert_eq!(all(&dir).unwrap()[0].token, "t3");
        assert_eq!(all(&dir).unwrap().len(), 1);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn the_backup_is_kept_for_its_time_then_the_own_relay_is_first_again() {
        let dir = folder("used");
        let road = Road {
            id: "b".into(),
            name: "travel".into(),
            relay: dial::parse("wss://b.example.com").unwrap(),
            token: "t".into(),
        };
        assert!(!by_backup(&dir, "b", 1000));
        note(&dir, &road, true, 1000);
        assert!(by_backup(&dir, "b", 1599));
        assert!(!by_backup(&dir, "b", 1600) && !by_backup(&dir, "c", 1000));
        note(&dir, &road, true, 1300);
        assert!(
            !by_backup(&dir, "b", 1600),
            "used again is not a longer time"
        );
        note(&dir, &road, true, 1700);
        assert!(by_backup(&dir, "b", 1700));
        note(&dir, &road, false, 1800);
        assert!(!by_backup(&dir, "b", 1800));
        std::fs::remove_dir_all(dir).unwrap();
    }
}
