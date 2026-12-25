//! The menu as dbusmenu wants it: every row with a number of its own.
//!
//! A number is one row's for good and never another's, so a click does what was drawn or nothing. Words
//! and pictures change in place. When the rows themselves change, all get new numbers: GNOME's extension
//! moves the rows it knows at once and adds new ones a moment later, so kept numbers end up in the wrong
//! order. The numbers just replaced still do what their rows said, as a click may be on its way.

use std::collections::BTreeMap;

use crate::feed::Row;
use crate::icons;

/// The number dbusmenu gives the menu itself.
pub const ROOT: i32 = 0;

/// What a click does.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Action {
    /// `mulebox` with these arguments.
    Run(Vec<String>),
    /// This program's own: `refresh`, `hide` or `hide-until-login`.
    Own(String),
}

/// What the desktop has to be told after new rows came.
#[derive(Debug, PartialEq, Eq)]
pub enum Change {
    Nothing,
    /// These rows have new words.
    Words(Vec<i32>),
    /// The rows themselves are others, all with new numbers.
    Layout,
}

#[derive(Debug)]
pub struct Item {
    pub row: Row,
    pub children: Vec<i32>,
}

#[derive(Debug, Default)]
pub struct Menu {
    pub revision: u32,
    rows: Vec<Row>,
    top: Vec<i32>,
    items: BTreeMap<i32, Item>,
    /// The rows before the last change of layout.
    replaced: BTreeMap<i32, Item>,
    last_id: i32,
}

impl Menu {
    pub fn replace(&mut self, rows: &[Row]) -> Change {
        if self.rows == rows {
            return Change::Nothing;
        }
        let same = same_shape(&self.rows, rows);
        self.rows = rows.to_vec();
        if same {
            let mut changed = Vec::new();
            let top = self.top.clone();
            self.reword(&top, rows, &mut changed);
            return Change::Words(changed);
        }
        self.replaced = std::mem::take(&mut self.items);
        self.top = self.place(rows);
        self.revision = self.revision.wrapping_add(1);
        Change::Layout
    }

    fn place(&mut self, rows: &[Row]) -> Vec<i32> {
        rows.iter()
            .map(|row| {
                self.last_id += 1;
                let id = self.last_id;
                let children = self.place(&row.rows);
                let row = row.clone();
                self.items.insert(id, Item { row, children });
                id
            })
            .collect()
    }

    fn reword(&mut self, ids: &[i32], rows: &[Row], changed: &mut Vec<i32>) {
        for (id, row) in ids.iter().zip(rows) {
            let Some(item) = self.items.get_mut(id) else {
                continue;
            };
            if looks(&item.row) != looks(row) {
                changed.push(*id);
            }
            item.row = row.clone();
            let children = item.children.clone();
            self.reword(&children, &row.rows, changed);
        }
    }

    /// The rows under `id`; None for a number that is not in the menu.
    #[must_use]
    pub fn children(&self, id: i32) -> Option<&[i32]> {
        if id == ROOT {
            return Some(&self.top);
        }
        self.items.get(&id).map(|item| item.children.as_slice())
    }

    #[must_use]
    pub fn item(&self, id: i32) -> Option<&Item> {
        self.items.get(&id)
    }

    /// Every row's number.
    pub fn ids(&self) -> impl Iterator<Item = i32> + '_ {
        self.items.keys().copied()
    }

    /// The rows as they are drawn.
    #[must_use]
    pub fn rows(&self) -> &[Row] {
        &self.rows
    }

    /// What a click on `id` does.
    #[must_use]
    pub fn action(&self, id: i32) -> Option<Action> {
        let item = self.items.get(&id).or_else(|| self.replaced.get(&id))?;
        action_of(&item.row)
    }

    /// Whether `id` was a row that is gone, for longer than one change, or one whose job ended.
    #[must_use]
    pub fn is_gone(&self, id: i32) -> bool {
        let found = self.items.get(&id).or_else(|| self.replaced.get(&id));
        found.map_or(id > ROOT && id <= self.last_id, |item| {
            item.row.gone.is_some() && item.row.run.is_none()
        })
    }
}

fn action_of(row: &Row) -> Option<Action> {
    if !row.enabled || row.kind != "row" {
        return None;
    }
    if let Some(own) = &row.tray {
        return Some(Action::Own(own.clone()));
    }
    row.run.clone().map(Action::Run)
}

/// What of a row may change in place.
fn looks(row: &Row) -> (&str, Option<&str>, bool) {
    (&row.text, row.icon.as_deref(), row.enabled)
}

/// Whether a row has a picture, and one this program has: a desktop is told of a new picture in place,
/// not of one that is gone.
fn drawn(row: &Row) -> Option<bool> {
    let name = row.icon.as_deref()?;
    Some(icons::row(name).is_some())
}

/// Whether `b` is `a`, a row of a job, greyed as that job ended while the menu was open (held.rs).
fn ended(a: &Row, b: &Row) -> bool {
    !b.enabled && b.run.is_none() && a.gone.as_ref() == Some(&b.text)
}

/// Whether two rows are one but for their words, which picture they have and what is under them.
fn same_row(a: &Row, b: &Row) -> bool {
    a.kind == b.kind
        && drawn(a) == drawn(b)
        && (ended(a, b) || (a.enabled == b.enabled && a.run == b.run))
        && a.tray == b.tray
        && a.rows.is_empty() == b.rows.is_empty()
}

/// Whether two menus differ in their words and pictures alone.
fn same_shape(a: &[Row], b: &[Row]) -> bool {
    a.len() == b.len()
        && a.iter()
            .zip(b)
            .all(|(a, b)| same_row(a, b) && same_shape(&a.rows, &b.rows))
}

#[cfg(test)]
mod tests {
    use super::{Action, Change, Menu, ROOT};
    use crate::feed::Row;

    fn job(id: &str, text: &str) -> Row {
        Row {
            kind: "row".into(),
            text: text.into(),
            enabled: true,
            run: Some(vec!["dashboard".into(), "open".into(), id.into()]),
            ..Row::default()
        }
    }

    fn opens(menu: &Menu, id: i32) -> String {
        match menu.action(id) {
            Some(Action::Run(args)) => args.last().unwrap().clone(),
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn new_words_keep_the_numbers() {
        let mut menu = Menu::default();
        let hide = |text: &str| Row {
            rows: vec![job("j-2", text)],
            ..job("j-1", "outer")
        };
        assert_eq!(menu.replace(&[hide("1m ago")]), Change::Layout);
        let outer = menu.children(ROOT).unwrap()[0];
        let inner = menu.children(outer).unwrap()[0];
        assert_eq!(menu.replace(&[hide("1m ago")]), Change::Nothing);
        assert_eq!(menu.replace(&[hide("2m ago")]), Change::Words(vec![inner]));
        assert_eq!(menu.item(inner).unwrap().row.text, "2m ago");
        assert_eq!(menu.revision, 1);
    }

    #[test]
    fn a_picture_that_moves_on_changes_in_place_and_a_new_one_does_not() {
        let mut menu = Menu::default();
        let ring = |icon: Option<&str>| Row {
            icon: icon.map(Into::into),
            ..job("j-1", "one")
        };
        menu.replace(&[ring(Some("ring-1"))]);
        let id = menu.children(ROOT).unwrap()[0];
        assert_eq!(
            menu.replace(&[ring(Some("ring-2"))]),
            Change::Words(vec![id])
        );
        assert_eq!(menu.replace(&[ring(None)]), Change::Layout);
        menu.replace(&[ring(Some("ring-1"))]);
        let unknown = menu.replace(&[ring(Some("sparkles"))]);
        assert_eq!(unknown, Change::Layout);
    }

    #[test]
    fn a_number_is_one_rows_for_good() {
        let mut menu = Menu::default();
        menu.replace(&[job("j-1", "one"), job("j-2", "two")]);
        let drawn = menu.children(ROOT).unwrap().to_vec();
        let two = [job("j-2", "two"), job("j-3", "three")];
        assert_eq!(menu.replace(&two), Change::Layout);
        let now = menu.children(ROOT).unwrap().to_vec();
        assert!(now.iter().all(|id| !drawn.contains(id))); // GNOME would draw kept ones out of order
        assert_eq!(opens(&menu, now[0]), "j-2");
        assert_eq!(opens(&menu, now[1]), "j-3");
        // A click on its way as the rows changed does what was under the pointer, and no later one.
        assert_eq!(opens(&menu, drawn[0]), "j-1");
        assert!(menu.item(drawn[0]).is_none() && !menu.is_gone(drawn[0]));
        menu.replace(&[job("j-1", "one")]);
        assert!(menu.action(drawn[0]).is_none() && menu.is_gone(drawn[0]));
        assert!(!menu.is_gone(99) && !menu.is_gone(ROOT));
    }

    #[test]
    fn a_job_that_ended_turns_grey_in_place() {
        let mut menu = Menu::default();
        let cancel = Row {
            gone: Some("one ended".into()),
            ..job("j-1", "Cancel one")
        };
        menu.replace(std::slice::from_ref(&cancel));
        let id = menu.children(ROOT).unwrap()[0];
        let grey = Row {
            text: "one ended".into(),
            enabled: false,
            run: None,
            ..cancel
        };
        assert_eq!(menu.replace(&[grey]), Change::Words(vec![id]));
        assert!(menu.action(id).is_none() && menu.is_gone(id));
    }

    #[test]
    fn a_greyed_row_a_head_and_an_unknown_kind_do_nothing() {
        let mut menu = Menu::default();
        let greyed = Row {
            enabled: false,
            ..job("j-1", "one")
        };
        let of = |kind: &str| Row {
            kind: kind.into(),
            ..job("j-1", "one")
        };
        menu.replace(&[greyed, of("head"), of("meter")]);
        assert!(menu.ids().all(|id| menu.action(id).is_none()));
        assert_eq!(menu.action(99), None);
    }
}
