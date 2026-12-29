//! Several machines switch one relay (until.rs): each change is one step under the folder's lock, and
//! a relay that ends holds it until it is gone. Every wait here has an end.

use std::io::Write as _;
use std::os::unix::fs::PermissionsExt as _;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Barrier;
use std::time::{Duration, Instant};

use mulebox_relay::unix_now;
use mulebox_relay::until::{self, Told};

struct Dir(PathBuf);

impl Drop for Dir {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn dir(name: &str) -> Dir {
    let path = std::env::temp_dir().join(format!("mulebox-switch-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&path);
    std::fs::create_dir_all(&path).unwrap();
    std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o700)).unwrap();
    Dir(path)
}

fn tell(state: &Path, words: &str) -> Told {
    until::lock(state).unwrap().tell(words, 1000).unwrap()
}

/// A relay's process, stopped however the test ends.
struct Relay(Child);

impl Drop for Relay {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn relay(args: &[&str]) -> Relay {
    Relay(
        Command::new(env!("CARGO_BIN_EXE_mulebox-relay"))
            .args(args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .unwrap(),
    )
}

impl Relay {
    /// Whether it ended well within `limit`; `None` when it still runs.
    fn ended(&mut self, limit: Duration) -> Option<bool> {
        let started = Instant::now();
        loop {
            if let Some(status) = self.0.try_wait().unwrap() {
                return Some(status.success());
            }
            if started.elapsed() > limit {
                return None;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
    }
}

/// `mulebox-relay --state <dir> until`, given `words`.
fn say(state: &Path, words: &str) -> Relay {
    let mut made = relay(&["--state", state.to_str().unwrap(), "until"]);
    let mut stdin = made.0.stdin.take().unwrap();
    writeln!(stdin, "{words}").unwrap();
    made
}

fn answer(mut said: Relay) -> serde_json::Value {
    assert_eq!(said.ended(Duration::from_secs(20)), Some(true));
    serde_json::from_reader(said.0.stdout.take().unwrap()).unwrap()
}

#[test]
fn another_machines_switch_is_never_undone() {
    let d = dir("race");
    for round in 0..200u64 {
        tell(&d.0, "2000");
        let both = Barrier::new(2);
        std::thread::scope(|s| {
            s.spawn(|| {
                both.wait();
                tell(&d.0, "back 2000 off")
            });
            s.spawn(|| {
                both.wait();
                spin(round % 40 * 10); // from within its look to after its write
                tell(&d.0, "3000")
            });
        });
        assert_eq!(until::end(&d.0), Some(3000), "round {round}");
    }
}

fn spin(micros: u64) {
    let started = Instant::now();
    while started.elapsed() < Duration::from_micros(micros) {
        std::hint::spin_loop();
    }
}

/// The relay sees its end, and the end is taken away before it has the lock: it must not stop.
#[test]
fn a_relay_never_stops_on_an_end_that_was_moved() {
    let d = dir("moved");
    let clock = tokio::runtime::Builder::new_current_thread()
        .enable_time()
        .build()
        .unwrap();
    for round in 0..1000u64 {
        std::fs::write(d.0.join(until::FILE), "2000").unwrap();
        let both = Barrier::new(2);
        std::thread::scope(|s| {
            s.spawn(|| {
                both.wait();
                spin(round % 50);
                tell(&d.0, "no end")
            });
            let relay = async {
                let ends = until::reached(d.0.clone());
                tokio::time::timeout(Duration::from_millis(3), ends).await
            };
            both.wait();
            if let Ok(held) = clock.block_on(relay) {
                assert!(held.is_some());
                assert!(until::ended(&d.0, unix_now()), "round {round}");
            }
        });
    }
}

#[test]
fn a_change_waits_for_the_one_before_it() {
    let d = dir("wait");
    tell(&d.0, "2000");
    let held = until::lock(&d.0).unwrap();
    let mut said = say(&d.0, "back 2000 no end");
    assert_eq!(said.ended(Duration::from_millis(700)), None);
    assert_eq!(until::end(&d.0), Some(2000), "nothing is written meanwhile");
    held.tell("3000", 1000).unwrap();
    drop(held);
    assert_eq!(
        answer(said)["back"],
        false,
        "it looks only once it has the lock"
    );
    assert_eq!(until::end(&d.0), Some(3000));
}

#[tokio::test]
async fn a_relay_at_its_end_looks_again_under_the_lock_and_then_keeps_it() {
    let d = dir("end");
    let held = until::lock(&d.0).unwrap();
    held.tell("2000", 1000).unwrap(); // long past by the clock
    let relay = tokio::spawn(until::reached(d.0.clone()));
    tokio::time::sleep(Duration::from_millis(300)).await;
    assert!(!relay.is_finished(), "it waits for the change under way");
    held.tell("no end", 1000).unwrap();
    drop(held);
    tokio::time::sleep(Duration::from_millis(500)).await;
    assert!(!relay.is_finished(), "the switch was seen: it runs on");
    relay.abort();

    tell(&d.0, "2000");
    let ends = tokio::time::timeout(Duration::from_secs(5), until::reached(d.0.clone()));
    let kept = ends.await.expect("it ends").expect("with the lock");
    let mut said = say(&d.0, "no end");
    assert_eq!(said.ended(Duration::from_millis(500)), None);
    assert!(
        d.0.join(until::FILE).exists(),
        "a switch waits until it is gone"
    );
    drop(kept);
    assert!(answer(said)["until"].is_null());
    assert!(!d.0.join(until::FILE).exists());
}

#[tokio::test]
async fn a_folder_it_cannot_read_keeps_no_relay_running_and_no_change_is_said_done() {
    let d = dir("shut");
    std::fs::set_permissions(&d.0, std::fs::Permissions::from_mode(0o000)).unwrap();
    let ends = tokio::time::timeout(Duration::from_secs(5), until::reached(d.0.clone())).await;
    let refused = until::lock(&d.0).is_err();
    std::fs::set_permissions(&d.0, std::fs::Permissions::from_mode(0o700)).unwrap();
    // Root reads it all the same, and then finds no end there.
    assert_eq!(ends.is_ok_and(|held| held.is_none()), refused);
    assert!(until::lock(&d.0.join("none")).is_err());
}

#[test]
fn back_to_off_stops_the_relay_and_the_answers_say_what_is_so() {
    let d = dir("off");
    let state = d.0.to_str().unwrap();
    let config = d.0.join("relay.json");
    let text = format!(r#"{{"listen": "127.0.0.1:0", "state": "{state}", "status_file": null}}"#);
    std::fs::write(&config, text).unwrap();
    let mut serve = relay(&["serve", "--config", config.to_str().unwrap()]);
    let asked = unix_now() + 3600;
    let told = answer(say(&d.0, &asked.to_string()));
    let want = serde_json::json!({"until": asked, "was": null, "nodes": false, "can": ["back"]});
    assert_eq!(told, want);
    let left = answer(say(&d.0, &format!("back {} off", asked + 1)));
    let want = serde_json::json!({"back": false, "nodes": false, "until": asked});
    assert_eq!(left, want);
    assert_eq!(serve.ended(Duration::from_secs(1)), None);
    let done = answer(say(&d.0, &format!("back {asked} off")));
    assert_eq!(
        (&done["back"], &done["nodes"]),
        (&true.into(), &false.into())
    );
    assert!(done["until"].as_i64().unwrap() < asked);
    let clean = serve.ended(Duration::from_secs(20));
    assert_eq!(
        clean,
        Some(true),
        "a clean stop, which systemd leaves stopped"
    );
    let again = answer(say(&d.0, "no end"));
    assert!(again["until"].is_null(), "its lock went with it");
}
