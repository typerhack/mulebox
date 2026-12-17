//! Slots and the names of their units. A slot is a job's or a round's ULID, or a listening
//! runner's name; every unit the service touches is named here, from a slot, so no name a caller
//! sends ever reaches systemd as it is.
//!
//! - a ULID slot: `mulebox-<ULID>.slice`, holding `mulebox-job-<ULID>.service` or
//!   `mulebox-run-<ULID>.service`;
//! - a runner's slot: `mulebox-runner\x2d<name>.slice`, holding `mulebox-listen-<name>.service`,
//!   the name escaped as systemd escapes it (`-` as `\x2d`). systemd reads every dash in a
//!   slice's name as a level, so `runner-` is escaped too: each runner's slice is a direct child
//!   of `mulebox.slice`, a sibling of the jobs' slices, never all of them inside one
//!   `mulebox-runner.slice` weighing as one job.

use crate::Refusal;
use crate::error::code;

/// mulebox's own slice, a sibling of `user.slice` and `system.slice`.
pub const PARENT: &str = "mulebox.slice";

const CROCKFORD: &[u8] = b"0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const ULID_LEN: usize = 26;
/// As mulebox's runner names (`common/config_reader.py` `NAME_RE`, `runners/names.py` `MAX_NAME`).
const MAX_RUNNER: usize = 64;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Slot {
    /// A job's or a round's ULID: canonical uppercase Crockford base32, first character at most 7.
    Ulid(String),
    /// A listening runner's name.
    Runner(String),
}

/// What runs in a slot (`start`'s `kind`).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    /// An agent job's host unit.
    Job,
    /// A `jit` or `once` runner's round.
    Run,
    /// A listening runner.
    Listen,
}

fn is_ulid(s: &str) -> bool {
    s.len() == ULID_LEN && s.bytes().all(|b| CROCKFORD.contains(&b)) && s.as_bytes()[0] <= b'7'
}

fn is_runner(s: &str) -> bool {
    let mut bytes = s.bytes();
    s.len() <= MAX_RUNNER
        && bytes.next().is_some_and(|b| b.is_ascii_alphanumeric())
        && bytes.all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'_' | b'-'))
}

/// systemd's escaping of a unit name's part, for the characters a runner's name may hold.
fn escape(s: &str) -> String {
    s.replace('-', "\\x2d")
}

fn unescape(s: &str) -> String {
    s.replace("\\x2d", "-")
}

impl Slot {
    /// Reads a slot as a caller sent it. A name that is a ULID is one.
    ///
    /// # Errors
    /// `slices.bad_slot` for anything else.
    pub fn parse(s: &str) -> Result<Self, Refusal> {
        if is_ulid(s) {
            Ok(Self::Ulid(s.to_owned()))
        } else if is_runner(s) {
            Ok(Self::Runner(s.to_owned()))
        } else {
            Err(Refusal::new(
                code::BAD_SLOT,
                "a slot is a job's ULID or a runner's name (letters, digits, `.`, `_`, `-`, at most 64)",
            ))
        }
    }

    #[must_use]
    pub fn as_str(&self) -> &str {
        match self {
            Self::Ulid(s) | Self::Runner(s) => s,
        }
    }

    /// The slot's slice, a direct child of `mulebox.slice`.
    #[must_use]
    pub fn slice(&self) -> String {
        match self {
            Self::Ulid(id) => format!("mulebox-{id}.slice"),
            Self::Runner(name) => format!("mulebox-{}.slice", escape(&format!("runner-{name}"))),
        }
    }

    /// The service of `kind` in this slot: a job or a round in a ULID's slot, a listening runner
    /// in its own.
    ///
    /// # Errors
    /// `slices.bad_kind` for a kind the slot cannot hold.
    pub fn service(&self, kind: Kind) -> Result<String, Refusal> {
        match (self, kind) {
            (Self::Ulid(id), Kind::Job) => Ok(format!("mulebox-job-{id}.service")),
            (Self::Ulid(id), Kind::Run) => Ok(format!("mulebox-run-{id}.service")),
            (Self::Runner(name), Kind::Listen) => {
                Ok(format!("mulebox-listen-{}.service", escape(name)))
            }
            _ => Err(Refusal::new(
                code::BAD_KIND,
                "`job` and `run` go in a ULID's slot, `listen` in a runner's",
            )),
        }
    }

    /// Every service this slot may hold.
    #[must_use]
    pub fn services(&self) -> Vec<String> {
        [Kind::Job, Kind::Run, Kind::Listen]
            .into_iter()
            .filter_map(|k| self.service(k).ok())
            .collect()
    }

    /// The slot a unit of mulebox's belongs to, from its name; `None` for any other unit.
    #[must_use]
    pub fn of_unit(unit: &str) -> Option<Self> {
        let name = if let Some(rest) = unit.strip_suffix(".slice") {
            let rest = rest.strip_prefix("mulebox-")?;
            match rest.strip_prefix("runner\\x2d") {
                Some(runner) => unescape(runner),
                None => rest.to_owned(),
            }
        } else {
            let rest = unit.strip_suffix(".service")?;
            let rest = ["mulebox-job-", "mulebox-run-", "mulebox-listen-"]
                .iter()
                .find_map(|p| rest.strip_prefix(p))?;
            unescape(rest)
        };
        let slot = Self::parse(&name).ok()?;
        (slot.slice() == unit || slot.services().iter().any(|s| s == unit)).then_some(slot)
    }
}

impl Kind {
    /// Reads `start`'s `kind`.
    ///
    /// # Errors
    /// `slices.bad_kind` for anything but `job`, `run` and `listen`.
    pub fn parse(s: &str) -> Result<Self, Refusal> {
        match s {
            "job" => Ok(Self::Job),
            "run" => Ok(Self::Run),
            "listen" => Ok(Self::Listen),
            _ => Err(Refusal::new(
                code::BAD_KIND,
                "a kind is `job`, `run` or `listen`",
            )),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Kind, Slot};

    const ID: &str = "01JFZ8D4X2K3M4N5P6Q7R8S9TV";

    #[test]
    fn a_ulid_names_its_units() {
        let slot = Slot::parse(ID).unwrap();
        assert_eq!(slot.slice(), format!("mulebox-{ID}.slice"));
        assert_eq!(
            slot.service(Kind::Job).unwrap(),
            format!("mulebox-job-{ID}.service")
        );
        assert!(slot.service(Kind::Listen).is_err());
    }

    #[test]
    fn a_runners_slice_is_one_level_under_mulebox() {
        let slot = Slot::parse("build-1").unwrap();
        assert_eq!(slot.slice(), "mulebox-runner\\x2dbuild\\x2d1.slice");
        assert_eq!(
            slot.service(Kind::Listen).unwrap(),
            "mulebox-listen-build\\x2d1.service"
        );
        // One dash, after `mulebox`: its parent is mulebox.slice.
        assert_eq!(slot.slice().matches('-').count(), 1);
    }

    #[test]
    fn units_map_back_to_their_slots() {
        for slot in [Slot::parse(ID).unwrap(), Slot::parse("a.b_c-d").unwrap()] {
            assert_eq!(Slot::of_unit(&slot.slice()), Some(slot.clone()));
            for unit in slot.services() {
                assert_eq!(Slot::of_unit(&unit), Some(slot.clone()));
            }
        }
        for other in [
            "mulebox.slice",
            "user.slice",
            "mulebox-job-x y.service",
            "sshd.service",
        ] {
            assert_eq!(Slot::of_unit(other), None, "{other}");
        }
    }

    #[test]
    fn bad_slots_are_refused() {
        let long = "a".repeat(65);
        for bad in ["", "-x", "../x", "a b", "x\\x2d", "a/b", long.as_str()] {
            assert_eq!(
                Slot::parse(bad).unwrap_err().code,
                "slices.bad_slot",
                "{bad}"
            );
        }
        // Past 128 bits is no ULID: a runner's name, which cannot hold a job.
        let past = Slot::parse("8ZZZZZZZZZZZZZZZZZZZZZZZZZ").unwrap();
        assert!(matches!(past, Slot::Runner(_)));
        assert!(past.service(Kind::Job).is_err());
    }
}
