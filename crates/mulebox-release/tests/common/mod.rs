//! The upgrader in a folder of its own, with a key made here and a stand-in service, shared by
//! the upgrade tests. The gateway starts installed by hand; the slices service not installed.

#![allow(dead_code)]

use std::cell::{Cell, RefCell};
use std::fs;
use std::path::PathBuf;

use mulebox_release::keys::TrustedKey;
use mulebox_release::layout::{Layout, Program};
use mulebox_release::service::Service;
use mulebox_release::upgrade::{self, GATEWAY, Outcome, Report, SLICES, UPGRADER};
use mulebox_release::version::Version;
use mulebox_release::{sha256_hex, signature};

pub const TARGET: &str = "x86_64-unknown-linux-musl";

/// A service that restarts and holds, unless told to fail once (any unit, or one unit).
pub struct Fake {
    pub restarts: Cell<u32>,
    pub fail_once: Cell<bool>,
    pub fail_unit: Cell<Option<&'static str>>,
    pub units: RefCell<Vec<String>>,
}

impl Service for Fake {
    fn restart(&self, unit: &str) -> Result<(), String> {
        self.restarts.set(self.restarts.get() + 1);
        self.units.borrow_mut().push(unit.to_owned());
        Ok(())
    }
    fn steady(&self, unit: &str) -> Result<(), String> {
        if self.fail_unit.get() == Some(unit) {
            self.fail_unit.set(None);
            return Err(format!("{unit} crashed"));
        }
        if self.fail_once.replace(false) {
            return Err("it crashed".into());
        }
        Ok(())
    }
}

pub fn fake() -> Fake {
    Fake {
        restarts: Cell::new(0),
        fail_once: Cell::new(false),
        fail_unit: Cell::new(None),
        units: RefCell::new(Vec::new()),
    }
}

pub struct World {
    _dir: PathBuf,
    pub layout: Layout,
    pub staged: PathBuf,
    key: Vec<u8>,
    public: &'static [u8],
}

pub fn world(name: &str) -> World {
    let dir = std::env::temp_dir().join(format!("mbr-{name}-{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(dir.join("bin")).unwrap();
    fs::create_dir_all(dir.join("sbin")).unwrap();
    fs::create_dir_all(dir.join("staged")).unwrap();
    let (key, public) = signature::generate().unwrap();
    fs::write(dir.join("bin/mulebox-gateway"), b"by hand").unwrap();
    World {
        layout: Layout {
            gateway: Program {
                name: GATEWAY,
                lib: dir.join("lib"),
                link: dir.join("bin/mulebox-gateway"),
                unit: "mulebox-gateway.service",
            },
            slices: Program {
                name: SLICES,
                lib: dir.join("slices-lib"),
                link: dir.join("sbin/mulebox-slices"),
                unit: "mulebox-slices.service",
            },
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
    pub fn keys(&self) -> Vec<TrustedKey> {
        vec![TrustedKey {
            name: "test",
            public: self.public,
        }]
    }

    /// Stages release `version` with `binary` as its gateway, signed with the world's key.
    pub fn stage(&self, version: &str, binary: &[u8]) {
        self.stage_files(version, &[(GATEWAY, binary)]);
    }

    /// Stages release `version` holding each `(program, binary)`, signed with the world's key.
    pub fn stage_files(&self, version: &str, programs: &[(&str, &[u8])]) {
        let files: Vec<String> = programs
            .iter()
            .map(|(p, b)| {
                format!(
                    r#"{{"program":"{p}","target":"{TARGET}","sha256":"{}"}}"#,
                    sha256_hex(b)
                )
            })
            .collect();
        let manifest = format!(
            r#"{{"format":1,"version":"{version}","tag":"v{version}","commit":"{}","files":[{}]}}"#,
            "a".repeat(40),
            files.join(",")
        );
        fs::write(self.staged.join("manifest.json"), &manifest).unwrap();
        fs::write(
            self.staged.join("manifest.sig"),
            signature::sign(manifest.as_bytes(), &self.key).unwrap(),
        )
        .unwrap();
        for (program, binary) in programs {
            fs::write(self.staged.join(program), binary).unwrap();
        }
    }

    /// The whole report.
    pub fn run_all(&self, service: &Fake) -> Result<Report, upgrade::Failure> {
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

    /// What became of the gateway.
    pub fn run(&self, service: &Fake) -> Result<Outcome, upgrade::Failure> {
        self.run_all(service)
            .map(|r| r.of(GATEWAY).cloned().expect("the gateway in the report"))
    }

    pub fn installed(&self) -> Vec<u8> {
        fs::read(&self.layout.gateway.link).unwrap()
    }

    pub fn installed_slices(&self) -> Vec<u8> {
        fs::read(&self.layout.slices.link).unwrap()
    }
}

/// Stages a release with an upgrader too.
pub fn stage_both(w: &World, version: &str, gateway: &[u8], upgrader: &[u8]) {
    w.stage_files(version, &[(GATEWAY, gateway), (UPGRADER, upgrader)]);
}
