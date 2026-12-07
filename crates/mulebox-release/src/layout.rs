//! Where the upgrader reads and writes. [`Layout::system`] is the real one; tests pass their own.

use std::path::PathBuf;

pub struct Layout {
    /// Root's: one folder per installed version, `state.json` and the lock.
    pub lib: PathBuf,
    /// The link the service runs, switched in one rename.
    pub link: PathBuf,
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
            lib: "/usr/local/lib/mulebox-gateway".into(),
            link: "/usr/local/bin/mulebox-gateway".into(),
            upgrader: "/usr/local/sbin/mulebox-gateway-upgrade".into(),
            conf: "/etc/mulebox/gateway-upgrade.conf".into(),
            sudoers: "/etc/sudoers.d/mulebox-gateway-upgrade".into(),
        }
    }
}
