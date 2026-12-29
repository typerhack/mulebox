//! Room kept for taking something away (design.md, Several relays, What a security review added): a disk that is
//! full must not keep a device in. Taking a lock away removes its file and needs none; a device revoked is a
//! whole new `devices.json`, so the store holds a file of [`BYTES`] that is given up at that moment.

use std::io::Write as _;

use crate::audit::Record;
use crate::store::Store;
use crate::{Error, audit, lock};

pub const FILE: &str = "reserve";
/// More than the devices table and its line in the log take together.
const BYTES: usize = 1024 * 1024;

/// Makes the reserve where it is missing. A disk with no room for it is no error: what is asked next works, or
/// says that it did not.
pub fn keep(store: &Store) {
    let path = store.path(FILE);
    if std::fs::symlink_metadata(&path).is_ok_and(|m| m.len() >= BYTES as u64) {
        return;
    }
    // Random, so that no file system makes less of it.
    let mut bytes = vec![0u8; BYTES];
    let _ = aws_lc_rs::rand::fill(&mut bytes);
    if write(&path, &bytes).is_err() {
        let _ = std::fs::remove_file(&path);
    }
}

fn write(path: &std::path::Path, bytes: &[u8]) -> std::io::Result<()> {
    use std::os::unix::fs::OpenOptionsExt as _;
    let _ = std::fs::remove_file(path);
    let mut file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(path)?;
    file.write_all(bytes)?;
    file.sync_all()
}

/// Does `take`, which only takes away, and once more with the reserve given up when it fails.
///
/// # Errors
/// What still failed.
pub fn spend(store: &Store, take: impl Fn() -> Result<(), Error>) -> Result<(), Error> {
    take().or_else(|_| {
        store.remove(FILE)?;
        take()
    })
}

/// Takes something away with `take`, once more with the reserve given up when it fails, and only then writes
/// down that it did.
///
/// # Errors
/// `remote.store` when nothing was taken away, which says so and what shuts everyone out now;
/// [`Error::Unrecorded`] when it was, and only its line is missing.
pub fn take_away(
    store: &Store,
    record: &Record<'_>,
    take: impl Fn() -> Result<(), Error>,
) -> Result<(), Error> {
    spend(store, take).map_err(|e| {
        Error::refused(
            "remote.store",
            format!(
                "NOTHING was taken away, and what it was still holds: {e}. Look at the disk of the node. What \
                 shuts out every dev machine now needs no room on it: `mulebox away off`; and every node in \
                 another place: `mulebox remote nodes off`"
            ),
        )
    })?;
    lock::recorded(store, record)
}

/// Gives something: written down first, as nothing may be given without its line.
///
/// # Errors
/// A store that cannot be written.
pub fn give(
    store: &Store,
    record: &Record<'_>,
    give: impl Fn() -> Result<(), Error>,
) -> Result<(), Error> {
    audit::write(store, record)?;
    give()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt as _;

    fn store(tag: &str) -> Store {
        let dir =
            std::env::temp_dir().join(format!("mulebox-reserve-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        Store::open(&dir).unwrap()
    }

    /// A disk that is full for as long as the reserve is there.
    fn full(store: &Store) -> Result<(), Error> {
        if store.path(FILE).exists() {
            return Err(Error::Store("No space left on device".into()));
        }
        store.write("taken", "yes")
    }

    #[test]
    fn a_full_disk_gives_up_the_reserve_and_it_is_made_again_later() {
        let store = store("full");
        keep(&store);
        let meta = std::fs::metadata(store.path(FILE)).unwrap();
        assert_eq!(
            (meta.len(), meta.permissions().mode() & 0o777),
            (BYTES as u64, 0o600)
        );
        take_away(&store, &Record::new(1, "revoked"), || full(&store)).unwrap();
        assert!(store.read("taken").unwrap().is_some());
        assert!(
            store
                .read(audit::FILE)
                .unwrap()
                .unwrap()
                .contains("revoked")
        );
        assert!(!store.path(FILE).exists(), "its room is the log's too");
        keep(&store);
        assert!(store.path(FILE).exists());
        std::fs::remove_dir_all(store.dir()).unwrap();
    }

    #[test]
    fn what_was_not_taken_away_is_said_plainly_and_not_written_down() {
        let store = store("not");
        keep(&store);
        let never = || Err(Error::Store("Input/output error".into()));
        let said = take_away(&store, &Record::new(1, "revoked"), never).unwrap_err();
        let text = said.to_string();
        assert!(
            text.contains("NOTHING was taken away") && text.contains("away off"),
            "{text}"
        );
        assert!(store.read(audit::FILE).unwrap().is_none());
        std::fs::remove_dir_all(store.dir()).unwrap();
    }
}
