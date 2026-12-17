//! While a boosted slot waits for a core, the yielding slots are also capped to one core each;
//! once it waits no more and a core is idle, the cap lifts; with no boost there is no cap.

mod common;

use std::sync::{Arc, Mutex};

use common::{Fake, ID, ask, code, service};
use mulebox_slices::press::Gauge;
use mulebox_slices::service::Service;
use serde_json::json;

const OTHER: &str = "01JFZ8D4X2K3M4N5P6Q7R8S9TW";

/// The boosted slot's wait for a core and the node's idle cores, as the test sets them.
#[derive(Clone, Default)]
struct Readings(Arc<Mutex<(Option<f64>, Option<f64>)>>);

impl Readings {
    fn set(&self, waiting: f64, idle: f64) {
        *self.0.lock().unwrap() = (Some(waiting), Some(idle));
    }
}

impl Gauge for Readings {
    fn waiting_pct(&mut self, _slice: &str) -> Option<f64> {
        self.0.lock().unwrap().0
    }

    fn idle_cores(&mut self) -> Option<f64> {
        self.0.lock().unwrap().1
    }
}

fn send(s: &mut Service<Fake>, op: &str, slot: &str, level: &str) -> serde_json::Value {
    let line = json!({"v": 1, "op": op, "slot": slot, "level": level});
    let (reply, _) = ask(s, &line.to_string(), vec![]);
    assert_eq!(code(&reply), "ok", "{reply}");
    reply
}

/// The slot's last CPU cap.
fn cap(s: &Service<Fake>, slot: &str) -> String {
    let unit = &s.systemd().units[&format!("mulebox-{slot}.slice")];
    unit.properties
        .iter()
        .map(|p| format!("{p:?}"))
        .rfind(|p| p.starts_with("CpuQuotaPerSecUSec"))
        .unwrap_or_default()
}

const NONE: &str = "CpuQuotaPerSecUSec(18446744073709551615)";
const ONE_CORE: &str = "CpuQuotaPerSecUSec(1000000)";

#[test]
fn the_others_are_capped_while_the_boosted_slot_waits_and_freed_once_it_is_quiet() {
    let readings = Readings::default();
    let mut s = service().with_gauge(Box::new(readings.clone()));
    send(&mut s, "open", ID, "normal");
    send(&mut s, "open", OTHER, "normal");
    readings.set(44.0, 0.0);
    send(&mut s, "level", OTHER, "normal");
    assert_eq!(
        cap(&s, OTHER),
        NONE,
        "no boost: no cap, however long anything waits"
    );

    let reply = send(&mut s, "level", ID, "boosted");
    assert_eq!(reply["capped"], json!(true), "{reply}");
    assert_eq!(cap(&s, OTHER), ONE_CORE);
    assert_eq!(cap(&s, ID), NONE, "the boosted slot itself is never capped");

    readings.set(2.0, 0.3); // capped, it waits little, but no core is idle: kept
    send(&mut s, "level", OTHER, "normal");
    assert_eq!(cap(&s, OTHER), ONE_CORE);

    readings.set(0.0, 4.0); // quiet, cores idle: lifted
    let reply = send(&mut s, "level", OTHER, "normal");
    assert_eq!(reply["capped"], json!(false), "{reply}");
    assert_eq!(cap(&s, OTHER), NONE);
}

#[test]
fn the_cap_ends_with_the_boost() {
    let readings = Readings::default();
    let mut s = service().with_gauge(Box::new(readings.clone()));
    send(&mut s, "open", OTHER, "normal");
    send(&mut s, "open", ID, "boosted");
    readings.set(50.0, 0.0);
    send(&mut s, "level", ID, "boosted");
    assert_eq!(cap(&s, OTHER), ONE_CORE);
    send(&mut s, "level", ID, "normal");
    assert_eq!(
        cap(&s, OTHER),
        NONE,
        "back to normal, uncapped, while it still waits"
    );
}

#[test]
fn a_service_with_no_gauge_never_caps_and_says_it_can() {
    let mut s = service();
    send(&mut s, "open", OTHER, "normal");
    send(&mut s, "open", ID, "boosted");
    let reply = send(&mut s, "level", ID, "boosted");
    assert_eq!(reply["capped"], json!(false), "{reply}");
    assert_eq!(cap(&s, OTHER), NONE);
    let (hello, _) = ask(&mut s, r#"{"v":1,"op":"hello"}"#, vec![]);
    assert!(
        hello["features"]
            .as_array()
            .unwrap()
            .contains(&json!("press")),
        "{hello}"
    );
}
