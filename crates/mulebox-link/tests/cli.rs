//! The binary as `mulebox remote pair` runs it on the dev machine.

use std::io::Write as _;
use std::os::unix::fs::PermissionsExt;
use std::process::{Command, Stdio};

use mulebox_tls::{Algorithm, Key};

fn link(args: &[&str], stdin: &str) -> std::process::Output {
    let mut child = Command::new(env!("CARGO_BIN_EXE_mulebox-link"))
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

#[test]
fn version_prints_the_repositorys_version() {
    let out = link(&["--version"], "");
    assert!(out.status.success());
    let want = format!("mulebox-link {}\n", include_str!("../../../VERSION").trim());
    assert_eq!(String::from_utf8_lossy(&out.stdout), want);
}

#[test]
fn a_key_is_made_in_its_file_and_only_its_public_half_is_printed() {
    let dir = std::env::temp_dir().join(format!("mulebox-link-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("device.key");
    let out = link(&["key", "--out", path.to_str().unwrap()], "");
    assert!(out.status.success(), "{out:?}");
    let reply: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    let pem = std::fs::read_to_string(&path).unwrap();
    assert!(!String::from_utf8_lossy(&out.stdout).contains("PRIVATE"));
    let key = Key::from_pem(&pem, Algorithm::Ed25519).unwrap();
    assert_eq!(reply["algorithm"], "ed25519");
    assert_eq!(reply["fingerprint"], key.fingerprint().text());
    assert_eq!(reply["short"], key.fingerprint().short());
    assert_eq!(
        reply["public_key"],
        mulebox_common::hex::encode(key.public().bits())
    );
    let mode = std::fs::metadata(&path).unwrap().permissions().mode() & 0o777;
    assert_eq!(mode, 0o600);
    // Never over a key already there.
    let again = link(&["key", "--out", path.to_str().unwrap()], "");
    assert_eq!(again.status.code(), Some(1));
    assert_eq!(std::fs::read_to_string(&path).unwrap(), pem);
    std::fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_qr_code_is_drawn_for_the_text_on_stdin() {
    let out = link(&["qr"], "otpauth://totp/mulebox:build-1?secret=GEZDGNBV\n");
    assert!(out.status.success());
    let picture = String::from_utf8(out.stdout).unwrap();
    let lines: Vec<&str> = picture.lines().collect();
    assert!(lines.len() > 10, "{picture}");
    assert!(
        lines
            .iter()
            .all(|l| l.chars().count() == lines[0].chars().count())
    );
    assert_eq!(link(&["qr"], "").status.code(), Some(1));
    assert_eq!(link(&["qr"], &"x".repeat(2000)).status.code(), Some(1));
}

#[test]
fn anything_else_is_a_usage_error() {
    for args in [&[][..], &["key"], &["serve"]] {
        assert_eq!(link(args, "").status.code(), Some(2), "{args:?}");
    }
}
