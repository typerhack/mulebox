//! The menu as dbusmenu wants it: every row with a number of its own.
//!
//! A number never changes what it does. A row keeps its number while only its words change ("3m
//! ago"), so an open menu is updated in place; when anything else changes the rows get new
//! numbers, and the old ones still do what they did for a while, as a click may be on its way.

use std::collections::{BTreeMap, VecDeque};

use crate::feed::Row;

/// The number dbusmenu gives the menu itself.
pub const ROOT: i32 = 0;
const OLDER_KEPT: usize = 3;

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
    /// The rows themselves are others.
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
    older: VecDeque<BTreeMap<i32, Action>>,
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
        let actions = self
            .items
            .iter()
            .filter_map(|(id, item)| Some((*id, action_of(&item.row)?)))
            .collect();
        self.older.push_front(actions);
        self.older.truncate(OLDER_KEPT);
        self.items.clear();
        self.top = self.add(rows);
        self.revision = self.revision.wrapping_add(1);
        Change::Layout
    }

    fn add(&mut self, rows: &[Row]) -> Vec<i32> {
        rows.iter()
            .map(|row| {
                self.last_id += 1;
                let id = self.last_id;
                let children = self.add(&row.rows);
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

    /// What a click on `id` does, also when the menu has changed since it was drawn.
    #[must_use]
    pub fn action(&self, id: i32) -> Option<Action> {
        match self.items.get(&id) {
            Some(item) => action_of(&item.row),
            None => self.older.iter().find_map(|old| old.get(&id).cloned()),
        }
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

/// Whether two menus differ in their words alone.
fn same_shape(a: &[Row], b: &[Row]) -> bool {
    a.len() == b.len()
        && a.iter().zip(b).all(|(a, b)| {
            a.kind == b.kind
                && a.icon == b.icon
                && a.enabled == b.enabled
                && a.run == b.run
                && a.tray == b.tray
                && same_shape(&a.rows, &b.rows)
        })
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
    fn a_click_does_what_the_row_said_when_it_was_drawn() {
        let mut menu = Menu::default();
        menu.replace(&[job("j-1", "one"), job("j-2", "two")]);
        let drawn = menu.children(ROOT).unwrap().to_vec();
        assert_eq!(
            menu.replace(&[job("j-2", "two"), job("j-3", "three")]),
            Change::Layout
        );
        assert_eq!(opens(&menu, drawn[0]), "j-1");
        assert_eq!(opens(&menu, drawn[1]), "j-2");
        let now = menu.children(ROOT).unwrap().to_vec();
        assert!(now.iter().all(|id| !drawn.contains(id)));
        assert_eq!(opens(&menu, now[1]), "j-3");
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
