//! What the service reads of a passed file, from the descriptor alone (`fstat`, `F_GET_SEALS`,
//! `F_GETFL`), never a path: its type, size, whether it was opened for writing and its seals.

use std::os::fd::OwnedFd;

use rustix::fs::{FileType as Raw, OFlags, SealFlags};

use crate::files::{FileFacts, FileType};

/// Every seal: the content, its size and the seals themselves can no longer change once the
/// service checked them.
const EVERY: SealFlags = SealFlags::WRITE
    .union(SealFlags::GROW)
    .union(SealFlags::SHRINK)
    .union(SealFlags::SEAL);

/// The file's facts.
///
/// # Errors
/// When the descriptor cannot be read.
pub fn facts(fd: &OwnedFd) -> std::io::Result<FileFacts> {
    let stat = rustix::fs::fstat(fd)?;
    let kind = match Raw::from_raw_mode(stat.st_mode) {
        Raw::RegularFile => FileType::Regular,
        Raw::Fifo => FileType::Pipe,
        Raw::Directory => FileType::Directory,
        Raw::Socket => FileType::Socket,
        Raw::CharacterDevice | Raw::BlockDevice => FileType::Device,
        _ => FileType::Other,
    };
    let mode = rustix::fs::fcntl_getfl(fd)? & OFlags::RWMODE;
    // Only a shared-memory file takes seals: `F_GET_SEALS` refuses any other.
    let sealed = rustix::fs::fcntl_get_seals(fd)
        .ok()
        .map(|s| s.contains(EVERY));
    Ok(FileFacts {
        kind,
        bytes: u64::try_from(stat.st_size).unwrap_or(u64::MAX),
        writable: mode == OFlags::WRONLY || mode == OFlags::RDWR,
        sealed,
    })
}
