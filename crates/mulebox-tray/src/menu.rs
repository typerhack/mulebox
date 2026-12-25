//! The menu as dbusmenu wants it: every row with a number of its own.
//!
//! A number is one row's for good and never another's, so a click does what was drawn or nothing: a row
//! that does the same keeps its number wherever it moves, and one that is gone takes its number with
//! it.

use std::collections::BTreeMap;

use crate::feed::Row;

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
    /// The rows themselves are others; of those that stayed, these have new words.
    Layout(Vec<i32>),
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
        let mut before = std::mem::take(&mut self.items);
        let top = std::mem::take(&mut self.top);
        let mut changed = Vec::new();
        self.top = self.place(&top, rows, &mut before, &mut changed);
        self.revision = self.revision.wrapping_add(1);
        Change::Layout(changed)
    }

    /// The numbers for `rows`, where `had` were: the old one for a row that was there already.
    fn place(
        &mut self,
        had: &[i32],
        rows: &[Row],
        before: &mut BTreeMap<i32, Item>,
        changed: &mut Vec<i32>,
    ) -> Vec<i32> {
        rows.iter()
            .map(|row| {
                let find = |alike: fn(&Row, &Row) -> bool| {
                    had.iter()
                        .copied()
                        .find(|id| before.get(id).is_some_and(|item| alike(&item.row, row)))
                };
                let kept = find(|a, b| same_row(a, b) && a.text == b.text).or_else(|| {
                    find(|a, b| same_row(a, b) && (a.run.is_some() || a.tray.is_some()))
                });
                let old = kept.and_then(|id| before.remove(&id));
                if let (Some(id), Some(old)) = (kept, &old)
                    && old.row.text != row.text
                {
                    changed.push(id);
                }
                let id = kept.unwrap_or_else(|| {
                    self.last_id += 1;
                    self.last_id
                });
                let under = old.map_or(Vec::new(), |old| old.children);
                let children = self.place(&under, &row.rows, before, changed);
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
            if item.row.text != row.text {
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
        action_of(&self.items.get(&id)?.row)
    }

    /// Whether `id` was a row that is gone.
    #[must_use]
    pub fn is_gone(&self, id: i32) -> bool {
        id > ROOT && id <= self.last_id && !self.items.contains_key(&id)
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

/// Whether two rows are one but for their words and what is under them.
fn same_row(a: &Row, b: &Row) -> bool {
    a.kind == b.kind
        && a.icon == b.icon
        && a.enabled == b.enabled
        && a.run == b.run
        && a.tray == b.tray
        && a.rows.is_empty() == b.rows.is_empty()
}

/// Whether two menus differ in their words alone.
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
        assert_eq!(menu.replace(&[hide("1m ago")]), Change::Layout(Vec::new()));
        let outer = menu.children(ROOT).unwrap()[0];
        let inner = menu.children(outer).unwrap()[0];
        assert_eq!(menu.replace(&[hide("1m ago")]), Change::Nothing);
        assert_eq!(menu.replace(&[hide("2m ago")]), Change::Words(vec![inner]));
        assert_eq!(menu.item(inner).unwrap().row.text, "2m ago");
        assert_eq!(menu.revision, 1);
    }

    #[test]
    fn a_number_is_one_rows_for_good() {
        let mut menu = Menu::default();
        menu.replace(&[job("j-1", "one"), job("j-2", "two")]);
        let drawn = menu.children(ROOT).unwrap().to_vec();
        assert_eq!(
            menu.replace(&[job("j-2", "two, 1m"), job("j-3", "three")]),
            Change::Layout(vec![drawn[1]])
        );
        assert!(menu.action(drawn[0]).is_none() && menu.is_gone(drawn[0]));
        assert_eq!(opens(&menu, drawn[1]), "j-2");
        let now = menu.children(ROOT).unwrap().to_vec();
        assert_eq!(now[0], drawn[1]);
        assert!(!drawn.contains(&now[1]) && opens(&menu, now[1]) == "j-3");
        menu.replace(&[job("j-1", "one")]); // back again: a number of its own
        assert!(menu.is_gone(drawn[0]) && !menu.is_gone(99) && !menu.is_gone(ROOT));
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
