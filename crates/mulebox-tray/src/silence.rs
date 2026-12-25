//! What is shown when the feed itself says nothing (it does not start, ends, or hangs): the
//! unreachable icon, with the last rows kept and greyed. The CLI words every other case, the node
//! not answering included.

use crate::feed::{Row, Said, State};

fn row(kind: &str, icon: Option<&str>, text: &str) -> Row {
    Row {
        kind: kind.into(),
        icon: icon.map(Into::into),
        text: text.into(),
        ..Row::default()
    }
}

fn own(icon: &str, text: &str, tray: &str) -> Row {
    Row {
        enabled: true,
        tray: Some(tray.into()),
        ..row("row", Some(icon), text)
    }
}

fn has_own(rows: &[Row]) -> bool {
    rows.iter()
        .any(|row| row.tray.is_some() || has_own(&row.rows))
}

/// A row as old: greyed, unless it, or one under it, is this program's own action.
fn old(row: &Row) -> Row {
    let rows: Vec<Row> = row.rows.iter().map(old).collect();
    Row {
        enabled: row.enabled && (row.tray.is_some() || has_own(&rows)),
        run: None,
        rows,
        ..row.clone()
    }
}

/// The menu when nothing was heard for a while, from the last one heard, if any.
#[must_use]
pub fn said(last: Option<&Said>) -> Said {
    let mut menu = vec![
        row("head", None, "mulebox on this machine does not answer"),
        row("row", Some("unplug"), "See why: mulebox tray status"),
        row("separator", None, ""),
    ];
    match last {
        Some(last) if !last.menu.is_empty() => {
            menu.push(row("head", None, "The last it said"));
            menu.extend(last.menu.iter().map(old));
        }
        _ => {}
    }
    if !has_own(&menu) {
        let hide = Row {
            enabled: true,
            rows: vec![
                own("eye-off", "Until I log in again", "hide-until-login"),
                own("eye-off", "For good", "hide"),
                row("row", None, "Bring it back: mulebox tray show"),
            ],
            ..row("row", Some("eye-off"), "Hide the icon")
        };
        menu.extend([own("rotate-cw", "Try again now", "refresh"), hide]);
    }
    Said {
        state: State::Unreachable,
        menu,
        seen_run: None,
        old: false,
        notices: Vec::new(),
    }
}

#[cfg(test)]
mod tests {
    use super::said;
    use crate::feed::{Said, State};

    #[test]
    fn with_nothing_ever_heard_it_can_still_be_tried_again_and_hidden() {
        let said = said(None);
        assert_eq!(said.state, State::Unreachable);
        let last = said.menu.last().unwrap();
        assert_eq!(last.rows[1].tray.as_deref(), Some("hide"));
        assert!(
            said.menu
                .iter()
                .any(|r| r.tray.as_deref() == Some("refresh"))
        );
    }

    #[test]
    fn old_rows_are_greyed_and_only_the_trays_own_still_work() {
        let last = Said::read(
            r#"{"state":"running","menu":[
                {"kind":"row","text":"example-app check","enabled":true,"run":["dashboard","open"]},
                {"kind":"row","text":"Pause a node","enabled":true,"rows":[
                    {"kind":"row","text":"build-1","enabled":true,"run":["machine","pause"]}]},
                {"kind":"row","text":"Refresh","enabled":true,"tray":"refresh"},
                {"kind":"row","text":"Hide the icon","enabled":true,"rows":[
                    {"kind":"row","text":"For good","enabled":true,"tray":"hide"}]}]}"#,
        )
        .unwrap();
        let menu = said(Some(&last)).menu;
        let find = |text: &str| menu.iter().find(|r| r.text == text).unwrap();
        assert!(!find("example-app check").enabled && find("example-app check").run.is_none());
        assert!(!find("Pause a node").enabled && !find("Pause a node").rows[0].enabled);
        assert!(find("Refresh").enabled);
        assert!(find("Hide the icon").enabled && find("Hide the icon").rows[0].enabled);
        assert_eq!(
            menu.iter()
                .filter(|r| r.tray.as_deref() == Some("refresh"))
                .count(),
            1
        );
    }
}
