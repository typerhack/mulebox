//! What `mulebox status --bar --menu --follow` prints, one JSON object a line (docs/design.md,
//! mulebox in the desktop's bar). A key this program does not know is ignored, and one that is
//! missing or null is not known: the CLI decides what the menu says, this only reads it.

use serde::Deserialize;

/// What the icon says.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Idle,
    Running,
    NeedsYou,
    /// `NeedsYou` for a pause alone, with no node left to start a job.
    Paused,
    /// mulebox was turned off on the node.
    Off,
    Unreachable,
    /// `Running`, with an upgrade this many eighths done.
    Upgrading(u8),
}

/// An upgrade never fills the logo: only its end is the end.
pub const UPGRADE_STEPS: u8 = 8;

impl State {
    /// Those that are one drawing each.
    pub const ALL: [Self; 6] = [
        Self::Idle,
        Self::Running,
        Self::NeedsYou,
        Self::Paused,
        Self::Off,
        Self::Unreachable,
    ];

    /// `look` says more than `state` to a program that knows it; a word not known here changes nothing.
    fn read(word: &str, look: Option<&str>) -> Self {
        match (word, look) {
            ("needs_you", Some("paused")) => return Self::Paused,
            ("needs_you" | "unreachable", Some("off")) => return Self::Off,
            _ => {}
        }
        match word {
            "idle" => Self::Idle,
            "running" => Self::Running,
            "needs_you" => Self::NeedsYou,
            _ => Self::Unreachable, // not known, so not claimed to be well
        }
    }
}

/// One of the five logos (web/src/lib/logos.ts), by its letter; the mule head where none is said.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Logo {
    A,
    B,
    C,
    D,
    #[default]
    E,
}

impl Logo {
    pub const ALL: [Self; 5] = [Self::A, Self::B, Self::C, Self::D, Self::E];

    fn read(said: Option<&serde_json::Value>) -> Self {
        match said.and_then(serde_json::Value::as_str) {
            Some("a") => Self::A,
            Some("b") => Self::B,
            Some("c") => Self::C,
            Some("d") => Self::D,
            _ => Self::E,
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
    /// The same words in columns, for a panel that draws them so; empty where there are none.
    #[serde(default, deserialize_with = "or_default")]
    pub name: String,
    #[serde(default, deserialize_with = "or_default")]
    pub detail: String,
    #[serde(default, deserialize_with = "or_default")]
    pub said: String,
    /// A panel button (board, cancel or more) or the history submenu.
    #[serde(default, deserialize_with = "or_default")]
    pub role: String,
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
    /// The words for this row once its job ended, in a menu that is still open.
    #[serde(default)]
    pub gone: Option<String>,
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
    /// The node does not answer, whatever the icon makes of it.
    pub gone: bool,
    /// The logo picked in the dashboard's settings.
    pub logo: Logo,
    /// The node answers through the relay, not at home.
    pub relay: bool,
    /// The state in words, for a tooltip and a screen reader.
    pub title: Option<String>,
    /// The number beside the icon, where the desktop draws one; empty for none.
    pub label: String,
    pub menu: Vec<Row>,
    /// What to give `mulebox` when the menu opens, so the failures it lists count as seen; None
    /// when there is nothing to tell.
    pub seen_run: Option<Vec<String>>,
    /// The jobs that run; None when it was not said.
    pub running: Option<Vec<String>>,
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
        struct Job {
            job_id: String,
        }
        #[derive(Deserialize)]
        struct Line {
            state: String,
            #[serde(default)]
            logo: Option<serde_json::Value>,
            #[serde(default)]
            upgrade: Option<serde_json::Value>,
            #[serde(default)]
            look: Option<serde_json::Value>,
            #[serde(default)]
            route: Option<serde_json::Value>,
            #[serde(default)]
            title: Option<String>,
            #[serde(default, deserialize_with = "or_default")]
            label: String,
            #[serde(default, deserialize_with = "or_default")]
            menu: Vec<Row>,
            #[serde(default)]
            seen_run: Option<Vec<String>>,
            #[serde(default)]
            running: Option<Vec<Job>>,
            #[serde(default, deserialize_with = "or_default")]
            old: bool,
            #[serde(default, deserialize_with = "or_default")]
            notices: Vec<Notice>,
        }
        let mut line: Line = serde_json::from_str(line).map_err(|e| e.to_string())?;
        let look = line.look.as_ref().and_then(serde_json::Value::as_str);
        // The feed uses a generic submenu picture for older readers.
        for row in &mut line.menu {
            if row.role == "history" && row.icon.as_deref() == Some("ellipsis") {
                row.icon = Some("history".into());
            }
        }
        let state = State::read(&line.state, look);
        Ok(Self {
            gone: State::read(&line.state, None) == State::Unreachable,
            state: match (state, line.upgrade.and_then(|v| v.as_u64())) {
                (State::Running, Some(part)) => {
                    let last = UPGRADE_STEPS - 1;
                    State::Upgrading(u8::try_from(part).map_or(last, |part| part.min(last)))
                }
                (state, _) => state,
            },
            logo: Logo::read(line.logo.as_ref()),
            relay: line
                .route
                .is_some_and(|route| route["via"].as_str() == Some("relay")),
            title: line.title.filter(|title| !title.is_empty()),
            label: line.label,
            menu: line.menu,
            seen_run: line.seen_run.filter(|args| !args.is_empty()),
            running: line
                .running
                .map(|jobs| jobs.into_iter().map(|job| job.job_id).collect()),
            old: line.old,
            notices: line.notices,
        })
    }

    /// The state in words, or the program's name.
    #[must_use]
    pub fn words(&self) -> &str {
        self.title.as_deref().unwrap_or("mulebox")
    }
}

#[cfg(test)]
mod tests {
    use super::{Logo, Said, State};

    #[test]
    fn a_line_of_the_design_note_is_read() {
        let said = Said::read(
            r#"{"schema": 1, "state": "needs_you", "title": "Needs you: 1 failure", "at": 1798120920, "nodes": [], "menu": [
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
    fn history_gets_its_own_picture() {
        let said = Said::read(r#"{"state":"idle","menu":[{"role":"history","icon":"ellipsis"}]}"#)
            .unwrap();
        assert_eq!(said.menu[0].icon.as_deref(), Some("history"));
    }

    #[test]
    fn an_upgrade_is_the_icons_only_while_it_runs() {
        let state = |line: &str| Said::read(line).unwrap().state;
        let is = |line: &str, state_: State| assert_eq!(state(line), state_, "{line}");
        is(r#"{"state": "running", "upgrade": 3}"#, State::Upgrading(3));
        is(
            r#"{"state": "running", "upgrade": 900}"#,
            State::Upgrading(7),
        );
        is(r#"{"state": "running", "upgrade": null}"#, State::Running);
        is(r#"{"state": "running", "upgrade": "3"}"#, State::Running);
        is(r#"{"state": "needs_you", "upgrade": 3}"#, State::NeedsYou);
    }

    #[test]
    fn a_look_says_more_than_the_state_and_one_not_known_says_nothing() {
        let state = |line: &str| Said::read(line).unwrap().state;
        let is = |line: &str, state_: State| assert_eq!(state(line), state_, "{line}");
        is(r#"{"state": "needs_you", "look": "paused"}"#, State::Paused);
        is(r#"{"state": "needs_you", "look": "off"}"#, State::Off);
        is(r#"{"state": "unreachable", "look": "off"}"#, State::Off);
        is(
            r#"{"state": "unreachable", "look": "paused"}"#,
            State::Unreachable,
        );
        for look in ["\"asleep\"", "null", "3"] {
            let line = format!(r#"{{"state": "needs_you", "look": {look}}}"#);
            is(&line, State::NeedsYou);
        }
        is(r#"{"state": "idle", "look": "off"}"#, State::Idle);
    }

    #[test]
    fn the_way_in_is_the_relay_only_where_the_feed_says_so() {
        let relay = |route: &str| {
            let line = format!(r#"{{"state":"idle","route":{route}}}"#);
            Said::read(&line).unwrap().relay
        };
        assert!(relay(r#"{"via":"relay"}"#));
        for other in [r#"{"via":"lan"}"#, r#"{"via":null}"#, "{}", "null", "3"] {
            assert!(!relay(other), "{other}");
        }
        assert!(!Said::read(r#"{"state":"idle"}"#).unwrap().relay);
    }

    #[test]
    fn a_logo_it_does_not_know_is_the_mule_head() {
        let logo = |said: &str| {
            let line = format!(r#"{{"state":"idle","logo":{said}}}"#);
            Said::read(&line).unwrap().logo
        };
        assert_eq!(logo(r#""b""#), Logo::B);
        assert_eq!([logo("null"), logo(r#""z""#), logo("3")], [Logo::E; 3]);
        assert_eq!(Said::read(r#"{"state":"idle"}"#).unwrap().logo, Logo::E);
    }

    #[test]
    fn what_is_new_or_null_is_no_error() {
        let said = Said::read(r#"{"state": "asleep", "menu": null, "new": {"a": 1}}"#).unwrap();
        assert_eq!((said.state, said.menu.len()), (State::Unreachable, 0));
        assert_eq!(said.label, "");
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
