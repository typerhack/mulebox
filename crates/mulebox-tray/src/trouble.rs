//! A click that did not work, said on top of the menu: a log alone is not seen, and an icon that
//! was to be hidden would just stay.

use crate::feed::{Row, Said};

/// `said` with the command that failed above its rows.
#[must_use]
pub fn over(said: &Said, failed: Option<&str>) -> Said {
    let mut said = said.clone();
    if let Some(command) = failed {
        let row = |kind: &str, icon: Option<&str>, text: String| Row {
            kind: kind.into(),
            icon: icon.map(Into::into),
            text,
            ..Row::default()
        };
        let rows = [
            row("head", None, format!("Did not work: {command}")),
            row(
                "row",
                Some("circle-x"),
                "See why: mulebox tray status".into(),
            ),
            row("separator", None, String::new()),
        ];
        // After the first row, which says the state.
        let at = usize::from(!said.menu.is_empty());
        said.menu.splice(at..at, rows);
    }
    said
}

#[cfg(test)]
mod tests {
    use super::over;
    use crate::feed::Said;

    #[test]
    fn a_failed_hide_is_said_under_the_state_and_goes_with_it() {
        let said = Said::read(r#"{"state":"idle","menu":[{"kind":"head","text":"Idle"}]}"#);
        let said = said.unwrap();
        let told = over(&said, Some("mulebox tray hide"));
        assert_eq!(told.words(), "Idle");
        assert_eq!(told.menu[1].text, "Did not work: mulebox tray hide");
        assert_eq!(over(&said, None), said);
    }
}
