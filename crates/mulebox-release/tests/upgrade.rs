//! The upgrader in a folder of its own, with a key made here and a stand-in service: what it
//! installs, refuses and switches back (docs/design.md, Upgrading the gateway with no password).

use std::cell::Cell;
use std::fs;
use std::path::{Path, PathBuf};

use mulebox_release::keys::TrustedKey;
use mulebox_release::layout::Layout;
use mulebox_release::service::Service;
use mulebox_release::upgrade::{self, Outcome};
use mulebox_release::version::Version;
use mulebox_release::{sha256_hex, signature};

const TARGET: &str = "x86_64-unknown-linux-musl";

struct Fake {
    restarts: Cell<u32>,
    fail_once: Cell<bool>,
}

impl Service for Fake {
    fn restart(&self) -> Result<(), String> {
        self.restarts.set(self.restarts.get() + 1);
        Ok(())
    }
    fn steady(&self) -> Result<(), String> {
        if self.fail_once.replace(false) {
            return Err("it crashed".into());
        }
        Ok(())
    }
}

struct World {
    _dir: PathBuf,
    layout: Layout,
    staged: PathBuf,
    key: Vec<u8>,
    public: &'static [u8],
}

fn world(name: &str) -> World {
    let dir = std::env::temp_dir().join(format!("mbr-{name}-{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(dir.join("bin")).unwrap();
    fs::create_dir_all(dir.join("staged")).unwrap();
    let (key, public) = signature::generate().unwrap();
    fs::write(dir.join("bin/mulebox-gateway"), b"by hand").unwrap();
    World {
        layout: Layout {
            lib: dir.join("lib"),
            link: dir.join("bin/mulebox-gateway"),
            upgrader: dir.join("bin/mulebox-gateway-upgrade"),
            conf: dir.join("conf"),
            sudoers: dir.join("sudoers"),
        },
        staged: dir.join("staged"),
        _dir: dir,
        key,
        public: Box::leak(public.into_boxed_slice()),
    }
}

impl World {
    fn keys(&self) -> Vec<TrustedKey> {
        vec![TrustedKey {
            name: "test",
            public: self.public,
        }]
    }

    /// Stages release `version` with `binary` as its gateway, signed with the world's key.
    fn stage(&self, version: &str, binary: &[u8]) {
        let manifest = format!(
            r#"{{"format":1,"version":"{version}","tag":"v{version}","commit":"{}","files":[{{"program":"mulebox-gateway","target":"{TARGET}","sha256":"{}"}}]}}"#,
            "a".repeat(40),
            sha256_hex(binary)
        );
        fs::write(self.staged.join("manifest.json"), &manifest).unwrap();
        fs::write(
            self.staged.join("manifest.sig"),
            signature::sign(manifest.as_bytes(), &self.key).unwrap(),
        )
        .unwrap();
        fs::write(self.staged.join("mulebox-gateway"), binary).unwrap();
    }

    fn run(&self, service: &Fake) -> Result<Outcome, upgrade::Failure> {
        upgrade::run(
            &self.layout,
            &self.staged,
            &self.keys(),
            TARGET,
            Version::parse("0.0.1").unwrap(),
            service,
            &mut |_| {},
        )
    }

    fn installed(&self) -> Vec<u8> {
        fs::read(&self.layout.link).unwrap()
    }
}

fn fake() -> Fake {
    Fake {
        restarts: Cell::new(0),
        fail_once: Cell::new(false),
    }
}

#[test]
fn a_signed_newer_release_is_installed_and_the_hand_installed_one_kept() {
    let w = world("install");
    w.stage("1.76.0", b"gateway 1.76.0");
    let service = fake();
    assert_eq!(
        w.run(&service).unwrap(),
        Outcome::Upgraded {
            from: "before".into(),
            to: "1.76.0".into()
        }
    );
    assert_eq!(w.installed(), b"gateway 1.76.0");
    assert!(
        fs::symlink_metadata(&w.layout.link)
            .unwrap()
            .file_type()
            .is_symlink()
    );
    assert_eq!(
        fs::read(w.layout.lib.join("before/mulebox-gateway")).unwrap(),
        b"by hand"
    );
    assert_eq!(service.restarts.get(), 1);
    // The same again changes nothing and restarts nothing.
    assert_eq!(w.run(&service).unwrap(), Outcome::Already("1.76.0".into()));
    assert_eq!(service.restarts.get(), 1);
}

#[test]
fn older_releases_are_refused_and_the_one_before_is_kept() {
    let w = world("older");
    for v in ["1.76.0", "1.77.0", "1.78.0"] {
        w.stage(v, v.as_bytes());
        w.run(&fake()).unwrap();
    }
    w.stage("1.77.0", b"1.77.0");
    let refused = w.run(&fake()).unwrap_err();
    assert!(
        refused.refused && refused.message.contains("older"),
        "{}",
        refused.message
    );
    assert_eq!(w.installed(), b"1.78.0");
    let mut kept: Vec<String> = fs::read_dir(&w.layout.lib)
        .unwrap()
        .flatten()
        .filter(|e| e.path().is_dir())
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .collect();
    kept.sort();
    assert_eq!(kept, ["1.77.0", "1.78.0"]);
}

#[test]
fn anything_not_signed_as_it_is_is_refused_with_nothing_changed() {
    let w = world("tamper");
    w.stage("1.76.0", b"genuine");
    w.run(&fake()).unwrap();
    // A swapped binary.
    w.stage("1.77.0", b"genuine 1.77");
    fs::write(w.staged.join("mulebox-gateway"), b"a job's own program").unwrap();
    assert!(w.run(&fake()).unwrap_err().refused);
    // A changed manifest.
    w.stage("1.77.0", b"genuine 1.77");
    let m = fs::read_to_string(w.staged.join("manifest.json"))
        .unwrap()
        .replace("1.77.0", "1.99.0");
    fs::write(w.staged.join("manifest.json"), m).unwrap();
    assert!(w.run(&fake()).unwrap_err().refused);
    // Signed by a key this upgrader does not know.
    let other = world("other");
    other.stage("1.77.0", b"genuine 1.77");
    for f in ["manifest.json", "manifest.sig", "mulebox-gateway"] {
        fs::copy(other.staged.join(f), w.staged.join(f)).unwrap();
    }
    assert!(
        w.run(&fake())
            .unwrap_err()
            .message
            .contains("does not trust")
    );
    // A link where a file should be.
    w.stage("1.77.0", b"genuine 1.77");
    fs::remove_file(w.staged.join("mulebox-gateway")).unwrap();
    std::os::unix::fs::symlink(Path::new("/etc/hosts"), w.staged.join("mulebox-gateway")).unwrap();
    assert!(w.run(&fake()).unwrap_err().refused);
    assert_eq!(w.installed(), b"genuine");
}

#[test]
fn a_release_for_another_target_is_refused() {
    let w = world("target");
    w.stage("1.76.0", b"genuine");
    let refused = upgrade::run(
        &w.layout,
        &w.staged,
        &w.keys(),
        "aarch64-unknown-linux-musl",
        Version::parse("0.0.1").unwrap(),
        &fake(),
        &mut |_| {},
    )
    .unwrap_err();
    assert!(refused.refused && refused.message.contains("aarch64"));
}

#[test]
fn a_service_that_does_not_hold_gets_the_version_before_back() {
    let w = world("back");
    w.stage("1.76.0", b"good");
    w.run(&fake()).unwrap();
    w.stage("1.77.0", b"bad");
    let service = fake();
    service.fail_once.set(true);
    let failed = w.run(&service).unwrap_err();
    assert!(
        !failed.refused && failed.message.contains("switched back to 1.76.0"),
        "{}",
        failed.message
    );
    assert_eq!(w.installed(), b"good");
    assert_eq!(service.restarts.get(), 2);
}

#[test]
fn the_compiled_keys_are_the_ones_made_for_it() {
    let ids: Vec<String> = mulebox_release::keys::TRUSTED
        .iter()
        .map(|k| signature::key_id(k.public))
        .collect();
    assert_eq!(ids, ["cbcce507a0af1ace", "6453c7c66018334f"]);
}

#[test]
fn a_manifest_as_tools_sign_release_writes_it_is_read() {
    // Made by tools/sign_release.py's `manifest` (tests/test_sign_release.py keeps it so).
    let bytes = include_bytes!("data/manifest-from-python.json");
    let m = mulebox_release::manifest::Manifest::parse(bytes).unwrap();
    assert_eq!(m.version, "1.76.0");
    let entry = m.entry("mulebox-gateway", TARGET).unwrap();
    assert_eq!(entry.sha256, sha256_hex(b"gateway"));
}

/// Stages a release with an upgrader too.
fn stage_both(w: &World, version: &str, gateway: &[u8], upgrader: &[u8]) {
    let manifest = format!(
        r#"{{"format":1,"version":"{version}","tag":"v{version}","commit":"{}","files":[{{"program":"mulebox-gateway","target":"{TARGET}","sha256":"{}"}},{{"program":"mulebox-gateway-upgrade","target":"{TARGET}","sha256":"{}"}}]}}"#,
        "a".repeat(40),
        sha256_hex(gateway),
        sha256_hex(upgrader)
    );
    fs::write(w.staged.join("manifest.json"), &manifest).unwrap();
    fs::write(
        w.staged.join("manifest.sig"),
        signature::sign(manifest.as_bytes(), &w.key).unwrap(),
    )
    .unwrap();
    fs::write(w.staged.join("mulebox-gateway"), gateway).unwrap();
    fs::write(w.staged.join("mulebox-gateway-upgrade"), upgrader).unwrap();
}

#[test]
fn a_first_run_never_goes_below_the_upgraders_own_version() {
    let w = world("floor");
    w.stage("1.76.0", b"old but signed");
    let refused = upgrade::run(
        &w.layout,
        &w.staged,
        &w.keys(),
        TARGET,
        Version::parse("1.77.0").unwrap(),
        &fake(),
        &mut |_| {},
    )
    .unwrap_err();
    assert!(
        refused.refused && refused.message.contains("older"),
        "{}",
        refused.message
    );
    assert_eq!(w.installed(), b"by hand");
}

#[test]
fn a_state_that_cannot_be_read_refuses() {
    let w = world("state");
    fs::create_dir_all(&w.layout.lib).unwrap();
    fs::write(w.layout.lib.join("state.json"), b"{not json").unwrap();
    w.stage("1.76.0", b"genuine");
    assert!(w.run(&fake()).unwrap_err().refused);
    assert_eq!(w.installed(), b"by hand");
}

#[test]
fn nothing_installed_is_not_a_first_install() {
    let w = world("none");
    fs::remove_file(&w.layout.link).unwrap();
    w.stage("1.76.0", b"genuine");
    assert!(
        w.run(&fake())
            .unwrap_err()
            .message
            .contains("no gateway is installed")
    );
}

#[test]
fn a_changed_upgrader_is_refused_before_anything_changes() {
    let w = world("selfbad");
    stage_both(&w, "1.76.0", b"gateway", b"upgrader");
    fs::write(w.staged.join("mulebox-gateway-upgrade"), b"a job's own").unwrap();
    assert!(w.run(&fake()).unwrap_err().refused);
    assert_eq!(w.installed(), b"by hand");
    assert!(!w.layout.upgrader.exists());
}

#[test]
fn the_same_version_again_finishes_upgrading_the_upgrader() {
    let w = world("selfagain");
    w.stage("1.76.0", b"gateway");
    w.run(&fake()).unwrap();
    assert!(!w.layout.upgrader.exists());
    stage_both(&w, "1.76.0", b"gateway", b"upgrader");
    assert_eq!(w.run(&fake()).unwrap(), Outcome::Already("1.76.0".into()));
    assert_eq!(fs::read(&w.layout.upgrader).unwrap(), b"upgrader");
}

#[test]
fn a_failed_upgrade_leaves_the_version_before_as_current() {
    let w = world("stateback");
    w.stage("1.76.0", b"good");
    w.run(&fake()).unwrap();
    w.stage("1.77.0", b"bad");
    let service = fake();
    service.fail_once.set(true);
    w.run(&service).unwrap_err();
    // The next run tries 1.77.0 again rather than calling it done.
    assert_eq!(
        w.run(&fake()).unwrap(),
        Outcome::Upgraded {
            from: "1.76.0".into(),
            to: "1.77.0".into()
        }
    );
}
