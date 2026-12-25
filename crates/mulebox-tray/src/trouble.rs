//! A click that did not work, said on top of the menu: a log alone is not seen, and an icon that
//! was to be hidden would just stay.

use crate::feed::{Row, Said};

/// In place of a command: the row clicked was gone, so nothing was run.
pub const STALE: &str = "that row had changed, so nothing was done";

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
        let mut rows = vec![
            row("row", None, format!("Did not work: {command}")),
            row(
                "row",
                Some("circle-x"),
                "See why: mulebox tray status".into(),
            ),
            row("separator", None, String::new()),
        ];
        if command == STALE {
            rows.remove(1); // nothing ran, so there is nothing to see in the log
        }
        said.menu.splice(0..0, rows);
    }
    said
}

#[cfg(test)]
mod tests {
    use super::over;
    use crate::feed::Said;

    #[test]
    fn a_failed_hide_is_said_on_top_and_goes_with_it() {
        let said = Said::read(r#"{"state":"idle","title":"Idle","menu":[{"text":"More"}]}"#);
        let said = said.unwrap();
        let told = over(&said, Some("mulebox tray hide"));
        assert_eq!(told.words(), "Idle");
        assert_eq!(told.menu[0].text, "Did not work: mulebox tray hide");
        assert_eq!(over(&said, None), said);
        let stale = over(&said, Some(super::STALE)).menu;
        assert_eq!((stale.len(), stale[1].kind.as_str()), (3, "separator"));
    }
}
