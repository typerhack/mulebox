//! The environment of the owner's login. This program may be started before the desktop is up, so
//! what it runs would not know the display to open a browser on; systemd's user manager is told by
//! the desktop, and is asked each time.

use std::collections::BTreeMap;

use zbus::Connection;

/// What a program needs to open a window, and `ssh` to find the owner's agent.
const WANTED: [&str; 7] = [
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "XAUTHORITY",
    "XDG_CURRENT_DESKTOP",
    "XDG_SESSION_TYPE",
    "SSH_AUTH_SOCK",
    "BROWSER",
];

#[zbus::proxy(
    interface = "org.freedesktop.systemd1.Manager",
    default_service = "org.freedesktop.systemd1",
    default_path = "/org/freedesktop/systemd1"
)]
trait Manager {
    #[zbus(property(emits_changed_signal = "false"))]
    fn environment(&self) -> zbus::Result<Vec<String>>;
}

fn wanted(all: &[String]) -> BTreeMap<String, String> {
    all.iter()
        .filter_map(|line| line.split_once('='))
        .filter(|(name, _)| WANTED.contains(name))
        .map(|(name, value)| (name.to_owned(), value.to_owned()))
        .collect()
}

/// The login's own values; empty where there is no systemd to ask.
pub async fn environment(bus: &Connection) -> BTreeMap<String, String> {
    let Ok(manager) = ManagerProxy::new(bus).await else {
        return BTreeMap::new();
    };
    wanted(&manager.environment().await.unwrap_or_default())
}

#[cfg(test)]
mod tests {
    use super::wanted;

    #[test]
    fn only_what_opens_a_window_is_taken() {
        let lines = ["DISPLAY=:1", "PATH=/x", "XAUTHORITY=/run/a=b", "broken"];
        let found = wanted(&lines.map(String::from));
        assert_eq!(found.len(), 2);
        assert_eq!(found["XAUTHORITY"], "/run/a=b");
    }
}
