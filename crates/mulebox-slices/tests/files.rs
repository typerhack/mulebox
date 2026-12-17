//! The three files `start` takes, by their allowlist (files.rs), against a fake systemd and the
//! fake inspection of tests/common; Linux's own inspection is tried in socket.rs.

mod common;

use common::{ask, code, files, open, service, service_with, start_line, unsealed};
use serde_json::json;

#[test]
fn an_environment_too_large_is_refused() {
    let mut s = service();
    open(&mut s);
    let line = start_line(&json!(["/bin/true"]), "/tmp", &json!(null));
    let (reply, _) = ask(&mut s, &line, files("large", 512 * 1024 + 1));
    assert_eq!(code(&reply), "slices.env_too_large");
    let (reply, _) = ask(&mut s, &line, files("fits", 512 * 1024));
    assert_eq!(code(&reply), "ok", "{reply}");
}

#[test]
fn an_environment_not_sealed_is_refused() {
    let mut s = service_with(unsealed);
    open(&mut s);
    let line = start_line(&json!(["/bin/true"]), "/tmp", &json!(null));
    let (reply, _) = ask(&mut s, &line, files("unsealed", 10));
    assert_eq!(code(&reply), "slices.env_not_sealed");
}

#[test]
fn files_outside_the_allowlist_are_refused() {
    let line = start_line(&json!(["/bin/true"]), "/tmp", &json!(null));
    let dir = || {
        std::fs::File::open(env!("CARGO_TARGET_TMPDIR"))
            .unwrap()
            .into()
    };
    let null = || std::fs::File::create("/dev/null").unwrap().into();
    let read_only = || std::fs::File::open("/dev/null").unwrap().into();
    let (pipe_r, pipe_w) = std::io::pipe().unwrap();
    let cases: Vec<(&str, Vec<std::os::fd::OwnedFd>)> = vec![
        (
            "env a pipe",
            vec![pipe_r.into(), common::output("a"), common::output("a")],
        ),
        (
            "env a directory",
            vec![dir(), common::output("b"), common::output("b")],
        ),
        (
            "stdout a directory",
            vec![common::env_file("c", 1), dir(), common::output("c")],
        ),
        (
            "stdout a device",
            vec![common::env_file("d", 1), null(), common::output("d")],
        ),
        (
            "stderr read-only",
            vec![common::env_file("e", 1), common::output("e"), read_only()],
        ),
    ];
    for (what, passed) in cases {
        let mut s = service();
        open(&mut s);
        let (reply, audit) = ask(&mut s, &line, passed);
        assert_eq!(code(&reply), "slices.bad_fd", "{what}: {reply}");
        assert_eq!(audit.unwrap()["code"], "slices.bad_fd");
        assert!(
            !s.systemd()
                .calls
                .iter()
                .any(|c| c.starts_with("start mulebox-job")),
            "{what}"
        );
    }
    // A pipe opened for writing is a fine stdout.
    let mut s = service();
    open(&mut s);
    let passed = vec![common::env_file("f", 1), pipe_w.into(), common::output("f")];
    assert_eq!(code(&ask(&mut s, &line, passed).0), "ok");
}

#[test]
fn an_unsealed_environment_is_refused_before_its_size() {
    let mut s = service_with(unsealed);
    open(&mut s);
    let line = start_line(&json!(["/bin/true"]), "/tmp", &json!(null));
    let (reply, _) = ask(&mut s, &line, files("unsealed-large", 512 * 1024 + 1));
    assert_eq!(code(&reply), "slices.env_not_sealed");
}

#[test]
fn a_start_without_its_three_files_is_refused() {
    let line = start_line(&json!(["/bin/true"]), "/tmp", &json!(null));
    for count in [0, 2, 4] {
        let mut s = service();
        open(&mut s);
        let mut passed = files("count", 1);
        passed.extend(files("extra", 1));
        passed.truncate(count);
        let (reply, _) = ask(&mut s, &line, passed);
        assert_eq!(code(&reply), "slices.files_missing", "{count} files");
    }
}
