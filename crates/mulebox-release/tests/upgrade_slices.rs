//! The upgrader's second program, the slices service (docs/design.md, A boost that reaches every
//! part of a job, Upgrades): upgraded alone or beside the gateway, each switched back alone.

mod common;

use std::fs;

use common::{World, fake, world};
use mulebox_release::upgrade::{GATEWAY, Outcome, SLICES};

/// The slices service as the one-time install leaves it: its version's folder, the link and a
/// state with no version before.
fn install_slices(w: &World, version: &str) {
    let folder = w.layout.slices.lib.join(version);
    fs::create_dir_all(&folder).unwrap();
    fs::write(folder.join(SLICES), format!("slices {version}")).unwrap();
    std::os::unix::fs::symlink(folder.join(SLICES), &w.layout.slices.link).unwrap();
    fs::write(
        w.layout.slices.lib.join("state.json"),
        format!(r#"{{"current":"{version}","previous":null}}"#),
    )
    .unwrap();
}

fn upgraded(from: &str, to: &str) -> Outcome {
    Outcome::Upgraded {
        from: from.into(),
        to: to.into(),
    }
}

#[test]
fn slices_alone_are_upgraded_with_no_gateway_staged() {
    let w = world("slices-alone");
    fs::remove_file(&w.layout.gateway.link).unwrap();
    install_slices(&w, "1.140.0");
    // The release has a gateway, but the client stages only what is installed.
    w.stage_files("1.141.0", &[(SLICES, b"slices 1.141.0")]);
    let service = fake();
    let report = w.run_all(&service).unwrap();
    assert_eq!(report.0, vec![(SLICES, upgraded("1.140.0", "1.141.0"))]);
    assert!(report.changed());
    assert_eq!(report.words(), "mulebox-slices 1.140.0 -> 1.141.0");
    assert_eq!(w.installed_slices(), b"slices 1.141.0");
    assert_eq!(*service.units.borrow(), ["mulebox-slices.service"]);
    assert!(!w.layout.gateway.lib.exists());
    let state = fs::read_to_string(w.layout.slices.lib.join("state.json")).unwrap();
    assert!(state.contains(r#""previous":"1.140.0""#), "{state}");
}

#[test]
fn both_are_upgraded_the_gateway_first() {
    let w = world("slices-both");
    install_slices(&w, "1.140.0");
    w.stage_files(
        "1.141.0",
        &[(GATEWAY, b"gateway 1.141.0"), (SLICES, b"slices 1.141.0")],
    );
    let service = fake();
    let report = w.run_all(&service).unwrap();
    assert_eq!(
        report.0,
        vec![
            (GATEWAY, upgraded("before", "1.141.0")),
            (SLICES, upgraded("1.140.0", "1.141.0")),
        ]
    );
    assert_eq!(
        *service.units.borrow(),
        ["mulebox-gateway.service", "mulebox-slices.service"]
    );
    assert_eq!(w.installed(), b"gateway 1.141.0");
    assert_eq!(w.installed_slices(), b"slices 1.141.0");
    // Again: nothing changes, and the words say so for each.
    let again = w.run_all(&fake()).unwrap();
    assert!(!again.changed());
    assert_eq!(
        again.words(),
        "mulebox-gateway already 1.141.0; mulebox-slices already 1.141.0"
    );
}

#[test]
fn slices_not_steady_go_back_alone_and_the_gateway_stays_upgraded() {
    let w = world("slices-back");
    install_slices(&w, "1.140.0");
    w.stage_files(
        "1.141.0",
        &[(GATEWAY, b"gateway 1.141.0"), (SLICES, b"slices 1.141.0")],
    );
    let service = fake();
    service.fail_unit.set(Some("mulebox-slices.service"));
    let failed = w.run_all(&service).unwrap_err();
    assert!(!failed.refused);
    assert!(
        failed.message.contains("mulebox-gateway before -> 1.141.0")
            && failed.message.contains(
                "mulebox-slices: mulebox-slices.service crashed; switched back to 1.140.0"
            ),
        "{}",
        failed.message
    );
    assert_eq!(w.installed(), b"gateway 1.141.0");
    assert_eq!(w.installed_slices(), b"slices 1.140.0");
    // The upgrader is replaced only once nothing failed.
    assert!(!w.layout.upgrader.exists());
    // The next run tries the slices again and leaves the gateway as it is.
    let report = w.run_all(&fake()).unwrap();
    assert_eq!(
        report.0,
        vec![
            (GATEWAY, Outcome::Already("1.141.0".into())),
            (SLICES, upgraded("1.140.0", "1.141.0")),
        ]
    );
}

#[test]
fn slices_older_than_installed_refuse_the_whole_run() {
    let w = world("slices-older");
    install_slices(&w, "1.141.0");
    w.stage_files(
        "1.140.0",
        &[(GATEWAY, b"gateway 1.140.0"), (SLICES, b"slices 1.140.0")],
    );
    let refused = w.run_all(&fake()).unwrap_err();
    assert!(
        refused.refused && refused.message.contains("older") && refused.message.contains(SLICES),
        "{}",
        refused.message
    );
    assert_eq!(w.installed(), b"by hand");
    assert_eq!(w.installed_slices(), b"slices 1.141.0");
}

#[test]
fn slices_not_signed_as_they_are_are_refused_with_nothing_changed() {
    let w = world("slices-tamper");
    install_slices(&w, "1.140.0");
    w.stage_files(
        "1.141.0",
        &[(GATEWAY, b"gateway 1.141.0"), (SLICES, b"slices 1.141.0")],
    );
    fs::write(w.staged.join(SLICES), b"a job's own program").unwrap();
    assert!(w.run_all(&fake()).unwrap_err().refused);
    // Signed by a key this upgrader does not know.
    let other = world("slices-other");
    other.stage_files("1.141.0", &[(SLICES, b"slices 1.141.0")]);
    for f in ["manifest.json", "manifest.sig", SLICES] {
        fs::copy(other.staged.join(f), w.staged.join(f)).unwrap();
    }
    let refused = w.run_all(&fake()).unwrap_err();
    assert!(refused.refused && refused.message.contains("does not trust"));
    assert_eq!(w.installed(), b"by hand");
    assert_eq!(w.installed_slices(), b"slices 1.140.0");
}

#[test]
fn a_release_without_slices_leaves_them_as_they_are() {
    let w = world("slices-none");
    install_slices(&w, "1.140.0");
    w.stage("1.141.0", b"gateway 1.141.0");
    let report = w.run_all(&fake()).unwrap();
    assert_eq!(
        report.of(SLICES),
        Some(&Outcome::NotInRelease {
            current: Some("1.140.0".into())
        })
    );
    assert!(
        report
            .words()
            .ends_with("mulebox-slices left at 1.140.0: not in this release")
    );
    assert_eq!(w.installed_slices(), b"slices 1.140.0");
    // With only the slices installed, a release with none of them is refused.
    fs::remove_file(&w.layout.gateway.link).unwrap();
    w.stage("1.142.0", b"gateway 1.142.0");
    let refused = w.run_all(&fake()).unwrap_err();
    assert!(refused.refused && refused.message.contains("has no mulebox-slices"));
}
