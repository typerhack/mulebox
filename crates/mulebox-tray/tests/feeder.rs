//! The feed's program kept running, with a shell script in place of `mulebox`.

use std::path::PathBuf;
use std::time::Duration;

use mulebox_tray::feed::State;
use mulebox_tray::feeder::{Feeder, Heard, Pace};
use mulebox_tray::mulebox::Mulebox;

const PACE: Pace = Pace {
    first: Duration::from_millis(20),
    longest: Duration::from_millis(80),
    lost: Duration::from_millis(400),
    hung: Duration::from_millis(1500),
};

struct Fake {
    folder: PathBuf,
    mulebox: Mulebox,
}

/// `script` is given the arguments `mulebox` would be, and its folder as `$DIR`.
fn fake(name: &str, script: &str) -> Fake {
    let folder = std::env::temp_dir().join(format!("mulebox-tray-{name}-{}", std::process::id()));
    std::fs::create_dir_all(&folder).unwrap();
    let text = format!(
        "DIR='{}'\necho \"$@\" >> \"$DIR/runs\"\n{script}\n",
        folder.display()
    );
    std::fs::write(folder.join("fake"), text).unwrap();
    let path = folder.join("fake").display().to_string();
    let mulebox = Mulebox::new(vec!["/bin/sh".into(), path]).unwrap();
    Fake { folder, mulebox }
}

impl Fake {
    fn runs(&self) -> Vec<String> {
        let text = std::fs::read_to_string(self.folder.join("runs")).unwrap_or_default();
        text.lines().map(String::from).collect()
    }
}

impl Drop for Fake {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.folder);
    }
}

fn state(heard: Heard) -> Option<State> {
    match heard {
        Heard::Said(said) => Some(said.state),
        Heard::Silence => None,
    }
}

#[tokio::test]
async fn a_feed_that_ends_is_started_again_and_a_bad_line_is_passed_over() {
    let script = r#"echo 'not json'; echo '{"state":"running"}'"#;
    let fake = fake("ends", script);
    let mut feeder = Feeder::new(PACE);
    for _ in 0..3 {
        assert_eq!(
            state(feeder.next(&fake.mulebox).await),
            Some(State::Running)
        );
    }
    assert_eq!(fake.runs(), ["status --bar --menu --follow"; 3]);
}

#[tokio::test]
async fn of_lines_that_came_together_only_the_newest_is_shown() {
    let script = r#"printf '{"state":"idle"}\n{"state":"needs_you"}\nbad\n{"state":"running"}\n'
        exec sleep 60"#;
    let fake = fake("burst", script);
    let mut feeder = Feeder::new(PACE);
    assert_eq!(
        state(feeder.next(&fake.mulebox).await),
        Some(State::Running)
    );
    let more = tokio::time::timeout(PACE.lost, feeder.next(&fake.mulebox)).await;
    assert!(more.is_err(), "{more:?}");
}

#[tokio::test]
async fn with_nothing_heard_it_says_so_once_and_goes_on_trying() {
    let fake = fake("down", r#"[ -e "$DIR/up" ] && echo '{"state":"idle"}'"#);
    let mut feeder = Feeder::new(PACE);
    assert_eq!(feeder.next(&fake.mulebox).await, Heard::Silence);
    let tried = fake.runs().len();
    assert!((3..=8).contains(&tried), "{tried} starts"); // 20, 40, 80, 80 ms apart
    std::fs::write(fake.folder.join("up"), "").unwrap();
    assert_eq!(state(feeder.next(&fake.mulebox).await), Some(State::Idle));
}

#[tokio::test]
async fn a_program_that_is_not_there_is_silence_too() {
    let mulebox = Mulebox::new(vec!["/no/such/mulebox".into()]).unwrap();
    assert_eq!(Feeder::new(PACE).next(&mulebox).await, Heard::Silence);
    assert!(Mulebox::new(Vec::new()).is_none());
}

#[tokio::test]
async fn a_quiet_feed_that_runs_is_left_alone_until_it_must_hang() {
    let fake = fake("hangs", r#"echo '{"state":"idle"}'; exec sleep 60"#);
    let mut feeder = Feeder::new(PACE);
    assert_eq!(state(feeder.next(&fake.mulebox).await), Some(State::Idle));
    let quiet = tokio::time::timeout(PACE.lost * 2, feeder.next(&fake.mulebox)).await;
    assert!(quiet.is_err(), "{quiet:?}");
    assert_eq!(fake.runs().len(), 1);
    while state(feeder.next(&fake.mulebox).await).is_none() {}
    assert_eq!(fake.runs().len(), 2);
}

#[tokio::test]
async fn refresh_asks_at_once_and_stops_the_old_feed_with_what_it_started() {
    let script = r#"echo $$ >> "$DIR/ids"; echo '{"state":"idle"}'; sleep 60; echo late"#;
    let fake = fake("refresh", script);
    let mut feeder = Feeder::new(PACE);
    feeder.next(&fake.mulebox).await;
    feeder.refresh();
    feeder.next(&fake.mulebox).await;
    feeder.stop();
    tokio::time::sleep(Duration::from_millis(300)).await;
    let ids = std::fs::read_to_string(fake.folder.join("ids")).unwrap();
    assert_eq!(ids.lines().count(), 2);
    for id in ids.lines() {
        let group = format!("-{id}");
        let alive = std::process::Command::new("kill")
            .args(["-0", "--", &group])
            .output();
        assert!(!alive.unwrap().status.success(), "{id} still runs");
    }
}

#[tokio::test]
async fn a_feed_that_dies_after_its_old_facts_each_time_ends_as_silence() {
    let fake = fake("old", r#"echo '{"state":"running","old":true}'"#);
    let mut feeder = Feeder::new(PACE);
    assert_eq!(
        state(feeder.next(&fake.mulebox).await),
        Some(State::Running)
    );
    let mut last = Some(State::Running);
    let until = tokio::time::Instant::now() + PACE.lost * 2;
    while last.is_some() && tokio::time::Instant::now() < until {
        last = state(feeder.next(&fake.mulebox).await);
    }
    assert_eq!(last, None);
    let more = tokio::time::timeout(PACE.lost, feeder.next(&fake.mulebox)).await;
    assert!(
        more.is_err(),
        "old facts drew over the unreachable icon: {more:?}"
    );
}
