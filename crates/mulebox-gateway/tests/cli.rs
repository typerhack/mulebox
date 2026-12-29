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
    // A command that refuses at once may exit before reading: its answer is what is checked.
    if let Err(err) = child.stdin.take().unwrap().write_all(stdin.as_bytes()) {
        assert_eq!(err.kind(), std::io::ErrorKind::BrokenPipe, "{err}");
    }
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

#[test]
fn the_relays_token_comes_on_stdin_and_is_never_printed() {
    let temp = TempStore::new();
    let dir = temp.dir.to_str().unwrap();
    let token = format!("mbh1_{}", "ab".repeat(32));
    let out = gateway(
        &[
            "--store",
            dir,
            "relay",
            "set",
            "--url",
            "wss://m.example.com",
        ],
        &format!("{token}\n"),
    );
    assert_eq!(out.status.code(), Some(0), "{out:?}");
    let shown = format!("{out:?}");
    assert!(shown.contains("m.example.com") && !shown.contains(&token));
    let out = gateway(
        &[
            "--store",
            dir,
            "relay",
            "set",
            "--url",
            "wss://m.example.com",
        ],
        "",
    );
    assert_eq!(out.status.code(), Some(2));
    let out = gateway(
        &[
            "--store",
            dir,
            "relay",
            "set",
            "--url",
            "wss://m.example.com",
        ],
        "mbd1_00\n",
    );
    assert_eq!(out.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&out.stderr).contains("[remote.request_invalid]"));
}

#[test]
fn the_decoys_hash_comes_beside_the_token_or_later_and_neither_is_printed() {
    let temp = TempStore::new();
    let dir = temp.dir.to_str().unwrap();
    let (token, hash) = (format!("mbh1_{}", "ab".repeat(32)), "cd".repeat(32));
    let set = [
        "--store",
        dir,
        "relay",
        "set",
        "--url",
        "wss://m.example.com",
    ];
    let out = gateway(&["--store", dir, "relay", "decoy"], &format!("{hash}\n"));
    assert_eq!(out.status.code(), Some(1), "no relay yet");
    let out = gateway(&set, &format!("{token}\n"));
    assert!(!format!("{out:?}").contains("decoy"), "nothing alarming");
    let out = gateway(&["--store", dir, "relay", "decoy"], &format!("{hash}\n"));
    assert_eq!(out.status.code(), Some(0), "{out:?}");
    assert!(!format!("{out:?}").contains(&hash));
    let named = ["--store", dir, "relay", "decoy", "--name", "nobody"];
    assert_eq!(gateway(&named, &format!("{hash}\n")).status.code(), Some(1));
    let out = gateway(&["--store", dir, "relay", "decoy"], &format!("{token}\n"));
    assert_eq!(out.status.code(), Some(1));
    assert!(!format!("{out:?}").contains(&token));
    let out = gateway(&set, &format!("{token}_{hash}\n"));
    let shown = format!("{out:?}");
    assert!(shown.contains("decoy") && !shown.contains(&token) && !shown.contains(&hash));

    // The next token given alone takes the alarm away, which it says.
    let relay = mulebox_gateway::relays::load(&temp.dir, 0)
        .unwrap()
        .remove(0);
    mulebox_gateway::decoy::note(&temp.dir, &relay).unwrap(); // as the service does
    let out = gateway(&set, &format!("mbh1_{}\n", "ef".repeat(32)));
    assert_eq!(out.status.code(), Some(0));
    assert!(String::from_utf8_lossy(&out.stderr).contains("no longer watched"));
}

#[test]
fn the_service_unit_runs_as_the_gateways_user_and_writes_only_its_folders() {
    let out = gateway(&["systemd-unit"], "");
    assert_eq!(out.status.code(), Some(0));
    let unit = String::from_utf8_lossy(&out.stdout);
    for line in [
        "User=mulebox-gateway",
        "ExecStart=/usr/local/bin/mulebox-gateway --store /var/lib/mulebox-gateway serve --entry /var/lib/mulebox-remote/entry.sock",
        "ProtectSystem=strict",
        "ProtectHome=yes",
        "ReadWritePaths=/var/lib/mulebox-gateway /var/lib/mulebox-remote",
        "NoNewPrivileges=yes",
    ] {
        assert!(unit.lines().any(|l| l == line), "{line}");
    }
}

#[test]
fn serve_needs_a_store_set_up_first() {
    let temp = TempStore::new();
    let out = gateway(&["--store", temp.dir.to_str().unwrap(), "serve"], "");
    assert_eq!(out.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&out.stderr).contains("[remote.two_factor_unset]"));
}
