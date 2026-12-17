//! Where the upgrader reads and writes. [`Layout::system`] is the real one; tests pass their own.

use std::path::PathBuf;

/// One program the upgrader keeps up to date: the gateway, or the slices service (M16.14).
pub struct Program {
    /// Its name, in the manifest and in the upgrade folder.
    pub name: &'static str,
    /// Root's: one folder per installed version, its `state.json` and its lock.
    pub lib: PathBuf,
    /// The link its service runs, switched in one rename. Installed when it exists.
    pub link: PathBuf,
    /// Its systemd unit, restarted and watched after a switch.
    pub unit: &'static str,
}

impl Program {
    /// Whether it is on this node: its link (or a binary installed by hand at that path) exists.
    #[must_use]
    pub fn installed(&self) -> bool {
        std::fs::symlink_metadata(&self.link).is_ok()
    }
}

pub struct Layout {
    pub gateway: Program,
    pub slices: Program,
    /// The upgrader itself, upgraded from the same manifest.
    pub upgrader: PathBuf,
    /// Its settings: the node user's upgrade folder.
    pub conf: PathBuf,
    /// The one sudoers rule.
    pub sudoers: PathBuf,
}

impl Layout {
    #[must_use]
    pub fn system() -> Self {
        Self {
            gateway: Program {
                name: "mulebox-gateway",
                lib: "/usr/local/lib/mulebox-gateway".into(),
                link: "/usr/local/bin/mulebox-gateway".into(),
                unit: "mulebox-gateway.service",
            },
            slices: Program {
                name: "mulebox-slices",
                lib: "/usr/local/lib/mulebox-slices".into(),
                link: "/usr/local/sbin/mulebox-slices".into(),
                unit: "mulebox-slices.service",
            },
            upgrader: "/usr/local/sbin/mulebox-gateway-upgrade".into(),
            conf: "/etc/mulebox/gateway-upgrade.conf".into(),
            sudoers: "/etc/sudoers.d/mulebox-gateway-upgrade".into(),
        }
    }

    /// The programs in the order they are upgraded: the gateway first, as before slices.
    #[must_use]
    pub fn programs(&self) -> [&Program; 2] {
        [&self.gateway, &self.slices]
    }
}
