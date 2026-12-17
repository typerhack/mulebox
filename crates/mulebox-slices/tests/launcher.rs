//! The launcher, run as a unit runs it: the environment from a file on stdin, the command after
//! `--`, stdin then `/dev/null`.

use std::io::Write as _;
use std::process::{Command, Stdio};

const BIN: &str = env!("CARGO_BIN_EXE_mulebox-slices");

fn env_on_stdin(name: &str, content: &[u8]) -> std::fs::File {
    let path = std::path::Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("launch-{name}"));
    std::fs::File::create(&path)
        .unwrap()
        .write_all(content)
        .unwrap();
    std::fs::File::open(&path).unwrap()
}

#[test]
fn the_command_runs_with_the_environment_and_no_stdin() {
    let stdin = env_on_stdin("ok", b"MULEBOX_TRY=one two\0OTHER=$HOME\0");
    let out = Command::new(BIN)
        .args([
            "exec-env",
            "--",
            "/bin/sh",
            "-c",
            "echo \"$MULEBOX_TRY|$OTHER\"; cat",
        ])
        .stdin(stdin)
        .stderr(Stdio::inherit())
        .output()
        .unwrap();
    assert!(out.status.success());
    // The environment's own bytes were stdin; the command reads nothing there.
    assert_eq!(String::from_utf8_lossy(&out.stdout), "one two|$HOME\n");
}

#[test]
fn only_the_given_environment_reaches_the_command() {
    let stdin = env_on_stdin("exact", b"ONLY=this\0PATH=/usr/bin:/bin\0");
    let out = Command::new(BIN)
        .args(["exec-env", "--", "/usr/bin/env"])
        .env("MULEBOX_LEAK", "from the unit")
        .stdin(stdin)
        .output()
        .unwrap();
    assert!(out.status.success());
    let mut seen: Vec<String> = String::from_utf8_lossy(&out.stdout)
        .lines()
        .map(str::to_owned)
        .collect();
    seen.sort();
    assert_eq!(seen, ["ONLY=this", "PATH=/usr/bin:/bin"]);
}

#[test]
fn a_bad_environment_runs_nothing() {
    let names: Vec<u8> = (0..513)
        .flat_map(|i| format!("V{i}=1\0").into_bytes())
        .collect();
    for (name, content) in [("names", names), ("bad", b"1A=x\0".to_vec())] {
        let out = Command::new(BIN)
            .args(["exec-env", "--", "/bin/sh", "-c", "echo ran"])
            .stdin(env_on_stdin(name, &content))
            .output()
            .unwrap();
        assert_eq!(out.status.code(), Some(127), "{name}");
        assert!(out.stdout.is_empty(), "{name}");
    }
}

#[test]
fn a_command_missing_exits_127() {
    let out = Command::new(BIN)
        .args(["exec-env", "--", "/nonexistent/mulebox-try"])
        .stdin(env_on_stdin("missing", b""))
        .output()
        .unwrap();
    assert_eq!(out.status.code(), Some(127));
    let out = Command::new(BIN)
        .args(["exec-env"])
        .stdin(Stdio::null())
        .output()
        .unwrap();
    assert_eq!(out.status.code(), Some(127));
}

#[test]
fn the_version_is_the_repositorys() {
    let out = Command::new(BIN).arg("--version").output().unwrap();
    let version = include_str!("../../../VERSION").trim();
    assert_eq!(
        String::from_utf8_lossy(&out.stdout).trim(),
        format!("mulebox-slices {version}")
    );
}
