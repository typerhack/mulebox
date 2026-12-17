//! While a slot is boosted every other slot yields (systemd's idle CPU weight), and the others
//! come back to normal once no slot is boosted: by a level, or by closing the boosted slot.

mod common;

use common::{Fake, ID, ask, code, service};
use mulebox_slices::service::Service;
use serde_json::json;

const OTHER: &str = "01JFZ8D4X2K3M4N5P6Q7R8S9TW";

fn send(s: &mut Service<Fake>, op: &str, slot: &str, level: Option<&str>) {
    let mut line = json!({"v": 1, "op": op, "slot": slot});
    if let Some(level) = level {
        line["level"] = json!(level);
    }
    let (reply, _) = ask(s, &line.to_string(), vec![]);
    assert_eq!(code(&reply), "ok", "{reply}");
}

/// The slot's last weights, as `(cpu, io)`.
fn weights(s: &Service<Fake>, slot: &str) -> (String, String) {
    let unit = &s.systemd().units[&format!("mulebox-{slot}.slice")];
    let mut cpu = String::new();
    let mut io = String::new();
    for p in &unit.properties {
        let p = format!("{p:?}");
        if p.starts_with("CpuWeight") {
            cpu = p;
        } else if p.starts_with("IoWeight") {
            io = p;
        }
    }
    (cpu, io)
}

fn w(cpu: u64, io: u64) -> (String, String) {
    (format!("CpuWeight({cpu})"), format!("IoWeight({io})"))
}

#[test]
fn a_boost_makes_the_other_slots_yield_and_normal_brings_them_back() {
    let mut s = service();
    send(&mut s, "open", ID, Some("normal"));
    send(&mut s, "open", OTHER, Some("normal"));
    send(&mut s, "level", ID, Some("boosted"));
    assert_eq!(weights(&s, ID), w(10_000, 10_000));
    assert_eq!(weights(&s, OTHER), w(0, 1), "idle while another is boosted");
    send(&mut s, "level", OTHER, Some("normal")); // the worker's every round: still yielding
    assert_eq!(weights(&s, OTHER), w(0, 1));
    send(&mut s, "level", ID, Some("normal"));
    assert_eq!(weights(&s, ID), w(100, 100));
    assert_eq!(weights(&s, OTHER), w(100, 100));
}

#[test]
fn closing_the_boosted_slot_brings_the_others_back() {
    let mut s = service();
    send(&mut s, "open", ID, Some("boosted"));
    send(&mut s, "open", OTHER, Some("normal"));
    assert_eq!(
        weights(&s, OTHER),
        w(0, 1),
        "opened while another is boosted"
    );
    send(&mut s, "close", ID, None);
    assert_eq!(weights(&s, OTHER), w(100, 100));
}

#[test]
fn a_slot_opened_boosted_makes_those_open_yield() {
    let mut s = service();
    send(&mut s, "open", OTHER, Some("normal"));
    send(&mut s, "open", ID, Some("boosted"));
    assert_eq!(weights(&s, OTHER), w(0, 1));
    let (reply, _) = ask(&mut s, r#"{"v":1,"op":"hello"}"#, vec![]);
    assert!(
        reply["features"]
            .as_array()
            .unwrap()
            .contains(&json!("yield")),
        "{reply}"
    );
}
