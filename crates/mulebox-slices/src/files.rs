//! The three files `start` takes, by an allowlist read from each descriptor alone (`fstat`,
//! `F_GET_SEALS`, `F_GETFL`; linux/inspect.rs), never a path:
//! - the environment: a memfd with every seal (write, grow, shrink and the seals themselves),
//!   checked before its size, at most 512 KiB;
//! - stdout and stderr: a regular file or a pipe, opened for writing. Never a directory, a
//!   socket, a device or anything else, which a unit's output would reach as root's choice.
//!
//! Anything else is refused (`slices.bad_fd`), and audited as every refusal is.

use std::os::fd::OwnedFd;

use crate::Refusal;
use crate::error::code;
use crate::protocol::MAX_ENV_BYTES;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FileType {
    Regular,
    Pipe,
    Directory,
    Socket,
    Device,
    Other,
}

/// What the service reads of a passed file.
#[derive(Debug, Clone, Copy)]
pub struct FileFacts {
    pub kind: FileType,
    pub bytes: u64,
    /// Opened for writing (`O_WRONLY` or `O_RDWR`).
    pub writable: bool,
    /// `None` for a file that takes no seals (not a memfd); else whether every seal is set.
    pub sealed: Option<bool>,
}

pub type Inspect = fn(&OwnedFd) -> std::io::Result<FileFacts>;

fn bad(what: &str, why: &str) -> Refusal {
    Refusal::new(code::BAD_FD, format!("{what}: {why}"))
}

/// The environment: a fully sealed memfd, then its size.
///
/// # Errors
/// `slices.bad_fd`, `slices.env_not_sealed`, `slices.env_too_large`.
pub fn check_env(facts: &FileFacts) -> Result<(), Refusal> {
    let what = "the environment";
    match (facts.kind, facts.sealed) {
        (FileType::Regular, Some(true)) => {}
        (FileType::Regular, Some(false)) => {
            return Err(Refusal::new(
                code::ENV_NOT_SEALED,
                "the environment is a memfd sealed against writes, resizing and new seals",
            ));
        }
        _ => return Err(bad(what, "not a memfd")),
    }
    if facts.bytes > MAX_ENV_BYTES {
        return Err(Refusal::new(
            code::ENV_TOO_LARGE,
            "the environment is at most 512 KiB",
        ));
    }
    Ok(())
}

/// stdout or stderr: a regular file or a pipe, opened for writing.
///
/// # Errors
/// `slices.bad_fd`.
pub fn check_output(what: &str, facts: &FileFacts) -> Result<(), Refusal> {
    let why = match facts.kind {
        FileType::Regular | FileType::Pipe if facts.writable => return Ok(()),
        FileType::Regular | FileType::Pipe => "not opened for writing",
        FileType::Directory => "a directory",
        FileType::Socket => "a socket",
        FileType::Device => "a device",
        FileType::Other => "not a regular file or a pipe",
    };
    Err(bad(what, why))
}

/// Checks the three files of a `start`, in order, by `inspect`.
///
/// # Errors
/// `slices.files_missing` for a count other than three or a file that cannot be read; the
/// checks above.
pub fn check(files: Vec<OwnedFd>, inspect: Inspect) -> Result<[OwnedFd; 3], Refusal> {
    let Ok::<[OwnedFd; 3], _>(files) = files.try_into() else {
        return Err(Refusal::new(
            code::FILES_MISSING,
            "`start` comes with three files: the environment, stdout and stderr",
        ));
    };
    let read = |fd: &OwnedFd, what: &str| {
        inspect(fd).map_err(|e| Refusal::new(code::FILES_MISSING, format!("{what}: {e}")))
    };
    check_env(&read(&files[0], "the environment")?)?;
    check_output("stdout", &read(&files[1], "stdout")?)?;
    check_output("stderr", &read(&files[2], "stderr")?)?;
    Ok(files)
}
