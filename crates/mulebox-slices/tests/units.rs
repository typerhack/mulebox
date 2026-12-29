//! What the service makes in systemd, against a fake: fixed properties, the owner's identity,
//! no `Environment=` ever, the launcher first, and an audit line that keeps the job's words out.

mod common;

use common::{
    ID, LAUNCHER, OWNER, ask, code, files, open, service, service_that_cannot_stop, start_line,
};
use mulebox_slices::systemd::Property;
use serde_json::json;

/// Property names a unit of the service's must never have: each would put the job's secrets, or
/// another identity, where any local user reads them.
const FORBIDDEN: &[&str] = &[
    "Environment",
    "EnvironmentFiles",
    "PassEnvironment",
    "UnsetEnvironment",
    "SetCredential",
    "LoadCredential",
    "SetCredentialEncrypted",
    "DynamicUser",
    "SupplementaryGroups",
    "AmbientCapabilities",
    "ExecStart",
];

fn started(kind: &str, slot: &str, unit: &str) -> Vec<Property> {
    let mut s = service();
    let (reply, _) = ask(
        &mut s,
        &json!({"v": 1, "op": "open", "slot": slot, "level": "normal"}).to_string(),
        vec![],
    );
    assert_eq!(code(&reply), "ok", "{reply}");
    let line = json!({"v": 1, "op": "start", "slot": slot, "kind": kind,
                      "argv": ["/home/alice/.mulebox/job.sh", "--token", "s3cret"],
                      "cwd": "/home/alice/work", "runtime_s": 600});
    let (reply, _) = ask(&mut s, &line.to_string(), files(kind, 64));
    assert_eq!(reply["unit"], unit, "{reply}");
    s.into_systemd().units.remove(unit).unwrap().properties
}

#[test]
fn no_unit_has_an_environment() {
    let runner_unit = "mulebox-listen-build\\x2d1.service";
    for (kind, slot, unit) in [
        ("job", ID, format!("mulebox-job-{ID}.service")),
        ("run", ID, format!("mulebox-run-{ID}.service")),
        ("listen", "build-1", runner_unit.to_owned()),
    ] {
        let properties = started(kind, slot, &unit);
        let names: Vec<&str> = properties.iter().map(Property::name).collect();
        for forbidden in FORBIDDEN {
            assert!(!names.contains(forbidden), "{unit} has {forbidden}");
        }
        assert!(
            names.iter().all(|n| !n.contains("Environment")),
            "{names:?}"
        );
    }
}

/// Every property a service unit may have: nothing capability- or group-related beyond `User=`
/// and `Group=`, and `NoNewPrivileges` deliberately absent (the owner's decision).
const ALLOWED: &[&str] = &[
    "Description",
    "Slice",
    "User",
    "Group",
    "ExecStartEx",
    "WorkingDirectory",
    "KillMode",
    "TimeoutStopUSec",
    "RuntimeMaxUSec",
    "StandardInputFileDescriptor",
    "StandardOutputFileDescriptor",
    "StandardErrorFileDescriptor",
];

#[test]
fn a_unit_has_only_the_allowed_properties() {
    for (kind, slot, unit) in [
        ("job", ID, format!("mulebox-job-{ID}.service")),
        (
            "listen",
            "build-1",
            "mulebox-listen-build\\x2d1.service".to_owned(),
        ),
    ] {
        let properties = started(kind, slot, &unit);
        for p in &properties {
            assert!(ALLOWED.contains(&p.name()), "{unit} has {}", p.name());
        }
        let users = properties
            .iter()
            .filter(|p| matches!(p, Property::User(_) | Property::Group(_)));
        assert_eq!(users.count(), 2);
    }
}

#[test]
fn the_command_reaches_systemd_literally() {
    let mut s = service();
    open(&mut s);
    let words = json!(["/home/alice/job.sh", "%h", "$HOME", "%%", "$$"]);
    let line = start_line(&words, "/home/alice/work", &json!(null));
    assert_eq!(code(&ask(&mut s, &line, files("literal", 1)).0), "ok");
    let unit = &s.systemd().units[&format!("mulebox-job-{ID}.service")];
    let Some(Property::ExecStart(argv)) =
        unit.properties.iter().find(|p| p.name() == "ExecStartEx")
    else {
        panic!("no command")
    };
    assert_eq!(argv[3..], ["/home/alice/job.sh", "%h", "$HOME", "%%", "$$"]);
}

#[test]
fn a_unit_runs_as_the_owner_through_the_launcher() {
    let properties = started("job", ID, &format!("mulebox-job-{ID}.service"));
    let find = |name: &str| properties.iter().find(|p| p.name() == name);
    assert!(matches!(find("User"), Some(Property::User(u)) if *u == OWNER.to_string()));
    assert!(matches!(find("Group"), Some(Property::Group(g)) if *g == OWNER.to_string()));
    assert!(
        matches!(find("Slice"), Some(Property::Slice(s)) if *s == format!("mulebox-{ID}.slice"))
    );
    assert!(matches!(
        find("KillMode"),
        Some(Property::KillMode("control-group"))
    ));
    assert!(matches!(
        find("TimeoutStopUSec"),
        Some(Property::TimeoutStopUSec(10_000_000))
    ));
    assert!(matches!(
        find("RuntimeMaxUSec"),
        Some(Property::RuntimeMaxUSec(600_000_000))
    ));
    assert!(
        matches!(find("WorkingDirectory"), Some(Property::WorkingDirectory(d)) if d == "/home/alice/work")
    );
    let Some(Property::ExecStart(argv)) = find("ExecStartEx") else {
        panic!("no command")
    };
    assert_eq!(
        argv[..4],
        [LAUNCHER, "exec-env", "--", "/home/alice/.mulebox/job.sh"]
    );
    for stdio in [
        "StandardInputFileDescriptor",
        "StandardOutputFileDescriptor",
        "StandardErrorFileDescriptor",
    ] {
        assert!(find(stdio).is_some(), "{stdio}");
    }
}

#[test]
fn the_audit_keeps_the_command_past_its_first_word_out() {
    let mut s = service();
    open(&mut s);
    let line = start_line(
        &json!(["/bin/job.sh", "--token", "s3cret"]),
        "/tmp",
        &json!(null),
    );
    let (reply, audit) = ask(&mut s, &line, files("audit", 8));
    assert_eq!(code(&reply), "ok", "{reply}");
    let audit = audit.unwrap();
    assert_eq!(audit["command"], "/bin/job.sh");
    assert_eq!(audit["unit"], format!("mulebox-job-{ID}.service"));
    assert_eq!(audit["outcome"], "done");
    assert!(!audit.to_string().contains("s3cret"));
}

#[test]
fn a_boost_weighs_the_slots_slice() {
    let mut s = service();
    open(&mut s);
    let (reply, audit) = ask(
        &mut s,
        &json!({"v": 1, "op": "level", "slot": ID, "level": "boosted"}).to_string(),
        vec![],
    );
    assert_eq!(code(&reply), "ok", "{reply}");
    assert_eq!(audit.unwrap()["op"], "level boosted");
    let slice = &s.systemd().units[&format!("mulebox-{ID}.slice")];
    let weights: Vec<String> = slice.properties.iter().map(|p| format!("{p:?}")).collect();
    assert!(
        weights.ends_with(&[
            "CpuWeight(10000)".into(),
            "IoWeight(10000)".into(),
            format!("CpuQuotaPerSecUSec({})", u64::MAX),
        ]),
        "{weights:?}"
    );
    let (reply, _) = ask(&mut s, r#"{"v":1,"op":"share","weight":50}"#, vec![]);
    assert_eq!(
        code(&reply),
        "slices.systemd",
        "mulebox.slice is the install's, absent from the fake"
    );
}

#[test]
fn close_stops_the_slots_units_and_its_slice() {
    let mut s = service();
    open(&mut s);
    let line = start_line(&json!(["/bin/true"]), "/tmp", &json!(null));
    assert_eq!(code(&ask(&mut s, &line, files("close", 1)).0), "ok");
    let (reply, _) = ask(
        &mut s,
        &json!({"v": 1, "op": "close", "slot": ID}).to_string(),
        vec![],
    );
    assert_eq!(
        reply["closed"],
        json!([
            format!("mulebox-job-{ID}.service"),
            format!("mulebox-{ID}.slice")
        ])
    );
    assert!(s.systemd().units.is_empty());
    let (reply, _) = ask(
        &mut s,
        &json!({"v": 1, "op": "close", "slot": ID}).to_string(),
        vec![],
    );
    assert_eq!(reply["closed"], json!([]), "closing twice is no error");
}

#[test]
fn a_unit_that_ended_just_before_its_stop_is_closed_and_another_failure_is_said() {
    let close = json!({"v": 1, "op": "close", "slot": ID}).to_string();
    let mut gone = service_that_cannot_stop("org.freedesktop.systemd1.NoSuchUnit: not loaded");
    open(&mut gone);
    assert_eq!(code(&ask(&mut gone, &close, vec![]).0), "ok");
    let mut late = service_that_cannot_stop("org.freedesktop.DBus.Error.NoReply: late");
    open(&mut late);
    assert_ne!(code(&ask(&mut late, &close, vec![]).0), "ok");
}

#[test]
fn hello_and_list_change_nothing_and_are_not_audited() {
    let mut s = service();
    let (reply, audit) = ask(&mut s, r#"{"v":1,"op":"hello"}"#, vec![]);
    assert_eq!(
        (reply["protocols"].clone(), reply["owner_uid"].clone()),
        (json!([1]), json!(OWNER))
    );
    assert!(
        reply["features"]
            .as_array()
            .unwrap()
            .contains(&json!("exec-env"))
    );
    assert!(audit.is_none());
    open(&mut s);
    let (reply, audit) = ask(&mut s, r#"{"v":1,"op":"list"}"#, vec![]);
    assert_eq!(reply["units"][0]["slot"], ID);
    assert!(audit.is_none());
}
