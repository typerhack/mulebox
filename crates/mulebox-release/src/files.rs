//! Files the upgrader reads from the node user's folder, which a job can change at any time: each
//! opened without following a link and without waiting on a pipe, only if it is a plain file, read
//! whole into memory up to a size, so what is checked is exactly what is installed. And files it
//! writes: a new file, synced, then one rename.

use std::fs::{self, File, OpenOptions};
use std::io::{Read as _, Write as _};
use std::os::unix::fs::{OpenOptionsExt as _, PermissionsExt as _};
use std::path::Path;

/// A binary of mulebox's is a few MB; this leaves room and no more.
pub const BINARY_MOST: u64 = 64 * 1024 * 1024;

/// # Errors
/// A link, not a plain file, larger than `most`, or not readable.
pub fn read_staged(path: &Path, most: u64) -> Result<Vec<u8>, String> {
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK | libc::O_CLOEXEC)
        .open(path)
        .map_err(|e| format!("{}: {e}", path.display()))?;
    let meta = file.metadata().map_err(|e| e.to_string())?;
    if !meta.is_file() {
        return Err(format!("{} is not a plain file", path.display()));
    }
    if meta.len() > most {
        return Err(format!("{} is larger than {most} bytes", path.display()));
    }
    let mut bytes = Vec::new();
    file.take(most + 1)
        .read_to_end(&mut bytes)
        .map_err(|e| format!("{}: {e}", path.display()))?;
    if bytes.len() as u64 > most {
        return Err(format!("{} grew past {most} bytes", path.display()));
    }
    Ok(bytes)
}

/// Writes `bytes` to `path` whole: a new file beside it, synced, then one rename.
///
/// # Errors
/// The folder not writable.
pub fn write_whole(path: &Path, bytes: &[u8], mode: u32) -> Result<(), String> {
    let name = path
        .file_name()
        .and_then(|n| n.to_str())
        .ok_or("a file name")?;
    let temp = path.with_file_name(format!(".{name}.new"));
    let _ = fs::remove_file(&temp);
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(mode)
        .custom_flags(libc::O_NOFOLLOW | libc::O_CLOEXEC)
        .open(&temp)
        .map_err(|e| format!("{}: {e}", temp.display()))?;
    file.write_all(bytes).map_err(|e| e.to_string())?;
    file.set_permissions(fs::Permissions::from_mode(mode))
        .map_err(|e| e.to_string())?;
    file.sync_all().map_err(|e| e.to_string())?;
    drop(file);
    fs::rename(&temp, path).map_err(|e| format!("{}: {e}", path.display()))?;
    sync_folder(path);
    Ok(())
}

/// Points the link `link` at `target`, in one rename.
///
/// # Errors
/// The folder not writable.
pub fn switch_link(link: &Path, target: &Path) -> Result<(), String> {
    let name = link
        .file_name()
        .and_then(|n| n.to_str())
        .ok_or("a link name")?;
    let temp = link.with_file_name(format!(".{name}.link"));
    let _ = fs::remove_file(&temp);
    std::os::unix::fs::symlink(target, &temp).map_err(|e| format!("{}: {e}", temp.display()))?;
    fs::rename(&temp, link).map_err(|e| format!("{}: {e}", link.display()))?;
    sync_folder(link);
    Ok(())
}

/// A folder only root writes, made if missing.
///
/// # Errors
/// Not made.
pub fn root_folder(path: &Path) -> Result<(), String> {
    fs::create_dir_all(path).map_err(|e| format!("{}: {e}", path.display()))?;
    fs::set_permissions(path, fs::Permissions::from_mode(0o755)).map_err(|e| e.to_string())
}

fn sync_folder(path: &Path) {
    if let Some(dir) = path.parent()
        && let Ok(folder) = File::open(dir)
    {
        let _ = folder.sync_all();
    }
}
