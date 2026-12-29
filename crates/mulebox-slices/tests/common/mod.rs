//! A fake systemd that keeps every unit it was asked to make, and a service around it.
#![allow(dead_code)] // each test file uses its own part of it

use std::collections::BTreeMap;
use std::fs::File;
use std::io::Write as _;
use std::os::fd::OwnedFd;

use mulebox_slices::config::Config;
use mulebox_slices::files::{FileFacts, FileType};
use mulebox_slices::service::{Peer, Service};
use mulebox_slices::systemd::{Failed, Property, Systemd, UnitState};
use serde_json::Value;

pub const OWNER: u32 = 1000;
pub const ID: &str = "01JFZ8D4X2K3M4N5P6Q7R8S9TV";
pub const LAUNCHER: &str = "/usr/local/lib/mulebox-slices/1.0.0/mulebox-slices";

#[derive(Default)]
pub struct Unit {
    pub active: String,
    pub properties: Vec<Property>,
}

#[derive(Default)]
pub struct Fake {
    pub units: BTreeMap<String, Unit>,
    /// Every call, as `<method> <unit>`.
    pub calls: Vec<String>,
    /// What `stop` answers instead of stopping.
    pub stop_says: Option<String>,
}

impl Systemd for Fake {
    fn start_transient(&mut self, unit: &str, properties: Vec<Property>) -> Result<(), Failed> {
        self.calls.push(format!("start {unit}"));
        if self.units.contains_key(unit) {
            return Err(format!("Unit {unit} was already loaded"));
        }
        let active = "active".to_owned();
        self.units
            .insert(unit.to_owned(), Unit { active, properties });
        Ok(())
    }

    fn set_properties(&mut self, unit: &str, properties: Vec<Property>) -> Result<(), Failed> {
        self.calls.push(format!("set {unit}"));
        let u = self.units.get_mut(unit).ok_or("Unit not loaded")?;
        u.properties.extend(properties);
        Ok(())
    }

    fn freeze(&mut self, unit: &str, on: bool) -> Result<(), Failed> {
        self.calls
            .push(format!("{} {unit}", if on { "freeze" } else { "thaw" }));
        Ok(())
    }

    fn stop(&mut self, unit: &str) -> Result<(), Failed> {
        self.calls.push(format!("stop {unit}"));
        if let Some(said) = &self.stop_says {
            return Err(said.clone());
        }
        self.units.remove(unit);
        Ok(())
    }

    fn reset_failed(&mut self, unit: &str) -> Result<(), Failed> {
        self.calls.push(format!("reset-failed {unit}"));
        self.units.remove(unit);
        Ok(())
    }

    fn list(&mut self) -> Result<Vec<UnitState>, Failed> {
        Ok(self
            .units
            .iter()
            .map(|(name, u)| UnitState {
                name: name.clone(),
                active: u.active.clone(),
                sub: "running".into(),
            })
            .collect())
    }
}

/// A file's facts as the service's own inspection gives them, but for its seals, which only
/// Linux has: a regular file counts as a memfd with every seal (`sealed`) or none (`unsealed`).
fn facts(fd: &OwnedFd, seals: bool) -> std::io::Result<FileFacts> {
    use std::os::unix::fs::FileTypeExt as _;
    let meta = File::from(fd.try_clone()?).metadata()?;
    let t = meta.file_type();
    let kind = if t.is_file() {
        FileType::Regular
    } else if t.is_dir() {
        FileType::Directory
    } else if t.is_fifo() {
        FileType::Pipe
    } else if t.is_socket() {
        FileType::Socket
    } else if t.is_char_device() || t.is_block_device() {
        FileType::Device
    } else {
        FileType::Other
    };
    let mode = rustix::fs::fcntl_getfl(fd)? & rustix::fs::OFlags::RWMODE;
    Ok(FileFacts {
        kind,
        bytes: meta.len(),
        writable: mode != rustix::fs::OFlags::RDONLY,
        sealed: t.is_file().then_some(seals),
    })
}

pub fn sealed(fd: &OwnedFd) -> std::io::Result<FileFacts> {
    facts(fd, true)
}

pub fn unsealed(fd: &OwnedFd) -> std::io::Result<FileFacts> {
    facts(fd, false)
}

pub fn service_with(inspect: mulebox_slices::files::Inspect) -> Service<Fake> {
    service_around(Fake::default(), inspect)
}

/// A service whose systemd answers every stop with this error.
pub fn service_that_cannot_stop(said: &str) -> Service<Fake> {
    let fake = Fake {
        stop_says: Some(said.into()),
        ..Fake::default()
    };
    service_around(fake, sealed)
}

fn service_around(fake: Fake, inspect: mulebox_slices::files::Inspect) -> Service<Fake> {
    let config = Config {
        owner_uid: OWNER,
        owner_gid: OWNER,
        protocols: vec![1],
    };
    Service::new(config, fake, LAUNCHER.into(), inspect)
}

pub fn service() -> Service<Fake> {
    service_with(sealed)
}

pub const OWNER_PEER: Peer = Peer {
    pid: 4242,
    uid: OWNER,
};

/// A file of `bytes` bytes, as the environment's memfd.
pub fn env_file(name: &str, bytes: usize) -> OwnedFd {
    let path = std::path::Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("env-{name}"));
    let mut file = File::create(&path).unwrap();
    file.write_all(&vec![b'x'; bytes]).unwrap();
    File::open(&path).unwrap().into()
}

/// A log file opened for writing, as the worker opens `out.log`.
pub fn output(name: &str) -> OwnedFd {
    let path = std::path::Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("out-{name}"));
    std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(path)
        .unwrap()
        .into()
}

/// The environment, stdout and stderr.
pub fn files(name: &str, env_bytes: usize) -> Vec<OwnedFd> {
    vec![env_file(name, env_bytes), output(name), output(name)]
}

/// Asks one line; the reply and the audit line.
pub fn ask(service: &mut Service<Fake>, line: &str, files: Vec<OwnedFd>) -> (Value, Option<Value>) {
    let answer = service.handle(OWNER_PEER, line, files);
    (answer.reply, answer.audit)
}

/// The refusal's code, or `ok` when it was not refused.
pub fn code(reply: &Value) -> &str {
    if reply["ok"] == true {
        "ok"
    } else {
        reply["code"].as_str().unwrap_or("")
    }
}

pub fn open(service: &mut Service<Fake>) {
    let (reply, _) = ask(
        service,
        &format!(r#"{{"v":1,"op":"open","slot":"{ID}","level":"normal"}}"#),
        vec![],
    );
    assert_eq!(code(&reply), "ok", "{reply}");
}

pub fn start_line(argv: &Value, cwd: &str, runtime_s: &Value) -> String {
    serde_json::json!({
        "v": 1, "op": "start", "slot": ID, "kind": "job",
        "argv": argv, "cwd": cwd, "runtime_s": runtime_s,
    })
    .to_string()
}
