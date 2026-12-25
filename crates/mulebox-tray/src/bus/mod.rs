//! The desktop's side, all on the session bus: the icon (`item`), its menu (`dbusmenu`) and the
//! tray that shows them (`watcher`), mulebox's own panel in their place (`panel`), notifications (`notify`), and the environment of the login
//! (`login`).

pub mod dbusmenu;
pub mod item;
pub mod login;
pub mod notify;
pub mod panel;
pub mod watcher;

use zbus::Connection;
use zbus::object_server::InterfaceRef;

use crate::menu::{Change, ROOT};
use crate::shown::{Changes, Shared};
use dbusmenu::DbusMenu;
use item::Item;
use panel::{PANEL_PATH, Panel};

/// Where the icon and its menu are.
pub const ITEM_PATH: &str = "/StatusNotifierItem";
pub const MENU_PATH: &str = "/MenuBar";

/// The tray's icon and its menu, on a connection of their own: Ubuntu's extension also finds an icon
/// nobody told it of, by looking through the bus, and only the connection's end takes that away.
struct Icon {
    bus: Connection,
    item: InterfaceRef<Item>,
    menu: InterfaceRef<DbusMenu>,
}

/// What the desktop can ask for: the panel's side always, the icon only while the tray is to have it.
pub struct Served {
    panel: InterfaceRef<Panel>,
    icon: Option<Icon>,
    shared: Shared,
    icons: String,
}

impl Served {
    /// `icons` is the folder of the drawings, empty when there is none.
    ///
    /// # Errors
    /// The bus is gone.
    pub async fn at(bus: &Connection, shared: &Shared, icons: &str) -> zbus::Result<Self> {
        let server = bus.object_server();
        let panel = Panel::new(shared.clone(), icons.to_owned());
        server.at(PANEL_PATH, panel).await?;
        Ok(Self {
            panel: server.interface(PANEL_PATH).await?,
            icon: None,
            shared: shared.clone(),
            icons: icons.to_owned(),
        })
    }

    /// The connection the icon is on, while it is anywhere.
    #[must_use]
    pub fn icon(&self) -> Option<&Connection> {
        self.icon.as_ref().map(|icon| &icon.bus)
    }

    /// Puts the icon and its menu on `bus`, which is theirs from now on.
    ///
    /// # Errors
    /// The bus is gone.
    pub async fn put_icon(&mut self, bus: Connection) -> zbus::Result<()> {
        let server = bus.object_server();
        let (shared, icons) = (self.shared.clone(), self.icons.clone());
        server.at(MENU_PATH, DbusMenu::new(shared.clone())).await?;
        server.at(ITEM_PATH, Item::new(shared, icons)).await?;
        let item = server.interface(ITEM_PATH).await?;
        let menu = server.interface(MENU_PATH).await?;
        self.icon = Some(Icon { bus, item, menu });
        Ok(())
    }

    /// Takes the icon away from whatever tray shows it.
    pub async fn take_icon(&mut self) {
        if let Some(icon) = self.icon.take() {
            let _ = icon.bus.close().await; // gone either way
        }
    }

    /// Tells the desktop what changed.
    ///
    /// # Errors
    /// The bus is gone.
    pub async fn tell(&self, changes: &Changes) -> zbus::Result<()> {
        if changes.any() {
            Panel::changed(self.panel.signal_emitter()).await?;
        }
        let Some(icon) = &self.icon else {
            return Ok(());
        };
        let to = icon.item.signal_emitter();
        if changes.icon {
            Item::new_icon(to).await?;
        }
        if changes.label {
            let label = self.shared.now().label.clone();
            Item::new_label(to, &label, item::LABEL_GUIDE).await?;
        }
        if changes.words {
            Item::new_tool_tip(to).await?;
        }
        let to = icon.menu.signal_emitter();
        match &changes.menu {
            Change::Nothing => {}
            Change::Words(ids) => {
                let labels = dbusmenu::labels(&self.shared.now().menu, ids);
                DbusMenu::items_properties_updated(to, labels, Vec::new()).await?;
            }
            Change::Layout => {
                let revision = self.shared.now().menu.revision;
                DbusMenu::layout_updated(to, revision, ROOT).await?;
            }
        }
        Ok(())
    }
}
