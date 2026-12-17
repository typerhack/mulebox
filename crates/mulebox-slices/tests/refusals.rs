//! Every refusal of the service's (design.md, The service), against a fake systemd: nothing a
//! refused request asked reaches systemd, and each refusal has its audit line.

mod common;

use common::{ID, OWNER, ask, code, files, open, service, start_line};
use mulebox_slices::service::{MAX_SLOTS, Peer};
use serde_json::json;

fn refused(line: &str, expected: &str) {
    let mut s = service();
    open(&mut s);
    let before = s.systemd().calls.len();
    let (reply, audit) = ask(&mut s, line, files(expected, 10));
    assert_eq!(code(&reply), expected, "{line}: {reply}");
    assert!(reply["message"].as_str().is_some_and(|m| !m.is_empty()));
    let audit = audit.expect("a refusal is audited");
    assert_eq!(
        (audit["outcome"].as_str(), audit["code"].as_str()),
        (Some("refused"), Some(expected))
    );
    assert_eq!(s.systemd().calls.len(), before, "{line} reached systemd");
}

#[test]
fn another_uid_is_refused_before_any_request() {
    let s = service();
    let answer = s
        .admit(Peer {
            pid: 7,
            uid: OWNER + 1,
        })
        .expect("refused");
    assert_eq!(code(&answer.reply), "slices.not_owner");
    let audit = answer.audit.unwrap();
    assert_eq!(
        (audit["uid"].as_u64(), audit["pid"].as_i64()),
        (Some(u64::from(OWNER + 1)), Some(7))
    );
    assert!(
        s.admit(Peer { pid: 7, uid: 0 }).is_some(),
        "root is not the owner either"
    );
    assert!(s.admit(Peer { pid: 7, uid: OWNER }).is_none());
}

#[test]
fn a_bad_slot_is_refused() {
    for slot in ["../etc", "a b", "-x", "mulebox.slice/x", &"a".repeat(65)] {
        refused(
            &json!({"v": 1, "op": "open", "slot": slot, "level": "normal"}).to_string(),
            "slices.bad_slot",
        );
        refused(
            &json!({"v": 1, "op": "close", "slot": slot}).to_string(),
            "slices.bad_slot",
        );
    }
    // A runner's slot holds no job, a job's no listening runner.
    refused(
        &json!({"v": 1, "op": "start", "slot": "build-1", "kind": "job", "argv": ["/bin/true"],
                    "cwd": "/tmp"})
        .to_string(),
        "slices.bad_kind",
    );
    refused(
        &json!({"v": 1, "op": "start", "slot": ID, "kind": "shell", "argv": ["/bin/true"],
                    "cwd": "/tmp"})
        .to_string(),
        "slices.bad_kind",
    );
}

#[test]
fn a_level_not_allowed_is_refused() {
    for level in ["turbo", "Boosted", "10000", ""] {
        refused(
            &json!({"v": 1, "op": "level", "slot": ID, "level": level}).to_string(),
            "slices.bad_level",
        );
        refused(
            &json!({"v": 1, "op": "open", "slot": ID, "level": level}).to_string(),
            "slices.bad_level",
        );
    }
    // A number is no level: the request does not read.
    refused(
        &json!({"v": 1, "op": "level", "slot": ID, "level": 10000}).to_string(),
        "slices.request_invalid",
    );
}

#[test]
fn a_weight_not_allowed_is_refused() {
    for weight in [0, 9, 101, 10_000] {
        refused(
            &json!({"v": 1, "op": "share", "weight": weight}).to_string(),
            "slices.bad_weight",
        );
    }
    refused(
        r#"{"v":1,"op":"share","weight":-1}"#,
        "slices.request_invalid",
    );
    refused(
        r#"{"v":1,"op":"share","weight":50.5}"#,
        "slices.request_invalid",
    );
}

#[test]
fn an_argv_too_long_is_refused() {
    let long = "x".repeat(256 * 1024 + 1);
    refused(
        &start_line(&json!(["/bin/echo", long]), "/tmp", &json!(null)),
        "slices.argv_too_long",
    );
    let many: Vec<String> = (0..3000).map(|_| "y".repeat(100)).collect();
    refused(
        &start_line(&json!(many), "/tmp", &json!(null)),
        "slices.argv_too_long",
    );
    refused(
        &start_line(&json!([]), "/tmp", &json!(null)),
        "slices.argv_invalid",
    );
    refused(
        &start_line(&json!(["/bin/echo", "a\u{0}b"]), "/tmp", &json!(null)),
        "slices.argv_invalid",
    );
}

#[test]
fn a_bad_cwd_or_runtime_is_refused() {
    for cwd in [
        "relative",
        "/home/alice/../root",
        "",
        "/a/\u{0}",
        "/home/%u",
        "/tmp/%%",
    ] {
        refused(
            &start_line(&json!(["/bin/true"]), cwd, &json!(null)),
            "slices.cwd_invalid",
        );
    }
    for runtime in [json!(0), json!(7 * 24 * 3600 + 1)] {
        refused(
            &start_line(&json!(["/bin/true"]), "/tmp", &runtime),
            "slices.runtime_invalid",
        );
    }
}

#[test]
fn a_start_in_a_slot_not_open_is_refused() {
    let mut s = service();
    let line = start_line(&json!(["/bin/true"]), "/tmp", &json!(null));
    let (reply, _) = ask(&mut s, &line, files("closed", 1));
    assert_eq!(code(&reply), "slices.no_slot");
    let (reply, _) = ask(
        &mut s,
        &json!({"v": 1, "op": "freeze", "slot": ID, "on": true}).to_string(),
        vec![],
    );
    assert_eq!(code(&reply), "slices.no_slot");
    assert!(
        !s.systemd()
            .calls
            .iter()
            .any(|c| c.starts_with("start") || c.starts_with("freeze"))
    );
}

#[test]
fn more_than_the_cap_of_slots_is_refused() {
    let mut s = service();
    let crockford = b"0123456789ABCDEFGHJKMNPQRSTVWXYZ";
    for i in 0..=MAX_SLOTS {
        let slot = format!(
            "01JFZ8D4X2K3M4N5P6Q7R8S9{}{}",
            crockford[i / 32] as char,
            crockford[i % 32] as char
        );
        let (reply, _) = ask(
            &mut s,
            &json!({"v": 1, "op": "open", "slot": slot, "level": "normal"}).to_string(),
            vec![],
        );
        let expected = if i < MAX_SLOTS {
            "ok"
        } else {
            "slices.too_many"
        };
        assert_eq!(code(&reply), expected, "slot {i}");
    }
}

#[test]
fn requests_that_do_not_read_are_refused() {
    refused(r#"{"v":2,"op":"hello"}"#, "slices.protocol");
    refused(r#"{"op":"hello"}"#, "slices.protocol");
    refused("not json", "slices.request_invalid");
    refused(
        r#"{"v":1,"op":"shell","cmd":"sh"}"#,
        "slices.request_invalid",
    );
    refused(
        r#"{"v":1,"op":"close","slot":"01JFZ8D4X2K3M4N5P6Q7R8S9TV","user":"root"}"#,
        "slices.request_invalid",
    );
    let start_with_env = json!({"v": 1, "op": "start", "slot": ID, "kind": "job", "argv": ["/bin/true"],
                                "cwd": "/tmp", "environment": {"A": "1"}});
    refused(&start_with_env.to_string(), "slices.request_invalid");
    let long = format!(
        r#"{{"v":1,"op":"hello","x":"{}"}}"#,
        "x".repeat(1024 * 1024)
    );
    refused(&long, "slices.request_invalid");
}
