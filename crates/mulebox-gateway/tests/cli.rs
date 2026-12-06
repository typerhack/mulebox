//! The binary as the coordinator runs it.

use std::io::Write as _;
use std::process::{Command, Stdio};

mod common;
use common::{TempStore, begin_ask, device_key};

fn gateway(args: &[&str], stdin: &str) -> std::process::Output {
    let mut child = Command::new(env!("CARGO_BIN_EXE_mulebox-gateway"))
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    child
        .stdin
        .take()
        .unwrap()
        .write_all(stdin.as_bytes())
        .unwrap();
    child.wait_with_output().unwrap()
}

fn reply(out: &std::process::Output) -> serde_json::Value {
    serde_json::from_slice(&out.stdout).unwrap()
}

#[test]
fn version_prints_the_repositorys_version() {
    let out = gateway(&["--version"], "");
    assert!(out.status.success());
    let want = format!(
        "mulebox-gateway {}\n",
        include_str!("../../../VERSION").trim()
    );
    assert_eq!(String::from_utf8_lossy(&out.stdout), want);
}

#[test]
fn a_request_on_stdin_gets_its_reply_on_stdout() {
    let temp = TempStore::new();
    let dir = temp.dir.to_str().unwrap();
    let out = gateway(&["--store", dir, "request"], r#"{"command": "list"}"#);
    assert_eq!(out.status.code(), Some(0));
    assert_eq!(reply(&out)["devices"], serde_json::json!([]));
    let out = gateway(
        &["--store", dir, "request"],
        r#"{"command": "revoke", "name": "x"}"#,
    );
    assert_eq!(out.status.code(), Some(1));
    assert_eq!(reply(&out)["error"], "remote.not_paired");
}

#[test]
fn reset_2fa_is_a_command_of_its_own() {
    let temp = TempStore::new();
    let out = gateway(&["--store", temp.dir.to_str().unwrap(), "reset-2fa"], "");
    assert_eq!(out.status.code(), Some(0));
    assert_eq!(reply(&out)["two_factor"], "none");
    assert!(
        temp.open()
            .read("audit.jsonl")
            .unwrap()
            .unwrap()
            .contains("two_factor_reset")
    );
}

#[test]
fn anything_else_is_a_usage_error() {
    for args in [
        &[][..],
        &["serve"],
        &["--store", "/nowhere", "pair"],
        &["--store", "/nowhere", "request", "--setup"],
        &["--store", "/nowhere", "init", "--label"],
    ] {
        let out = gateway(args, "");
        assert_eq!(out.status.code(), Some(2), "{args:?}");
    }
}

fn pair_begin() -> String {
    let ask = begin_ask("alice-laptop", &device_key(), true);
    serde_json::json!({
        "command": "pair_begin", "name": ask.name, "algorithm": ask.algorithm,
        "public_key": ask.public_key, "setup_ok": true,
    })
    .to_string()
}

#[test]
fn a_request_never_sets_2fa_up_in_the_gateways_own_store() {
    let temp = TempStore::new();
    let dir = temp.dir.to_str().unwrap();
    let out = gateway(&["--store", dir, "request"], &pair_begin());
    assert_eq!(out.status.code(), Some(1));
    assert_eq!(reply(&out)["error"], "remote.two_factor_unset");
    let out = gateway(&["--store", dir, "request", "--unprotected"], &pair_begin());
    assert_eq!(out.status.code(), Some(0));
    assert_eq!(reply(&out)["needs"], "setup");
}

#[test]
fn init_runs_only_at_a_terminal() {
    let temp = TempStore::new();
    let out = gateway(&["--store", temp.dir.to_str().unwrap(), "init"], "123456\n");
    assert_eq!(out.status.code(), Some(2));
    assert!(String::from_utf8_lossy(&out.stderr).contains("terminal"));
    assert!(out.stdout.is_empty(), "no secret is printed");
    assert!(!temp.dir.join("two_factor.json").exists());
}
