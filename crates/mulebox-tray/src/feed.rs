//! What `mulebox status --bar --menu --follow` prints, one JSON object a line (docs/design.md,
//! mulebox in the desktop's bar). A key this program does not know is ignored, and one that is
//! missing or null is not known: the CLI decides what the menu says, this only reads it.

use serde::Deserialize;

/// The four icons.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Idle,
    Running,
    NeedsYou,
    Unreachable,
}

impl State {
    pub const ALL: [Self; 4] = [Self::Idle, Self::Running, Self::NeedsYou, Self::Unreachable];

    fn read(word: &str) -> Self {
        match word {
            "idle" => Self::Idle,
            "running" => Self::Running,
            "needs_you" => Self::NeedsYou,
            _ => Self::Unreachable, // not known, so not claimed to be well
        }
    }
}

/// A row of the menu.
#[derive(Clone, Debug, Default, PartialEq, Eq, Deserialize)]
pub struct Row {
    #[serde(default)]
    pub kind: String,
    #[serde(default)]
    pub icon: Option<String>,
    #[serde(default, deserialize_with = "or_default")]
    pub text: String,
    #[serde(default, deserialize_with = "or_default")]
    pub enabled: bool,
    /// The arguments a click gives the same `mulebox`.
    #[serde(default)]
    pub run: Option<Vec<String>>,
    /// An action of this program's own: `refresh`, `hide` or `hide-until-login`.
    #[serde(default)]
    pub tray: Option<String>,
    #[serde(default, deserialize_with = "or_default")]
    pub rows: Vec<Row>,
}

/// Something to notify the owner of, once.
#[derive(Clone, Debug, Default, PartialEq, Eq, Deserialize)]
pub struct Notice {
    pub ids: Vec<String>,
    pub title: String,
    #[serde(default, deserialize_with = "or_default")]
    pub text: String,
    /// The arguments a click gives the same `mulebox`; None when it can open nothing.
    #[serde(default)]
    pub run: Option<Vec<String>>,
    /// What to run beside `run`, so what was opened counts as seen.
    #[serde(default)]
    pub seen_run: Option<Vec<String>>,
    /// What to run once it is shown, so it is never told again.
    #[serde(default, deserialize_with = "or_default")]
    pub told_run: Vec<String>,
}

fn or_default<'de, D, T>(from: D) -> Result<T, D::Error>
where
    D: serde::Deserializer<'de>,
    T: Default + Deserialize<'de>,
{
    Ok(Option::<T>::deserialize(from)?.unwrap_or_default())
}

/// One line of the feed, as far as this program needs it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Said {
    pub state: State,
    pub menu: Vec<Row>,
    /// What to give `mulebox` when the menu opens, so the failures it lists count as seen; None
    /// when there is nothing to tell.
    pub seen_run: Option<Vec<String>>,
    /// Facts of an earlier answer, as the CLI gives at its start before the node answers.
    pub old: bool,
    /// Empty unless the owner turned notifications on.
    pub notices: Vec<Notice>,
}

impl Said {
    /// Reads one line; the reason when it is not one of the feed's objects.
    ///
    /// # Errors
    /// The line is not JSON, or has no `state`.
    pub fn read(line: &str) -> Result<Self, String> {
        #[derive(Deserialize)]
        struct Line {
            state: String,
            #[serde(default, deserialize_with = "or_default")]
            menu: Vec<Row>,
            #[serde(default)]
            seen_run: Option<Vec<String>>,
            #[serde(default, deserialize_with = "or_default")]
            old: bool,
            #[serde(default, deserialize_with = "or_default")]
            notices: Vec<Notice>,
        }
        let line: Line = serde_json::from_str(line).map_err(|e| e.to_string())?;
        Ok(Self {
            state: State::read(&line.state),
            menu: line.menu,
            seen_run: line.seen_run.filter(|args| !args.is_empty()),
            old: line.old,
            notices: line.notices,
        })
    }

    /// The state in words: the menu's first row, or the program's name.
    #[must_use]
    pub fn words(&self) -> &str {
        self.menu
            .iter()
            .map(|row| row.text.as_str())
            .find(|text| !text.is_empty())
            .unwrap_or("mulebox")
    }
}

#[cfg(test)]
mod tests {
    use super::{Said, State};

    #[test]
    fn a_line_of_the_design_note_is_read() {
        let said = Said::read(
            r#"{"schema": 1, "state": "needs_you", "at": 1798120920, "nodes": [], "menu": [
                {"kind": "head", "icon": null, "text": "Needs you: 1 failure", "enabled": false,
                 "run": null, "rows": []},
                {"kind": "row", "icon": "play", "text": "example-app check", "enabled": true,
                 "run": ["dashboard", "open", "--job", "j-7f3a"], "rows": []},
                {"run": null, "tray": "refresh"}]}"#,
        )
        .expect("a line");
        assert_eq!(said.state, State::NeedsYou);
        assert_eq!(said.words(), "Needs you: 1 failure");
        let run = said.menu[1].run.as_deref().expect("arguments");
        assert_eq!(run, ["dashboard", "open", "--job", "j-7f3a"]);
        assert_eq!(said.menu[2].tray.as_deref(), Some("refresh"));
    }

    #[test]
    fn what_is_new_or_null_is_no_error() {
        let said = Said::read(r#"{"state": "asleep", "menu": null, "new": {"a": 1}}"#).unwrap();
        assert_eq!((said.state, said.menu.len()), (State::Unreachable, 0));
        assert_eq!(said.words(), "mulebox");
        let row = &Said::read(r#"{"state":"idle","menu":[{"text":null,"rows":null}]}"#)
            .unwrap()
            .menu[0];
        assert!(row.text.is_empty() && !row.enabled && row.rows.is_empty());
    }

    #[test]
    fn anything_else_is_refused() {
        for line in ["", "mulebox: error", "[]", "{}"] {
            assert!(Said::read(line).is_err(), "{line}");
        }
    }
}
