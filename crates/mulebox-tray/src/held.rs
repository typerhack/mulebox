//! The rows of a menu that is open, while the feed goes on. A row stays where it is and what it is, so a
//! click does what was under the pointer; only its words follow, those over a list too, which is known by
//! its button or its picture. A row whose job ended meanwhile says
//! so, greyed. What is new waits for the menu to close. As `held` in `client/tray_mac/view.js`.

use crate::feed::Row;

fn acts(row: &Row) -> bool {
    row.run.is_some() || row.tray.is_some()
}

fn like(a: &Row, b: &Row) -> bool {
    a.run == b.run && a.tray == b.tray
}

fn plain(row: &Row) -> bool {
    row.kind != "separator" && !acts(row) && row.rows.is_empty() && row.role.is_empty()
}

/// The one row of `rows` that does what `row` does.
fn only<'a>(rows: &'a [Row], row: &Row) -> Option<&'a Row> {
    let mut found = rows.iter().filter(|other| like(other, row));
    found.next().filter(|_| found.next().is_none())
}

fn ended(row: &Row, running: Option<&[String]>) -> Option<Row> {
    let words = row.run.as_ref()?;
    let text = row.gone.clone()?;
    if words
        .iter()
        .any(|word| running.is_none_or(|ids| ids.contains(word)))
    {
        return None;
    }
    Some(Row {
        text,
        name: String::new(), // so a panel says `text`
        enabled: false,
        run: None,
        ..row.clone()
    })
}

/// `drawn` is what the menu held when it opened, `next` what a new one would hold, `running` the ids
/// of the jobs that still run.
#[must_use]
pub fn held(drawn: &[Row], next: &[Row], running: Option<&[String]>) -> Vec<Row> {
    let count = |rows: &[Row]| rows.iter().filter(|row| plain(row)).count();
    let same = count(drawn) == count(next);
    let mut facts = next.iter().filter(|row| plain(row));
    drawn
        .iter()
        .map(|row| {
            if !row.rows.is_empty() {
                let now = next.iter().find(|other| {
                    !other.rows.is_empty()
                        && other.role == row.role
                        && (!row.role.is_empty() || other.icon == row.icon)
                });
                let under = now.map_or(&[][..], |now| &now.rows);
                return Row {
                    // Only the running jobs are told: one that waits is in its list or not.
                    rows: held(
                        &row.rows,
                        under,
                        if row.icon.as_deref() == Some("clock") {
                            Some(&[])
                        } else {
                            running
                        },
                    ),
                    ..now.unwrap_or(row).clone()
                };
            }
            let button = |other: &&Row| other.role == row.role && other.rows.is_empty();
            let now = if !row.role.is_empty() {
                next.iter().find(button)
            } else if acts(row) {
                only(drawn, row).and(only(next, row))
            } else if same && plain(row) {
                facts.next()
            } else {
                None
            };
            now.cloned()
                .or_else(|| ended(row, running))
                .unwrap_or_else(|| row.clone())
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::held;
    use crate::feed::Row;

    fn row(text: &str, run: &[&str]) -> Row {
        Row {
            kind: "row".into(),
            text: text.into(),
            enabled: !run.is_empty(),
            run: (!run.is_empty()).then(|| run.iter().map(ToString::to_string).collect()),
            ..Row::default()
        }
    }

    fn cancel(job: &str) -> Row {
        Row {
            gone: Some(format!("{job} ended")),
            ..row(&format!("Cancel {job}"), &["cancel", job, "--bar"])
        }
    }

    fn under(rows: Vec<Row>) -> Row {
        Row {
            enabled: true,
            rows,
            ..row("Cancel a job", &[])
        }
    }

    #[test]
    fn a_job_that_ended_keeps_its_place_greyed_and_no_other_takes_it() {
        let drawn = [
            row("a, 1m left", &["open", "a"]),
            under(vec![cancel("a"), cancel("b")]),
        ];
        let next = [
            row("b, 2m left", &["open", "b"]),
            under(vec![cancel("b"), cancel("c")]),
        ];
        let ids = ["b".to_string(), "c".to_string()];
        let now = held(&drawn, &next, Some(&ids));
        assert_eq!(now[0], drawn[0]); // its page still opens
        let rows = &now[1].rows;
        assert_eq!((rows.len(), rows[0].text.as_str()), (2, "a ended"));
        assert!(!rows[0].enabled && rows[0].run.is_none() && now[1].enabled);
        assert_eq!(rows[1], cancel("b"));
        let none = held(&drawn, &[], Some(&[])); // nothing runs any more: the list stays
        assert!(none[1].rows.iter().all(|row| !row.enabled));
    }

    #[test]
    fn a_job_that_waits_no_more_is_greyed_and_the_words_over_the_list_follow() {
        let wait = |job: &str| Row {
            gone: Some(format!("{job} gone")),
            ..row(job, &["open", job])
        };
        let line = |text: &str, rows: Vec<Row>| Row {
            icon: Some("clock".into()),
            enabled: true,
            rows,
            ..row(text, &[])
        };
        let drawn = [line("2 waiting", vec![wait("a"), wait("b")])];
        let next = [line("1 waiting", vec![wait("b")])];
        let now = held(&drawn, &next, Some(&["a".to_string()])); // it started
        assert_eq!(now[0].text, "1 waiting");
        assert_eq!(now[0].rows[0].text, "a gone");
        assert!(!now[0].rows[0].enabled);
        assert_eq!(now[0].rows[1], wait("b"));
    }

    #[test]
    fn a_job_no_longer_listed_but_running_is_not_said_to_have_ended() {
        let drawn = [under(vec![cancel("a")])];
        assert_eq!(held(&drawn, &[], Some(&["a".to_string()])), drawn);
        assert_eq!(held(&drawn, &[], None), drawn);
    }

    #[test]
    fn a_button_takes_the_words_of_the_same_button_alone() {
        let button = |text: &str, role: &str| Row {
            role: role.into(),
            ..row(text, &[])
        };
        let drawn = [button("Cancel a job: not from here", "cancel")];
        let next = [row("Nothing is running", &[]), button("More", "more")];
        assert_eq!(held(&drawn, &next, None), drawn);
        let next = [button("Cancel a job: only at home", "cancel")];
        assert_eq!(held(&drawn, &next, None), next);
    }

    #[test]
    fn words_follow_where_it_is_plain_whose_they_are() {
        let drawn = [
            row("a, 2m left", &["open", "a"]),
            row("3 waiting", &[]),
            row("and 2 more", &["open"]),
            row("Open the dashboard", &["open"]),
        ];
        let next = [
            row("a, 1m left", &["open", "a"]),
            row("2 waiting", &[]),
            row("Open the dashboard", &["open"]),
        ];
        let now = held(&drawn, &next, None);
        let texts: Vec<_> = now.iter().map(|row| row.text.as_str()).collect();
        assert_eq!(
            texts,
            [
                "a, 1m left",
                "2 waiting",
                "and 2 more",
                "Open the dashboard"
            ]
        );
    }
}
