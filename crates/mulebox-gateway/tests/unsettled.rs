//! A relay whose lock could not be set to what was last said of it (always.rs, `settle_all`): kept shut, and told,
//! until it can be, while the others go on.

mod common;

use std::os::unix::fs::PermissionsExt as _;
use std::path::Path;
use std::sync::atomic::Ordering;
use std::time::Duration;

use common::fake::{fake, service};
use common::{HOME_TOKEN, TempStore, device_key, pair, status};
use mulebox_gateway::relays::{self, FIRST};
use mulebox_gateway::{always, now, relay_link};
use mulebox_relay::token;
use serde_json::Value;

/// A folder nothing can be removed from, until it is dropped.
struct Sealed<'a>(&'a Path);

impl<'a> Sealed<'a> {
    fn new(folder: &'a Path) -> Self {
        std::fs::set_permissions(folder, std::fs::Permissions::from_mode(0o500)).unwrap();
        assert!(
            std::fs::write(folder.join("probe"), "").is_err(),
            "root writes anywhere: run this test as another user"
        );
        Self(folder)
    }
}

impl Drop for Sealed<'_> {
    fn drop(&mut self) {
        let _ = std::fs::set_permissions(self.0, std::fs::Permissions::from_mode(0o700));
    }
}

async fn until(t: &TempStore, done: impl Fn(&Value) -> bool) -> Value {
    for _ in 0..240 {
        let said = status(&t.open(), now());
        if done(&said) {
            return said;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    panic!("not in time: {}", status(&t.open(), now()));
}

#[tokio::test(flavor = "multi_thread")]
async fn a_lock_that_cannot_be_taken_away_opens_nothing_and_stops_no_other() {
    let (main, travel) = (fake(2, None, false).await, fake(2, None, false).await);
    let t = TempStore::new();
    let store = t.open();
    pair(&store, "alice-laptop", &device_key(), now());
    relay_link::set(&store, &main.url, HOME_TOKEN, "test", now()).unwrap();
    let line = format!("mbh1_{}", token::hash("travel"));
    let config = relays::to_add(&store, Some("travel"), &travel.url, &line, now()).unwrap();
    let id = relays::add(&store, &config, "test", now()).unwrap();
    always::on(&store, &id, "test", now()).unwrap();
    // An older gateway shut all it knew of; the first was opened again since.
    let said = r#"{"at":1,"event":"away_off","by":"home"}"#;
    store.append_line("audit.jsonl", said).unwrap();
    always::on(&store, FIRST, "test", now()).unwrap();
    drop(store);
    let folder = t.dir.join("relays").join(&id);
    let sealed = Sealed::new(&folder);
    service(&t);
    let said = until(&t, |s| s["relays"][0]["service"]["connected"] == true).await;
    let row = &said["relays"][1];
    assert_eq!(row["away"], false, "{row}");
    assert!(
        row["broken"].as_str().unwrap().contains("last said"),
        "{row}"
    );
    tokio::time::sleep(Duration::from_millis(1500)).await;
    assert_eq!(travel.lines.load(Ordering::SeqCst), 0);
    assert!(
        always::open_again(&t.dir, now())
            .unwrap()
            .iter()
            .all(|l| !l.contains("travel"))
    );

    // Once it can be, it is settled with no restart: shut, as was said, and to be opened again.
    drop(sealed);
    let said = until(&t, |s| s["relays"][1]["broken"].is_null()).await;
    assert_eq!(said["relays"][1]["away"], false);
    assert!(!folder.join(always::FILE).exists() && !t.dir.join(always::UNSETTLED).exists());
    assert_eq!(travel.lines.load(Ordering::SeqCst), 0);
    always::on(&t.open(), &id, "test", now()).unwrap();
    until(&t, |s| s["relays"][1]["service"]["connected"] == true).await;
}
