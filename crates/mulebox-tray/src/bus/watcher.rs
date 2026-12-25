//! The desktop's tray: `org.kde.StatusNotifierWatcher`, which keeps the list of icons, and the
//! host that draws them. Neither need be there: a plain GNOME has none until the owner turns the
//! `AppIndicator` extension on, and a panel may crash and come back.

use futures_util::StreamExt as _;
use futures_util::stream::select_all;
use zbus::Connection;
use zbus::fdo::DBusProxy;
use zbus::names::BusName;

use super::panel::{self, PANEL};

const NAME: &str = "org.kde.StatusNotifierWatcher";

#[zbus::proxy(
    interface = "org.kde.StatusNotifierWatcher",
    default_service = "org.kde.StatusNotifierWatcher",
    default_path = "/StatusNotifierWatcher"
)]
trait StatusNotifierWatcher {
    async fn register_status_notifier_item(&self, service: &str) -> zbus::Result<()>;

    #[zbus(property(emits_changed_signal = "false"))]
    fn is_status_notifier_host_registered(&self) -> zbus::Result<bool>;

    #[zbus(signal)]
    fn status_notifier_host_registered(&self) -> zbus::Result<()>;

    #[zbus(signal)]
    fn status_notifier_host_unregistered(&self) -> zbus::Result<()>;
}

/// What the desktop has now.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Tray {
    /// The bus name of the one keeping the list; a new one has to be told of the icon again.
    pub watcher: Option<String>,
    /// Something draws the icons.
    pub host: bool,
    /// mulebox's own panel is in the bar, in place of an icon in the tray.
    pub panel: bool,
}

impl Tray {
    /// Whether anything shows mulebox now.
    #[must_use]
    pub fn shows(&self) -> bool {
        self.host || self.panel
    }
}

/// Asks once.
///
/// # Errors
/// The bus is gone.
pub async fn look(bus: &Connection) -> zbus::Result<Tray> {
    let names = DBusProxy::new(bus).await?;
    let panel = panel::is_there(bus).await?;
    let name = BusName::try_from(NAME)?;
    let Ok(owner) = names.get_name_owner(name).await else {
        return Ok(Tray {
            panel,
            ..Tray::default()
        });
    };
    let watcher = StatusNotifierWatcherProxy::new(bus).await?;
    // One that does not say is taken at its presence.
    let host = watcher
        .is_status_notifier_host_registered()
        .await
        .unwrap_or(true);
    Ok(Tray {
        watcher: Some(owner.to_string()),
        host,
        panel,
    })
}

/// Tells the tray of the icon served on this connection.
///
/// # Errors
/// The tray did not take it, or went away.
pub async fn register(bus: &Connection, service: &str) -> zbus::Result<()> {
    let watcher = StatusNotifierWatcherProxy::new(bus).await?;
    watcher.register_status_notifier_item(service).await
}

/// Calls `changed` each time a tray or the panel comes or goes; returns when the bus is gone.
///
/// # Errors
/// The bus is gone already.
pub async fn follow(bus: Connection, changed: impl Fn()) -> zbus::Result<()> {
    let names = DBusProxy::new(&bus).await?;
    let watcher = StatusNotifierWatcherProxy::new(&bus).await?;
    let owner = names
        .receive_name_owner_changed_with_args(&[(0, NAME)])
        .await?;
    let panel = names
        .receive_name_owner_changed_with_args(&[(0, PANEL)])
        .await?;
    let host_came = watcher.receive_status_notifier_host_registered().await?;
    let host_went = watcher.receive_status_notifier_host_unregistered().await?;
    let mut all = select_all([
        owner.map(|_| ()).boxed(),
        panel.map(|_| ()).boxed(),
        host_came.map(|_| ()).boxed(),
        host_went.map(|_| ()).boxed(),
    ]);
    changed(); // what came before the four were followed
    while all.next().await.is_some() {
        changed();
    }
    Ok(())
}
