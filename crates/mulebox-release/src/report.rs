//! What an upgrade did, program by program, and its words for the upgrader's last line
//! (`mulebox-gateway-upgrade: <outcome>: <words>`, read by the client).

use crate::program::BEFORE;

/// What became of one installed program.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Outcome {
    Upgraded {
        from: String,
        to: String,
    },
    Already(String),
    /// The release has no such program for this target: the one installed left as it is.
    NotInRelease {
        current: Option<String>,
    },
}

/// Each installed program and what became of it, in the order they were upgraded.
#[derive(Debug, Default, PartialEq, Eq)]
pub struct Report(pub Vec<(&'static str, Outcome)>);

impl Report {
    #[must_use]
    pub fn of(&self, name: &str) -> Option<&Outcome> {
        self.0.iter().find(|(n, _)| *n == name).map(|(_, o)| o)
    }

    /// Whether any program was upgraded; `already` is said only when none was.
    #[must_use]
    pub fn changed(&self) -> bool {
        self.0
            .iter()
            .any(|(_, o)| matches!(o, Outcome::Upgraded { .. }))
    }

    /// One phrase per program, as `mulebox-gateway 1.140.0 -> 1.141.0; mulebox-slices already
    /// 1.141.0`.
    #[must_use]
    pub fn words(&self) -> String {
        self.0
            .iter()
            .map(|(name, o)| phrase(name, o))
            .collect::<Vec<_>>()
            .join("; ")
    }
}

pub(crate) fn phrase(name: &str, outcome: &Outcome) -> String {
    match outcome {
        Outcome::Upgraded { from, to } => format!("{name} {from} -> {to}"),
        Outcome::Already(v) => format!("{name} already {v}"),
        Outcome::NotInRelease { current } => format!(
            "{name} left at {}: not in this release",
            current.as_deref().unwrap_or(BEFORE)
        ),
    }
}
