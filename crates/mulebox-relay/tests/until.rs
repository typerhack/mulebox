//! What the relay's `until` command writes and how the relay reads it (until.rs), one machine at a time;
//! several at once are switch.rs.

use std::fs;
use std::path::{Path, PathBuf};

use mulebox_relay::Error;
use mulebox_relay::until::{FILE, MAX_S, Told, end, ended, lock, nodes};

struct Dir(PathBuf);

impl Dir {
    fn path(&self) -> &Path {
        &self.0
    }
}

impl Drop for Dir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn dir() -> Dir {
    use std::sync::atomic::{AtomicU32, Ordering};
    static N: AtomicU32 = AtomicU32::new(0);
    let n = N.fetch_add(1, Ordering::Relaxed);
    let path = std::env::temp_dir().join(format!("mulebox-until-{}-{n}", std::process::id()));
    let _ = fs::remove_dir_all(&path);
    fs::create_dir_all(&path).unwrap();
    Dir(path)
}

fn tell(state: &Path, input: &str, now: i64) -> Result<Told, Error> {
    lock(state)?.tell(input, now)
}

fn set(state: &Path, input: &str, now: i64) -> Result<i64, Error> {
    match tell(state, input, now)? {
        Told::Until { until, .. } => Ok(until),
        other => panic!("{other:?}"),
    }
}

#[test]
fn no_file_never_ends() {
    let d = dir();
    assert!(!ended(d.path(), i64::MAX));
    assert_eq!(end(d.path()), None);
}

#[test]
fn a_time_set_ends_then() {
    let d = dir();
    assert_eq!(set(d.path(), "1000\n", 900).unwrap(), 1000);
    assert_eq!(end(d.path()), Some(1000));
    assert!(!ended(d.path(), 999));
    assert!(ended(d.path(), 1000));
}

#[test]
fn refuses_past_far_and_garbage() {
    let d = dir();
    assert!(set(d.path(), "900", 900).is_err());
    assert!(set(d.path(), &(900 + MAX_S + 1).to_string(), 900).is_err());
    assert!(set(d.path(), "soon", 900).is_err());
    assert!(!d.path().join(FILE).exists());
}

#[test]
fn nodes_keep_it_past_the_end_until_they_are_switched_off() {
    let d = dir();
    set(d.path(), "1000", 900).unwrap();
    assert_eq!(
        tell(d.path(), "nodes on\n", 900).unwrap(),
        Told::Nodes(true)
    );
    assert!(!ended(d.path(), 1000));
    let told = Told::Until {
        until: 1100,
        was: Some(1000),
        nodes: true,
    };
    assert_eq!(tell(d.path(), "1100", 1000).unwrap(), told);
    assert!(
        !ended(d.path(), 5000),
        "a time set meanwhile does not end it"
    );
    for _ in 0..2 {
        assert_eq!(
            tell(d.path(), "nodes off", 5000).unwrap(),
            Told::Nodes(false)
        );
    }
    assert!(ended(d.path(), 5000), "away mode's end counts again");
    assert!(tell(d.path(), "nodes maybe", 900).is_err());
}

#[test]
fn no_end_takes_the_time_away_and_leaves_the_nodes_mark() {
    let d = dir();
    tell(d.path(), "nodes on", 900).unwrap();
    for _ in 0..2 {
        set(d.path(), "1000", 900).unwrap();
        assert_eq!(tell(d.path(), "no end\n", 900).unwrap(), Told::NoEnd);
        assert_eq!(tell(d.path(), "no end", 900).unwrap(), Told::NoEnd);
        assert!(!d.path().join(FILE).exists());
    }
    assert!(nodes(d.path()));
    assert!(!ended(d.path(), i64::MAX));
}

#[test]
fn a_file_that_does_not_read_counts_as_ended() {
    let d = dir();
    fs::write(d.path().join(FILE), "x").unwrap();
    assert!(ended(d.path(), 0));
}

#[test]
fn back_undoes_the_change_it_names_and_no_other() {
    let d = dir();
    let back = |words: &str| tell(d.path(), words, 1000).unwrap();
    let said = |done, until| Told::Back {
        done,
        nodes: false,
        until,
    };
    assert_eq!(
        back("back 2000 off"),
        said(false, None),
        "no end is not the one asked for"
    );
    assert!(!d.path().join(FILE).exists());
    for (before, then) in [("1500", Some(1500)), ("no end", None), ("off", Some(1000))] {
        set(d.path(), "2000", 1000).unwrap();
        let left = back(&format!("back 2001 {before}"));
        assert_eq!(left, said(false, Some(2000)));
        assert_eq!(end(d.path()), Some(2000));
        assert_eq!(back("back 2000 2000"), said(true, Some(2000)), "only asks");
        let done = back(&format!("back 2000 {before}\n"));
        assert_eq!(done, said(true, then));
        assert_eq!(end(d.path()), then);
    }
    assert!(ended(d.path(), 1000), "`off` is reached at once");
    for wrong in [
        "back",
        "back 2000",
        "back 2000 soon",
        "back x off",
        "back 1 no",
    ] {
        assert_eq!(
            tell(d.path(), wrong, 1000).unwrap_err().code,
            "usage.invalid"
        );
    }
}

#[test]
fn back_to_off_stops_no_relay_that_nodes_need() {
    let d = dir();
    set(d.path(), "2000", 1000).unwrap();
    tell(d.path(), "nodes on", 1000).unwrap();
    let done = Told::Back {
        done: true,
        nodes: true,
        until: Some(1000),
    };
    assert_eq!(tell(d.path(), "back 2000 off", 1000).unwrap(), done);
    assert!(!ended(d.path(), i64::MAX));
}
