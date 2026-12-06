//! The homes file, `<state>/homes.json`: each home's name, its token's SHA-256 and when it was
//! made. The one thing the relay keeps on disk. Written whole (a new file, synced, renamed), mode
//! 0600, never through a link, one writer at a time under `<state>/lock`. The relay reads it again
//! whenever it changed, so a home added or removed counts from the next connection.

use std::collections::HashMap;
use std::fs::{self, File, OpenOptions};
use std::io::Write as _;
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};
use std::time::SystemTime;

use serde::{Deserialize, Serialize};

use crate::{Error, token, unix_now};

pub const FILE: &str = "homes.json";

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Home {
    pub name: String,
    pub hash: String,
    pub made: i64,
}

#[derive(Debug, Default, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Book {
    homes: Vec<Home>,
}

/// The homes in `state`, none when there is no file yet.
///
/// # Errors
/// When the file is a link, open to others, or does not parse.
pub fn list(state: &Path) -> Result<Vec<Home>, Error> {
    Ok(read(&state.join(FILE))?.homes)
}

/// Adds the home `name` and returns its new token, shown this once. With `replace`, a home of
/// that name gets a new token and the old one stops working.
///
/// # Errors
/// When the name is not valid, is taken (without `replace`), or the file cannot be written.
pub fn add(state: &Path, name: &str, replace: bool) -> Result<String, Error> {
    if !token::is_label(name) {
        return Err(Error::new(
            "relay.home",
            format!(
                "{name:?} is not a home name: 1 to 64 letters, digits, dots, dashes, underscores"
            ),
        ));
    }
    let _lock = lock(state)?;
    let path = state.join(FILE);
    let mut book = read(&path)?;
    let taken = book.homes.iter().any(|h| h.name == name);
    if taken && !replace {
        return Err(Error::new(
            "relay.home",
            format!("the home {name} exists; --replace gives it a new token"),
        ));
    }
    book.homes.retain(|h| h.name != name);
    let made = token::generate(token::Kind::Home);
    book.homes.push(Home {
        name: name.to_owned(),
        hash: token::hash(&made),
        made: unix_now(),
    });
    write(&path, &book)?;
    Ok(made)
}

/// Removes the home `name`: its token stops working at its next connection.
///
/// # Errors
/// When there is no such home, or the file cannot be written.
pub fn remove(state: &Path, name: &str) -> Result<(), Error> {
    let _lock = lock(state)?;
    let path = state.join(FILE);
    let mut book = read(&path)?;
    let before = book.homes.len();
    book.homes.retain(|h| h.name != name);
    if book.homes.len() == before {
        return Err(Error::new("relay.home", format!("there is no home {name}")));
    }
    write(&path, &book)
}

/// The homes by token hash, read again only when the file changed.
pub struct Cache {
    path: PathBuf,
    seen: Option<(SystemTime, u64)>,
    by_hash: HashMap<String, String>,
}

impl Cache {
    #[must_use]
    pub fn new(state: &Path) -> Self {
        Self {
            path: state.join(FILE),
            seen: None,
            by_hash: HashMap::new(),
        }
    }

    /// The home whose token hashes to `hash`. A file that cannot be read keeps what was read
    /// last, and says so once on stderr.
    pub fn home_of(&mut self, hash: &str) -> Option<String> {
        self.refresh();
        self.by_hash.get(hash).cloned()
    }

    fn refresh(&mut self) {
        let stamp = fs::symlink_metadata(&self.path)
            .ok()
            .and_then(|m| Some((m.modified().ok()?, m.len())));
        if stamp == self.seen {
            return;
        }
        match read(&self.path) {
            Ok(book) => {
                self.by_hash = book.homes.into_iter().map(|h| (h.hash, h.name)).collect();
                self.seen = stamp;
            }
            Err(e) => {
                eprintln!("mulebox-relay: the homes file was not read again: {e}");
                self.seen = stamp;
            }
        }
    }
}

fn read(path: &Path) -> Result<Book, Error> {
    let Ok(meta) = fs::symlink_metadata(path) else {
        return Ok(Book::default());
    };
    if !meta.is_file() {
        return Err(Error::new(
            "relay.state",
            format!("{} is not a plain file", path.display()),
        ));
    }
    if meta.permissions().mode() & 0o077 != 0 {
        return Err(Error::new(
            "relay.state",
            format!("{} is open to others; it must be 600", path.display()),
        ));
    }
    let book: Book = serde_json::from_str(&fs::read_to_string(path)?)
        .map_err(|e| Error::new("relay.state", format!("{}: {e}", path.display())))?;
    if book.homes.iter().any(|h| !token::is_hash(&h.hash)) {
        return Err(Error::new(
            "relay.state",
            format!("{} holds a hash of the wrong shape", path.display()),
        ));
    }
    Ok(book)
}

fn write(path: &Path, book: &Book) -> Result<(), Error> {
    let dir = path.parent().unwrap_or(Path::new("."));
    let temp = dir.join(format!(".{FILE}.new"));
    let _ = fs::remove_file(&temp); // left by a crash; create_new never follows a link
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&temp)?;
    let text =
        serde_json::to_string_pretty(book).map_err(|e| Error::new("relay.state", e.to_string()))?;
    file.write_all(text.as_bytes())?;
    file.sync_all()?;
    fs::rename(&temp, path)?;
    File::open(dir)?.sync_all()?;
    Ok(())
}

fn lock(state: &Path) -> Result<File, Error> {
    let meta = fs::symlink_metadata(state).map_err(|e| {
        Error::new(
            "relay.state",
            format!(
                "{}: {e} (`mulebox relay install` makes it)",
                state.display()
            ),
        )
    })?;
    if !meta.is_dir() || meta.permissions().mode() & 0o077 != 0 {
        return Err(Error::new(
            "relay.state",
            format!("{} must be a folder of mode 700", state.display()),
        ));
    }
    let file = OpenOptions::new()
        .create(true)
        .truncate(false)
        .write(true)
        .mode(0o600)
        .open(state.join("lock"))?;
    file.lock()?;
    Ok(file)
}
