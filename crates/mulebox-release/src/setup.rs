//! `mulebox-gateway-upgrade --setup <user>`, run once by the owner with sudo: the settings (the
//! user's upgrade folder) and the one sudoers rule that lets that user run the upgrader with no
//! argument and no password. The rule is checked with `visudo -c` before it is put in place, so a
//! mistake never locks sudo out.

use std::path::{Path, PathBuf};
use std::process::Command;

use crate::files;
use crate::layout::Layout;

/// The user's upgrade folder, under their home.
pub const STAGING: &str = ".mulebox/upgrade";

/// # Errors
/// Not a user of this machine, or the files not written (not root).
pub fn run(layout: &Layout, user: &str, passwd: &Path, visudo: &Path) -> Result<PathBuf, String> {
    let plain = !user.is_empty()
        && user.len() <= 32
        && user
            .bytes()
            .next()
            .is_some_and(|b| b.is_ascii_lowercase() || b == b'_')
        && user
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"_-".contains(&b));
    if !plain {
        return Err(format!("{user:?} is not a user name"));
    }
    let home = home_of(user, passwd)?;
    let staging = home.join(STAGING);
    let conf = format!("user={user}\nstaging={}\n", staging.display());
    if let Some(dir) = layout.conf.parent() {
        files::root_folder(dir)?;
    }
    files::write_whole(&layout.conf, conf.as_bytes(), 0o644)?;
    let rule = format!(
        "# Written by `mulebox-gateway-upgrade --setup` (docs/install.md): {user} may run the\n\
         # upgrader with no argument, which installs only releases the maintainer signed.\n\
         {user} ALL=(root) NOPASSWD: {} \"\"\n",
        layout.upgrader.display()
    );
    let temp = layout.sudoers.with_extension("new");
    files::write_whole(&temp, rule.as_bytes(), 0o440)?;
    let checked = Command::new(visudo)
        .args(["-c", "-q", "-f"])
        .arg(&temp)
        .env_clear()
        .status()
        .map_err(|e| format!("visudo: {e}"))?;
    if !checked.success() {
        let _ = std::fs::remove_file(&temp);
        return Err("visudo refused the rule; nothing changed".into());
    }
    std::fs::rename(&temp, &layout.sudoers).map_err(|e| e.to_string())?;
    Ok(staging)
}

/// The settings `--setup` wrote: the upgrade folder.
///
/// # Errors
/// Not set up.
pub fn staging(layout: &Layout) -> Result<PathBuf, String> {
    let text = std::fs::read_to_string(&layout.conf).map_err(|_| {
        format!(
            "{} is missing: run `sudo mulebox-gateway-upgrade --setup <user>` once",
            layout.conf.display()
        )
    })?;
    text.lines()
        .find_map(|l| l.strip_prefix("staging="))
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .ok_or_else(|| format!("{} names no upgrade folder", layout.conf.display()))
}

fn home_of(user: &str, passwd: &Path) -> Result<PathBuf, String> {
    let text = std::fs::read_to_string(passwd).map_err(|e| format!("{}: {e}", passwd.display()))?;
    text.lines()
        .map(|l| l.split(':').collect::<Vec<_>>())
        .find(|f| f.len() >= 7 && f[0] == user)
        .map(|f| PathBuf::from(f[5]))
        .filter(|p| p.is_absolute())
        .ok_or_else(|| format!("no user {user} on this machine"))
}
