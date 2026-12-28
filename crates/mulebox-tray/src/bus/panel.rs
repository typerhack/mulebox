//! For mulebox's own panel on GNOME (gnome/, an extension of the Shell, which can draw what a tray's
//! menu cannot): what to show as one JSON text, and what the owner did in it. The panel says it is
//! there by owning the bus name `PANEL`; while it does, the tray gets no icon (app.rs).

use serde_json::{Value, json};
use zbus::Connection;
use zbus::fdo::DBusProxy;
use zbus::names::BusName;
use zbus::object_server::SignalEmitter;

use crate::icons;
use crate::menu::{Menu, ROOT};
use crate::shown::{Shared, Shown};

/// Owned by the panel while it is in the bar.
pub const PANEL: &str = "io.github.typerhack.mulebox.Panel";
pub const PANEL_PATH: &str = "/io/github/typerhack/mulebox/Panel";

/// Whether the panel is there.
///
/// # Errors
/// The bus is gone.
pub async fn is_there(bus: &Connection) -> zbus::Result<bool> {
    let names = DBusProxy::new(bus).await?;
    Ok(names.name_has_owner(BusName::try_from(PANEL)?).await?)
}

/// The rows under `id`. One of a kind this program does not know is a plain greyed row.
fn rows(menu: &Menu, id: i32) -> Vec<Value> {
    let ids = menu.children(id).unwrap_or_default();
    let items = ids.iter().filter_map(|id| Some((*id, menu.item(*id)?)));
    items
        .map(|(id, item)| {
            let row = &item.row;
            let icon = row
                .icon
                .as_deref()
                .filter(|name| icons::row(name).is_some());
            let known = row.kind == "row" && (row.icon.is_none() || icon.is_some());
            json!({
                "id": id, "separator": row.kind == "separator", "icon": icon, "text": row.text,
                "name": row.name, "detail": row.detail, "said": row.said, "role": row.role,
                "enabled": row.enabled && known, "rows": rows(menu, id),
            })
        })
        .collect()
}

fn shown(now: &Shown, icons: &str) -> String {
    json!({
        "icon": icons::name(now.logo, now.state, now.relay), "icons": icons, "words": now.words,
        "label": now.label, "rows": rows(&now.menu, ROOT),
    })
    .to_string()
}

#[derive(Debug)]
pub struct Panel {
    shared: Shared,
    icons: String,
}

impl Panel {
    #[must_use]
    pub fn new(shared: Shared, icons: String) -> Self {
        Self { shared, icons }
    }
}

#[zbus::interface(name = "io.github.typerhack.mulebox.Panel1")]
impl Panel {
    /// What to draw now: the icon's name, the folder of the drawings, and the rows by number.
    fn show(&self) -> String {
        shown(&self.shared.now(), &self.icons)
    }

    /// A click on row `id`, with the token that lets what it opens come to the front, or "".
    fn click(&self, id: i32, token: String) {
        if !token.is_empty() {
            self.shared.token(token);
        }
        let _ = self.shared.clicked(id);
    }

    /// The panel opened: its rows keep their places until it closes.
    fn opened(&self) {
        self.shared.opened(true);
    }

    fn closed(&self) {
        self.shared.closed();
    }

    /// There is something new to draw.
    #[zbus(signal)]
    pub async fn changed(to: &SignalEmitter<'_>) -> zbus::Result<()>;
}
