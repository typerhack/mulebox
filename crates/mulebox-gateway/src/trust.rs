//! Whose trust ends soon (design.md, Always connected): a dev machine is paired for 90 days, 30 unused,
//! and paired again at home alone, so its end is said 14 days before, on the machine and at the node.

use serde_json::{Value, json};

use crate::devices::{self, Devices, Role, State};
use crate::store::Store;
use crate::{DAY, Error, Now, Settings};

pub const SOON_DAYS: i64 = 14;

/// Each dev machine whose trust ends within [`SOON_DAYS`], the soonest first: its name, when, and
/// `unused` when using it again is enough. A node's trust is renewed by itself (renewal.rs).
///
/// # Errors
/// A store that does not read.
pub fn soon(store: &Store, now: Now) -> Result<Vec<Value>, Error> {
    let s = Settings::default();
    let table: Devices = store.read_json(devices::FILE)?.unwrap_or_default();
    let mut rows: Vec<(Now, Value)> = (table.devices.iter())
        .filter(|d| d.role == Role::Device && d.state(now, &s) == State::Trusted)
        .map(|d| (d.trust_ends(&s), d))
        .filter(|(ends, _)| ends - now <= SOON_DAYS * DAY)
        .map(|(ends, d)| {
            let last = d.cert_until.min(d.paired_at + s.total_days * DAY);
            let unused = ends < last && last - now > SOON_DAYS * DAY;
            (
                ends,
                json!({"name": d.name, "ends": ends, "unused": unused}),
            )
        })
        .collect();
    rows.sort_by_key(|(ends, _)| *ends);
    Ok(rows.into_iter().map(|(_, row)| row).collect())
}
