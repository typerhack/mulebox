//! The launcher every unit of the service starts with: `mulebox-slices exec-env -- <argv...>`.
//!
//! It reads the job's environment from its stdin, the sealed memfd the worker passed (entries
//! `NAME=value`, each ended by a NUL, as `/proc/<pid>/environ`), checks it, puts `/dev/null` on
//! stdin and runs the rest of its words with exactly that environment: it starts from an empty
//! one, so nothing systemd puts in a unit's environment (`HOME`, `USER`, `INVOCATION_ID` and the
//! like) reaches the job unless the worker sent it. So no value of `[job_env]` is ever a unit's
//! property, which every local user could read. Runs as the owner, in the job's unit, and
//! refuses to run as root (real or effective uid or gid 0, or real and effective differing); it
//! never runs a shell of its own.

use std::io::{Read as _, Seek as _, SeekFrom};
use std::os::fd::AsFd as _;
use std::os::unix::process::CommandExt as _;
use std::process::{Command, ExitCode, Stdio};

use crate::protocol::{MAX_ENV_BYTES, MAX_ENV_NAMES};

/// The exit code when the launcher cannot run the command, as a shell's for a command not run.
pub const CANNOT_RUN: u8 = 127;

/// Reads the environment's entries.
///
/// # Errors
/// More than 512 KiB or 512 names, an entry with no `=`, a name that is not
/// `[A-Za-z_][A-Za-z0-9_]*`, a name twice, or text that is not UTF-8.
pub fn parse_env(bytes: &[u8]) -> Result<Vec<(String, String)>, String> {
    if bytes.len() as u64 > MAX_ENV_BYTES {
        return Err("the environment is over 512 KiB".into());
    }
    let mut entries: Vec<(String, String)> = Vec::new();
    for raw in bytes.split(|b| *b == 0).filter(|e| !e.is_empty()) {
        let entry = std::str::from_utf8(raw).map_err(|_| "an entry is not UTF-8".to_owned())?;
        let (name, value) = entry
            .split_once('=')
            .ok_or_else(|| "an entry has no `=`".to_owned())?;
        if !valid_name(name) {
            return Err(format!("not a variable's name: {name:?}"));
        }
        if entries.iter().any(|(n, _)| n == name) {
            return Err(format!("{name} given twice"));
        }
        if entries.len() == MAX_ENV_NAMES {
            return Err(format!(
                "the environment has more than {MAX_ENV_NAMES} names"
            ));
        }
        entries.push((name.to_owned(), value.to_owned()));
    }
    Ok(entries)
}

fn valid_name(name: &str) -> bool {
    let mut bytes = name.bytes();
    bytes
        .next()
        .is_some_and(|b| b.is_ascii_alphabetic() || b == b'_')
        && bytes.all(|b| b.is_ascii_alphanumeric() || b == b'_')
}

/// Whether the launcher may run as these real and effective ids: as the owner only, never root.
///
/// # Errors
/// What is wrong with the identity.
pub fn check_identity(
    user: u32,
    effective_user: u32,
    group: u32,
    effective_group: u32,
) -> Result<(), String> {
    if user == 0 || effective_user == 0 || group == 0 || effective_group == 0 {
        return Err("refusing to run as root: units run as the node's owner".into());
    }
    if user != effective_user || group != effective_group {
        return Err("refusing to run with real and effective ids that differ".into());
    }
    Ok(())
}

fn identity() -> Result<(), String> {
    use rustix::process::{getegid, geteuid, getgid, getuid};
    check_identity(
        getuid().as_raw(),
        geteuid().as_raw(),
        getgid().as_raw(),
        getegid().as_raw(),
    )
}

/// Reads stdin whole from its start, one byte past the limit at most.
fn read_stdin() -> std::io::Result<Vec<u8>> {
    let mut file = std::fs::File::from(std::io::stdin().as_fd().try_clone_to_owned()?);
    // A memfd is read from its start, wherever the worker left its offset.
    let _ = file.seek(SeekFrom::Start(0));
    let mut bytes = Vec::new();
    file.take(MAX_ENV_BYTES + 1).read_to_end(&mut bytes)?;
    Ok(bytes)
}

fn fail(message: &str) -> ExitCode {
    eprintln!("mulebox-slices exec-env: {message}");
    ExitCode::from(CANNOT_RUN)
}

/// `exec-env -- <argv...>`: returns only when the command could not be run.
pub fn run(words: &[&str]) -> ExitCode {
    let command = match words {
        ["--", rest @ ..] if !rest.is_empty() => rest,
        _ => return fail("usage: mulebox-slices exec-env -- <command> [<arg>...]"),
    };
    if let Err(e) = identity() {
        return fail(&e);
    }
    let entries = match read_stdin() {
        Ok(bytes) => parse_env(&bytes),
        Err(e) => Err(format!("the environment on stdin: {e}")),
    };
    let entries = match entries {
        Ok(e) => e,
        Err(e) => return fail(&e),
    };
    let error = Command::new(command[0])
        .args(&command[1..])
        .env_clear()
        .envs(entries)
        .stdin(Stdio::null())
        .exec();
    fail(&format!("{}: {error}", command[0]))
}

#[cfg(test)]
mod tests {
    use super::{check_identity, parse_env};

    #[test]
    fn root_is_refused() {
        assert!(check_identity(1000, 1000, 1000, 1000).is_ok());
        for (uid, euid, gid, egid) in [
            (0, 0, 0, 0),
            (1000, 0, 1000, 1000),
            (1000, 1000, 1000, 0),
            (1000, 1001, 1000, 1000),
        ] {
            assert!(check_identity(uid, euid, gid, egid).is_err());
        }
    }

    #[test]
    fn entries_read_as_environ() {
        let env = parse_env(b"HOME=/home/alice\0A_B=x=y\0EMPTY=\0").unwrap();
        assert_eq!(
            env,
            [("HOME", "/home/alice"), ("A_B", "x=y"), ("EMPTY", "")]
                .map(|(n, v)| (n.to_owned(), v.to_owned()))
        );
    }

    #[test]
    fn too_many_names_are_refused() {
        let ok: Vec<u8> = (0..512)
            .flat_map(|i| format!("V{i}=1\0").into_bytes())
            .collect();
        assert_eq!(parse_env(&ok).unwrap().len(), 512);
        let over: Vec<u8> = (0..513)
            .flat_map(|i| format!("V{i}=1\0").into_bytes())
            .collect();
        assert!(parse_env(&over).unwrap_err().contains("more than 512"));
    }

    #[test]
    fn too_many_bytes_are_refused() {
        let big = format!("BIG={}\0", "x".repeat(512 * 1024));
        assert!(parse_env(big.as_bytes()).unwrap_err().contains("512 KiB"));
    }

    #[test]
    fn bad_entries_are_refused() {
        for bad in [
            &b"NOEQUALS\0"[..],
            b"1A=x\0",
            b"A-B=x\0",
            b"A=1\0A=2\0",
            b"A=\xff\0",
        ] {
            assert!(parse_env(bad).is_err(), "{bad:?}");
        }
    }
}
