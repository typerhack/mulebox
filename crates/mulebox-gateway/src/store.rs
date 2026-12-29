//! The gateway's store: one folder only its user can open (mode 0700), held under a lock while a
//! request runs, so two pairings never interleave. Files are written whole (a new file, synced,
//! renamed over the old one), never through a link, and readable by their owner alone.
//!
//! What it holds: `root.key` and `root.crt` (the trust root), `gateway.key` and `gateway.crt`,
//! `authority.json`, `two_factor.json`, `devices.json`, `pending.json` and `audit.jsonl`; the first relay's
//! files beside them, each further one's in `relays/<id>/` (relays.rs).

use std::fs::{self, DirBuilder, File, OpenOptions};
use std::io::Write as _;
use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};

use serde::Serialize;
use serde::de::DeserializeOwned;

use crate::Error;

pub struct Store {
    dir: PathBuf,
    _lock: File,
}

impl Store {
    /// Opens the store at `dir`, made (0700) if its parent exists and it does not; waits for any
    /// other request holding it.
    ///
    /// # Errors
    /// When the folder is a link, not a folder, open to anyone but its owner, or cannot be made.
    pub fn open(dir: &Path) -> Result<Self, Error> {
        if fs::symlink_metadata(dir).is_err() {
            DirBuilder::new()
                .mode(0o700)
                .create(dir)
                .map_err(|e| Error::Store(format!("cannot make {}: {e}", dir.display())))?;
        }
        let meta = fs::symlink_metadata(dir)?;
        if !meta.is_dir() {
            return Err(Error::Store(format!("{} is not a folder", dir.display())));
        }
        let mode = meta.permissions().mode() & 0o777;
        if mode & 0o077 != 0 {
            return Err(Error::Store(format!(
                "{} is open to others (mode {mode:o}); it must be 700",
                dir.display()
            )));
        }
        let lock = OpenOptions::new()
            .create(true)
            .truncate(false)
            .write(true)
            .mode(0o600)
            .open(dir.join("lock"))?;
        lock.lock()?;
        Ok(Self {
            dir: dir.to_path_buf(),
            _lock: lock,
        })
    }

    #[must_use]
    pub fn dir(&self) -> &Path {
        &self.dir
    }

    #[must_use]
    pub fn path(&self, name: &str) -> PathBuf {
        self.dir.join(name)
    }

    /// A file's text, or None when there is none.
    ///
    /// # Errors
    /// When it is a link or cannot be read.
    pub fn read(&self, name: &str) -> Result<Option<String>, Error> {
        peek(&self.dir, name)
    }

    /// A JSON file read back, or None when there is none.
    ///
    /// # Errors
    /// When it cannot be read or does not parse.
    pub fn read_json<T: DeserializeOwned>(&self, name: &str) -> Result<Option<T>, Error> {
        peek_json(&self.dir, name)
    }

    /// Writes `text` whole in place of `name`.
    ///
    /// # Errors
    /// When it cannot be written.
    pub fn write(&self, name: &str, text: &str) -> Result<(), Error> {
        write_whole(&self.dir, name, text)
    }

    /// Writes `value` as JSON in place of `name`.
    ///
    /// # Errors
    /// When it cannot be written.
    pub fn write_json<T: Serialize>(&self, name: &str, value: &T) -> Result<(), Error> {
        let text = serde_json::to_string_pretty(value)
            .map_err(|e| Error::Store(format!("{name}: {e}")))?;
        self.write(name, &text)
    }

    /// Takes `name` away, if it is there.
    ///
    /// # Errors
    /// When it is there and cannot be removed.
    pub fn remove(&self, name: &str) -> Result<(), Error> {
        let path = self.path(name);
        let folder = fs::symlink_metadata(&path).is_ok_and(|m| m.is_dir());
        // A folder in a file's place would keep a lock from being taken away, or a relay from being removed.
        let gone = if folder {
            fs::remove_dir_all(&path)
        } else {
            fs::remove_file(&path)
        };
        match gone {
            Err(e) if e.kind() != std::io::ErrorKind::NotFound => Err(e.into()),
            Err(_) => Ok(()),
            Ok(()) => {
                // On the disk too, where it can be: a power cut must not open a lock again.
                let _ = path.parent().map(|dir| File::open(dir)?.sync_all());
                Ok(())
            }
        }
    }

    /// Makes the folder `name` (0700), if it is not there.
    ///
    /// # Errors
    /// When it cannot be made, or is a link or a file.
    pub fn make_folder(&self, name: &str) -> Result<(), Error> {
        let path = self.path(name);
        match fs::symlink_metadata(&path) {
            Ok(meta) if meta.is_dir() => return Ok(()),
            Ok(_) => {
                return Err(Error::Store(format!("{} is not a folder", path.display())));
            }
            Err(_) => {}
        }
        DirBuilder::new().mode(0o700).create(&path)?;
        Ok(())
    }

    /// Adds one line at the end of `name`, synced.
    ///
    /// # Errors
    /// When it cannot be written, or is a link.
    pub fn append_line(&self, name: &str, line: &str) -> Result<(), Error> {
        append_line(&self.dir, name, line)
    }
}

/// Writes `text` whole in place of `name` in `dir`: a new file, synced, renamed over the old one.
/// Without the store's lock only for a file no request writes (the service's status).
///
/// # Errors
/// When it cannot be written.
pub fn write_whole(dir: &Path, name: &str, text: &str) -> Result<(), Error> {
    let path = dir.join(name);
    let (Some(folder), Some(file)) = (path.parent(), path.file_name()) else {
        return Err(Error::Store(format!("{name:?} is not a file's name")));
    };
    let temp = folder.join(format!(".{}.new", file.to_string_lossy()));
    let _ = fs::remove_file(&temp); // left by a crash; never followed, as create_new refuses
    let mut new = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&temp)?;
    new.write_all(text.as_bytes())?;
    new.sync_all()?;
    fs::rename(&temp, &path)?;
    File::open(folder)?.sync_all()?;
    Ok(())
}

/// A file of the store at `dir` read without its lock: what the gateway's service does every
/// second. Safe, as every file is written whole and renamed into place.
///
/// # Errors
/// When it is a link or cannot be read.
pub fn peek(dir: &Path, name: &str) -> Result<Option<String>, Error> {
    let path = dir.join(name);
    match fs::symlink_metadata(&path) {
        Err(_) => return Ok(None),
        Ok(meta) if !meta.is_file() => {
            return Err(Error::Store(format!(
                "{} is not a plain file",
                path.display()
            )));
        }
        Ok(_) => {}
    }
    Ok(Some(fs::read_to_string(&path)?))
}

/// [`peek`] as JSON.
///
/// # Errors
/// When it cannot be read or does not parse.
pub fn peek_json<T: DeserializeOwned>(dir: &Path, name: &str) -> Result<Option<T>, Error> {
    peek(dir, name)?
        .map(|text| serde_json::from_str(&text).map_err(|e| Error::Store(format!("{name}: {e}"))))
        .transpose()
}

/// Adds one line at the end of `name` in `dir`, synced; a log needs no lock, as each line is one
/// write.
///
/// # Errors
/// When it cannot be written, or is a link.
pub fn append_line(dir: &Path, name: &str, line: &str) -> Result<(), Error> {
    let path = dir.join(name);
    if fs::symlink_metadata(&path).is_ok_and(|m| !m.is_file()) {
        return Err(Error::Store(format!(
            "{} is not a plain file",
            path.display()
        )));
    }
    let mut file = OpenOptions::new()
        .append(true)
        .create(true)
        .mode(0o600)
        .open(&path)?;
    file.write_all(format!("{line}\n").as_bytes())?;
    file.sync_all()?;
    Ok(())
}
