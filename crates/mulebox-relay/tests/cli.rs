//! The binary as a user runs it.

use std::process::Command;

fn relay(args: &[&str]) -> std::process::Output {
    Command::new(env!("CARGO_BIN_EXE_mulebox-relay"))
        .args(args)
        .output()
        .expect("the built binary runs")
}

#[test]
fn version_prints_the_repositorys_version() {
    let out = relay(&["--version"]);
    assert!(out.status.success());
    let want = format!(
        "mulebox-relay {}\n",
        include_str!("../../../VERSION").trim()
    );
    assert_eq!(String::from_utf8_lossy(&out.stdout), want);
}

#[test]
fn anything_else_is_a_usage_error() {
    let out = relay(&["serve"]);
    assert_eq!(out.status.code(), Some(2));
    assert!(String::from_utf8_lossy(&out.stderr).contains("usage"));
}
