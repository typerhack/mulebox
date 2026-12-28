//! The icon: `org.kde.StatusNotifierItem`.
//!
//! It has no `Activate`, `ContextMenu` or `SecondaryActivate`, on purpose: with `ItemIsMenu` true
//! that is how each desktop is told that a left click opens the menu too. GNOME's extension looks
//! for `Activate` in what the item says it can do and, where it finds one, waits out a double
//! click first; Plasma before 6.4 calls it whatever `ItemIsMenu` says and opens the menu once told
//! that there is none.

use zbus::ObjectPath;
use zbus::object_server::SignalEmitter;

use super::MENU_PATH;
use crate::icons::{self, Pixmap};
use crate::shown::Shared;

pub const LABEL_GUIDE: &str = "9+";

#[derive(Debug)]
pub struct Item {
    shared: Shared,
    icons: String,
}

impl Item {
    #[must_use]
    pub fn new(shared: Shared, icons: String) -> Self {
        Self { shared, icons }
    }

    fn state_icon(&self) -> &'static str {
        let now = self.shared.now();
        icons::name(now.logo, now.state, now.relay)
    }
}

#[allow(clippy::unused_self)] // a property is asked of the item, also one that never changes
#[zbus::interface(name = "org.kde.StatusNotifierItem")]
impl Item {
    fn provide_xdg_activation_token(&self, token: String) {
        self.shared.token(token);
    }

    #[zbus(property)]
    fn category(&self) -> &'static str {
        "ApplicationStatus"
    }

    #[zbus(property)]
    fn id(&self) -> &'static str {
        "mulebox"
    }

    #[zbus(property)]
    fn title(&self) -> &'static str {
        "mulebox"
    }

    /// Always `Active`: a passive item is hidden by some desktops, and `NeedsAttention` may blink.
    #[zbus(property)]
    fn status(&self) -> &'static str {
        "Active"
    }

    #[zbus(property)]
    fn window_id(&self) -> i32 {
        0
    }

    #[zbus(property)]
    fn icon_theme_path(&self) -> String {
        self.icons.clone()
    }

    #[zbus(property)]
    fn icon_name(&self) -> &'static str {
        if self.icons.is_empty() {
            return "";
        }
        self.state_icon()
    }

    #[zbus(property)]
    fn icon_pixmap(&self) -> Vec<Pixmap> {
        let now = self.shared.now();
        icons::pixmaps(now.logo, now.state, now.relay)
    }

    /// For a screen reader, on the desktops that ask.
    #[zbus(property)]
    fn icon_accessible_desc(&self) -> String {
        format!("mulebox: {}", self.shared.now().words)
    }

    /// The words beside the icon: how many jobs run, when more than one does. Ubuntu's own addition,
    /// which GNOME's extension draws and Plasma does not know.
    #[zbus(property, name = "XAyatanaLabel")]
    fn label(&self) -> String {
        self.shared.now().label.clone()
    }

    /// The widest label, for a desktop that keeps room for it.
    #[zbus(property, name = "XAyatanaLabelGuide")]
    fn label_guide(&self) -> &'static str {
        LABEL_GUIDE
    }

    #[zbus(property)]
    fn overlay_icon_name(&self) -> &'static str {
        ""
    }

    #[zbus(property)]
    fn overlay_icon_pixmap(&self) -> Vec<Pixmap> {
        Vec::new()
    }

    #[zbus(property)]
    fn attention_icon_name(&self) -> &'static str {
        ""
    }

    #[zbus(property)]
    fn attention_icon_pixmap(&self) -> Vec<Pixmap> {
        Vec::new()
    }

    #[zbus(property)]
    fn attention_movie_name(&self) -> &'static str {
        ""
    }

    /// Icon, picture, title and text; the text is the state in words.
    #[zbus(property)]
    fn tool_tip(&self) -> (String, Vec<Pixmap>, String, String) {
        let words = self.shared.now().words.clone();
        (String::new(), Vec::new(), "mulebox".into(), words)
    }

    #[zbus(property)]
    fn item_is_menu(&self) -> bool {
        true
    }

    #[zbus(property)]
    fn menu(&self) -> ObjectPath<'static> {
        ObjectPath::from_static_str_unchecked(MENU_PATH)
    }

    #[zbus(signal)]
    pub async fn new_icon(to: &SignalEmitter<'_>) -> zbus::Result<()>;

    #[zbus(signal)]
    pub async fn new_tool_tip(to: &SignalEmitter<'_>) -> zbus::Result<()>;

    #[zbus(signal, name = "XAyatanaNewLabel")]
    pub async fn new_label(to: &SignalEmitter<'_>, label: &str, guide: &str) -> zbus::Result<()>;
}
