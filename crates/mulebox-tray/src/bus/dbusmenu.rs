//! The menu: `com.canonical.dbusmenu`, version 3. The desktop asks for the rows and draws them.
#![allow(clippy::used_underscore_binding)] // zbus reads the arguments nothing here needs

use std::collections::HashMap;

use zbus::fdo;
use zbus::object_server::SignalEmitter;
use zbus::{Structure, Variant};

use crate::feed::Row;
use crate::icons;
use crate::menu::{Item, Menu, ROOT};
use crate::shown::Shared;

type Properties = HashMap<String, Variant<'static>>;
type Layout = (i32, Properties, Vec<Variant<'static>>);

#[derive(Debug)]
pub struct DbusMenu {
    shared: Shared,
}

impl DbusMenu {
    #[must_use]
    pub fn new(shared: Shared) -> Self {
        Self { shared }
    }

    /// Whether there is a row `id`; what happened to it is passed on.
    fn happened(&self, id: i32, event: &str) -> bool {
        match event {
            "opened" if id == ROOT => {
                self.shared.opened(false);
                true
            }
            "closed" if id == ROOT => {
                self.shared.closed();
                true
            }
            "clicked" => self.shared.clicked(id),
            _ => self.shared.now().menu.children(id).is_some(),
        }
    }

    /// Not yet an opening: Ubuntu's extension asks this once as it finds the icon, with nobody there.
    /// Each desktop sends the event `opened` when the menu does open.
    fn about_to(&self, id: i32) -> bool {
        self.happened(id, "shown")
    }
}

/// A row's words with `_` doubled, as a single one marks the next letter as a shortcut.
fn label(row: &Row) -> Variant<'static> {
    Variant::from(row.text.replace('_', "__"))
}

/// A row's picture; None for no picture, or one this program does not know.
fn picture(row: &Row) -> Option<Variant<'static>> {
    let png = icons::row(row.icon.as_deref()?)?;
    Some(Variant::from(png.to_vec()))
}

/// A row of a kind or with a picture this program does not know can only be read.
fn enabled(row: &Row) -> bool {
    row.enabled && row.kind == "row" && (row.icon.is_none() || picture(row).is_some())
}

/// A row as dbusmenu's properties. What is as dbusmenu takes it to be is left out. A kind or an
/// icon this program does not know is a plain greyed row.
fn properties(item: &Item) -> Properties {
    let row = &item.row;
    let mut out = Properties::new();
    if row.kind == "separator" {
        out.insert("type".into(), "separator".into());
        return out;
    }
    out.insert("label".into(), label(row));
    if let Some(png) = picture(row) {
        out.insert("icon-data".into(), png);
    }
    if !enabled(row) {
        out.insert("enabled".into(), false.into());
    }
    if !item.children.is_empty() {
        out.insert("children-display".into(), "submenu".into());
    }
    out
}

fn asked_for(mut all: Properties, names: &[String]) -> Properties {
    if !names.is_empty() {
        all.retain(|name, _| names.contains(name));
    }
    all
}

/// `id` and what is under it, `depth` levels down (all of them when negative).
fn layout(menu: &Menu, id: i32, depth: i32, names: &[String]) -> Option<Layout> {
    let children = menu.children(id)?;
    let own = match menu.item(id) {
        Some(item) => properties(item),
        None => Properties::from([("children-display".into(), "submenu".into())]),
    };
    let under = if depth == 0 { &[] } else { children };
    let under = under
        .iter()
        .filter_map(|child| layout(menu, *child, depth.max(0) - 1, names))
        .map(as_variant)
        .collect();
    Some((id, asked_for(own, names), under))
}

fn as_variant((id, properties, children): Layout) -> Variant<'static> {
    let fields = Structure::builder()
        .add_field(id)
        .add_field(properties)
        .add_field(children)
        .build();
    Variant::from(fields.expect("three fields"))
}

/// The new words and pictures of the rows `ids`, for `ItemsPropertiesUpdated`.
#[must_use]
pub fn labels(menu: &Menu, ids: &[i32]) -> Vec<(i32, Properties)> {
    ids.iter()
        .filter_map(|id| Some((*id, &menu.item(*id)?.row)))
        .map(|(id, row)| {
            let picture = picture(row).map(|png| ("icon-data".into(), png));
            let words = [
                ("label".into(), label(row)),
                ("enabled".into(), enabled(row).into()),
            ];
            (id, picture.into_iter().chain(words).collect())
        })
        .collect()
}

fn no_row(id: i32) -> fdo::Error {
    fdo::Error::InvalidArgs(format!("the menu has no row {id}"))
}

#[allow(clippy::needless_pass_by_value, clippy::unused_self)] // as the bus hands them over
#[zbus::interface(name = "com.canonical.dbusmenu")]
impl DbusMenu {
    fn get_layout(
        &self,
        parent_id: i32,
        recursion_depth: i32,
        property_names: Vec<String>,
    ) -> fdo::Result<(u32, Layout)> {
        let now = self.shared.now();
        let found = layout(&now.menu, parent_id, recursion_depth, &property_names);
        Ok((now.menu.revision, found.ok_or_else(|| no_row(parent_id))?))
    }

    fn get_group_properties(
        &self,
        ids: Vec<i32>,
        property_names: Vec<String>,
    ) -> Vec<(i32, Properties)> {
        let now = self.shared.now();
        let ids = if ids.is_empty() {
            now.menu.ids().collect()
        } else {
            ids
        };
        ids.into_iter()
            .filter_map(|id| Some((id, properties(now.menu.item(id)?))))
            .map(|(id, all)| (id, asked_for(all, &property_names)))
            .collect()
    }

    fn get_property(&self, id: i32, name: &str) -> fdo::Result<Variant<'static>> {
        let now = self.shared.now();
        let item = now.menu.item(id).ok_or_else(|| no_row(id))?;
        properties(item)
            .remove(name)
            .ok_or_else(|| fdo::Error::InvalidArgs(format!("row {id} has no {name} set")))
    }

    fn event(
        &self,
        id: i32,
        event_id: &str,
        _data: Variant<'_>,
        _timestamp: u32,
    ) -> fdo::Result<()> {
        if self.happened(id, event_id) {
            return Ok(());
        }
        Err(no_row(id))
    }

    fn event_group(&self, events: Vec<(i32, String, Variant<'_>, u32)>) -> Vec<i32> {
        events
            .into_iter()
            .filter(|(id, event, _, _)| !self.happened(*id, event))
            .map(|(id, ..)| id)
            .collect()
    }

    /// Never "wait for new rows": a change is told by a signal, as every desktop understands.
    fn about_to_show(&self, id: i32) -> fdo::Result<bool> {
        if self.about_to(id) {
            return Ok(false);
        }
        Err(no_row(id))
    }

    fn about_to_show_group(&self, ids: Vec<i32>) -> (Vec<i32>, Vec<i32>) {
        let unknown = ids.into_iter().filter(|id| !self.about_to(*id)).collect();
        (Vec::new(), unknown)
    }

    #[zbus(property)]
    fn version(&self) -> u32 {
        3
    }

    #[zbus(property)]
    fn text_direction(&self) -> &'static str {
        "ltr"
    }

    #[zbus(property)]
    fn status(&self) -> &'static str {
        "normal"
    }

    #[zbus(property)]
    fn icon_theme_path(&self) -> Vec<String> {
        Vec::new()
    }

    #[zbus(signal)]
    pub async fn items_properties_updated(
        to: &SignalEmitter<'_>,
        updated: Vec<(i32, Properties)>,
        removed: Vec<(i32, Vec<String>)>,
    ) -> zbus::Result<()>;

    #[zbus(signal)]
    pub async fn layout_updated(
        to: &SignalEmitter<'_>,
        revision: u32,
        parent: i32,
    ) -> zbus::Result<()>;
}
