//! The desktop's side, all on the session bus: the icon (`item`), its menu (`dbusmenu`) and the
//! tray that shows them (`watcher`), notifications (`notify`), and the environment of the login
//! (`login`).

pub mod dbusmenu;
pub mod item;
pub mod login;
pub mod notify;
pub mod watcher;

use zbus::Connection;
use zbus::object_server::InterfaceRef;

use crate::menu::{Change, ROOT};
use crate::shown::{Changes, Shared};
use dbusmenu::DbusMenu;
use item::Item;

/// Where the icon and its menu are.
pub const ITEM_PATH: &str = "/StatusNotifierItem";
pub const MENU_PATH: &str = "/MenuBar";

/// The icon and its menu, served.
pub struct Served {
    item: InterfaceRef<Item>,
    menu: InterfaceRef<DbusMenu>,
    shared: Shared,
}

impl Served {
    /// Puts both on the bus. `icons` is the folder of the drawings, empty when there is none.
    ///
    /// # Errors
    /// The bus is gone.
    pub async fn at(bus: &Connection, shared: &Shared, icons: &str) -> zbus::Result<Self> {
        let server = bus.object_server();
        server
            .at(ITEM_PATH, Item::new(shared.clone(), icons.to_owned()))
            .await?;
        server.at(MENU_PATH, DbusMenu::new(shared.clone())).await?;
        Ok(Self {
            item: server.interface(ITEM_PATH).await?,
            menu: server.interface(MENU_PATH).await?,
            shared: shared.clone(),
        })
    }

    /// Tells the desktop what changed.
    ///
    /// # Errors
    /// The bus is gone.
    pub async fn tell(&self, changes: &Changes) -> zbus::Result<()> {
        let to = self.item.signal_emitter();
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
        let to = self.menu.signal_emitter();
        match &changes.menu {
            Change::Nothing => {}
            Change::Words(ids) => {
                let labels = dbusmenu::labels(&self.shared.now().menu, ids);
                DbusMenu::items_properties_updated(to, labels, Vec::new()).await?;
            }
            Change::Layout(ids) => {
                let (revision, labels) = {
                    let menu = &self.shared.now().menu;
                    (menu.revision, dbusmenu::labels(menu, ids))
                };
                DbusMenu::layout_updated(to, revision, ROOT).await?;
                if !labels.is_empty() {
                    DbusMenu::items_properties_updated(to, labels, Vec::new()).await?;
                }
            }
        }
        Ok(())
    }
}
