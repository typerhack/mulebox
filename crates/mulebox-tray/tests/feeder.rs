//! The feed's program kept running, with a shell script in place of `mulebox`.

use std::path::PathBuf;
use std::time::Duration;

use mulebox_tray::feed::State;
use mulebox_tray::feeder::{Feeder, Heard, Pace};
use mulebox_tray::mulebox::Mulebox;

/// `lost` leaves room for a shell that is slow to start on a busy machine.
const PACE: Pace = Pace {
    first: Duration::from_millis(20),
    longest: Duration::from_millis(80),
    lost: Duration::from_millis(1000),
    hung: Duration::from_millis(3000),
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

    /// The process groups of the feeds that wrote theirs down.
    fn ids(&self) -> Vec<String> {
        let text = std::fs::read_to_string(self.folder.join("ids")).unwrap();
        text.lines().map(String::from).collect()
    }
}

/// Whether nothing of process group `id` runs any more, given a few seconds on a busy machine.
async fn ends(id: &str) -> bool {
    for _ in 0..100 {
        let alive = std::process::Command::new("kill")
            .args(["-0", "--", &format!("-{id}")])
            .output();
        if !alive.unwrap().status.success() {
            return true;
        }
        tokio::time::sleep(Duration::from_millis(30)).await;
    }
    false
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
    // Written by `cat` in one go: a shell's own printf may hand its lines over one by one.
    let script = r#"cat "$DIR/lines"; exec sleep 60"#;
    let fake = fake("burst", script);
    let lines = "{\"state\":\"idle\"}\n{\"state\":\"needs_you\"}\nbad\n{\"state\":\"running\"}\n";
    std::fs::write(fake.folder.join("lines"), lines).unwrap();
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
    assert!((3..=16).contains(&tried), "{tried} starts"); // 20, 40, 80, 80 ms apart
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
    assert_eq!(fake.ids().len(), 2);
    for id in fake.ids() {
        assert!(ends(&id).await, "{id} still runs");
    }
}

#[tokio::test]
async fn what_the_feed_started_is_stopped_even_when_it_missed_the_first_signal() {
    let script = r#"echo $$ >> "$DIR/ids"
        (trap '' TERM; echo '{"state":"idle"}'; sleep 60) & wait"#;
    let fake = fake("missed", script);
    let mut feeder = Feeder::new(PACE);
    feeder.next(&fake.mulebox).await;
    feeder.stop();
    assert_eq!(fake.ids().len(), 1);
    assert!(ends(&fake.ids()[0]).await, "its child still runs");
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

#[tokio::test]
async fn a_node_known_to_be_off_is_no_silence_though_nothing_answers() {
    let line = r#"{"state":"unreachable","look":"off","old":true}"#;
    let fake = fake("off", &format!("echo '{line}'; exec sleep 60"));
    let mut feeder = Feeder::new(PACE);
    assert_eq!(state(feeder.next(&fake.mulebox).await), Some(State::Off));
    let quiet = tokio::time::timeout(PACE.lost * 2, feeder.next(&fake.mulebox)).await;
    assert!(quiet.is_err(), "{quiet:?}");
}
