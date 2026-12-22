//! The binary as a user runs it.

use std::os::unix::fs::PermissionsExt as _;
use std::process::Command;

fn relay(args: &[&str]) -> std::process::Output {
    Command::new(env!("CARGO_BIN_EXE_mulebox-relay"))
        .args(args)
        .output()
        .expect("the built binary runs")
}

fn text(bytes: &[u8]) -> String {
    String::from_utf8_lossy(bytes).into_owned()
}

#[test]
fn version_prints_the_repositorys_version() {
    let out = relay(&["--version"]);
    assert!(out.status.success());
    let want = format!(
        "mulebox-relay {}\n",
        include_str!("../../../VERSION").trim()
    );
    assert_eq!(text(&out.stdout), want);
}

#[test]
fn anything_else_is_a_usage_error() {
    let out = relay(&["nonsense"]);
    assert_eq!(out.status.code(), Some(2));
    assert!(text(&out.stderr).contains("usage"));
}

#[test]
fn a_home_is_added_once_listed_and_removed() {
    let dir = std::env::temp_dir().join(format!("mulebox-relay-cli-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o700)).unwrap();
    let state = dir.to_str().unwrap();
    let out = relay(&["--state", state, "home", "add", "home-a"]);
    assert!(out.status.success(), "{}", text(&out.stderr));
    let token = text(&out.stdout).trim().to_owned();
    assert!(token.starts_with("mbh1_") && token.len() == 69, "{token}");
    let file = std::fs::read_to_string(dir.join("homes.json")).unwrap();
    assert!(!file.contains(&token), "the token itself is never kept");
    let mode = std::fs::metadata(dir.join("homes.json"))
        .unwrap()
        .permissions()
        .mode();
    assert_eq!(mode & 0o777, 0o600);

    let again = relay(&["--state", state, "home", "add", "home-a"]);
    assert_eq!(again.status.code(), Some(1));
    assert!(text(&again.stderr).contains("[relay.home]"));
    let replaced = relay(&["--state", state, "home", "add", "home-a", "--replace"]);
    assert!(replaced.status.success());
    assert_ne!(text(&replaced.stdout).trim(), token);

    let listed = relay(&["--state", state, "home", "list", "--json"]);
    let value: serde_json::Value = serde_json::from_slice(&listed.stdout).unwrap();
    assert_eq!(value["homes"][0]["name"], "home-a");
    assert!(!text(&listed.stdout).contains("hash"));

    assert!(
        relay(&["--state", state, "home", "remove", "home-a"])
            .status
            .success()
    );
    let gone = relay(&["--state", state, "home", "remove", "home-a"]);
    assert_eq!(gone.status.code(), Some(1));
    std::fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_state_folder_open_to_others_is_refused() {
    let dir = std::env::temp_dir().join(format!("mulebox-relay-open-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o755)).unwrap();
    let out = relay(&["--state", dir.to_str().unwrap(), "home", "add", "home-a"]);
    assert_eq!(out.status.code(), Some(1));
    assert!(text(&out.stderr).contains("[relay.state]"));
    std::fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn settings_that_listen_beyond_loopback_are_refused() {
    let file = std::env::temp_dir().join(format!("mulebox-relay-{}.json", std::process::id()));
    std::fs::write(&file, r#"{"listen": "0.0.0.0:8478"}"#).unwrap();
    let out = relay(&["check", "--config", file.to_str().unwrap()]);
    assert_eq!(out.status.code(), Some(1));
    assert!(text(&out.stderr).contains("[relay.config]"));
    std::fs::write(&file, r#"{"listen": "127.0.0.1:8478"}"#).unwrap();
    let out = relay(&["check", "--config", file.to_str().unwrap()]);
    assert!(out.status.success());
    std::fs::remove_file(&file).unwrap();
}

#[test]
fn the_relay_stops_by_itself_once_its_time_is_reached() {
    let dir = std::env::temp_dir().join(format!("mulebox-relay-until-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o700)).unwrap();
    let state = dir.to_str().unwrap();
    let mut set = std::process::Command::new(env!("CARGO_BIN_EXE_mulebox-relay"))
        .args(["--state", state, "until"])
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    // Far enough ahead for a program just built to start on a busy machine.
    let soon = mulebox_relay::unix_now() + 6;
    std::io::Write::write_all(set.stdin.as_mut().unwrap(), soon.to_string().as_bytes()).unwrap();
    let out = set.wait_with_output().unwrap();
    assert!(out.status.success());
    assert!(text(&out.stdout).contains(&format!("\"until\":{soon}")));
    let config = dir.join("relay.json");
    std::fs::write(
        &config,
        format!(r#"{{"listen": "127.0.0.1:0", "state": "{state}", "status_file": null}}"#),
    )
    .unwrap();
    let started = std::time::Instant::now();
    let mut serve = std::process::Command::new(env!("CARGO_BIN_EXE_mulebox-relay"))
        .args(["serve", "--config", config.to_str().unwrap()])
        .stderr(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    let status = loop {
        if let Some(status) = serve.try_wait().unwrap() {
            break status;
        }
        if started.elapsed() > std::time::Duration::from_secs(20) {
            serve.kill().unwrap();
            panic!("the relay did not stop by itself");
        }
        std::thread::sleep(std::time::Duration::from_millis(200));
    };
    assert!(
        status.success(),
        "a clean stop, which systemd leaves stopped"
    );
    let mut said = String::new();
    std::io::Read::read_to_string(serve.stderr.as_mut().unwrap(), &mut said).unwrap();
    assert!(said.contains("away mode's time ended"), "{said}");
    std::fs::remove_dir_all(&dir).unwrap();
}
