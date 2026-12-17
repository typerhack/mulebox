//! The service's decisions: who may call, what each request becomes in systemd, and the audit.
//! What is open is what systemd has loaded, so a restarted service, or one upgraded, knows the
//! slots at once. Its one state of its own is which slots are boosted: while any is, every other
//! slot yields (systemd.rs, `YIELD_CPU`). The worker sends each slot's level every round, so a
//! restarted service has it back within one.

use std::collections::BTreeSet;
use std::os::fd::OwnedFd;

use serde_json::{Value, json};

use crate::audit::{self, Entry};
use crate::config::Config;
use crate::error::code;
use crate::files::{self, Inspect};
use crate::names::{PARENT, Slot};
use crate::protocol::{self, Level, Request, Start};
use crate::systemd::{BOOSTED, NORMAL, Property, Systemd, UnitState, YIELD_CPU, YIELD_IO};
use crate::unit;
use crate::{FEATURES, Refusal};

/// At most this many slots' slices at once.
pub const MAX_SLOTS: usize = 64;

/// The caller, by `SO_PEERCRED`.
#[derive(Debug, Clone, Copy)]
pub struct Peer {
    pub pid: i32,
    pub uid: u32,
}

/// The reply to send, and the audit line to write, if any.
#[derive(Debug)]
pub struct Answer {
    pub reply: Value,
    pub audit: Option<Value>,
}

pub struct Service<S> {
    config: Config,
    systemd: S,
    /// This program, the launcher every unit starts with (`exec-env`).
    launcher: String,
    inspect: Inspect,
    /// The slices of the slots boosted now.
    boosted: BTreeSet<String>,
}

fn refused(r: &Refusal) -> Value {
    json!({"ok": false, "code": r.code, "message": r.message})
}

#[allow(clippy::needless_pass_by_value)] // used as `map_err`
fn systemd_failed(e: String) -> Refusal {
    Refusal::new(code::SYSTEMD, format!("systemd: {e}"))
}

impl<S: Systemd> Service<S> {
    pub fn new(config: Config, systemd: S, launcher: String, inspect: Inspect) -> Self {
        Self {
            config,
            systemd,
            launcher,
            inspect,
            boosted: BTreeSet::new(),
        }
    }

    /// The systemd it speaks to (the tests' fake).
    pub fn systemd(&self) -> &S {
        &self.systemd
    }

    /// The systemd it spoke to, once done.
    pub fn into_systemd(self) -> S {
        self.systemd
    }

    /// `None` for the owner; for anyone else the refusal to send before closing.
    #[must_use]
    pub fn admit(&self, peer: Peer) -> Option<Answer> {
        if peer.uid == self.config.owner_uid {
            return None;
        }
        let r = Refusal::new(
            code::NOT_OWNER,
            "only the node's owner may ask mulebox-slices",
        );
        Some(Answer {
            reply: refused(&r),
            audit: Some(audit::line(
                peer.pid,
                peer.uid,
                &Entry::default(),
                Some(r.code),
            )),
        })
    }

    /// Answers one request line from an admitted peer, with the files that came with it.
    pub fn handle(&mut self, peer: Peer, line: &str, files: Vec<OwnedFd>) -> Answer {
        let request = match protocol::parse(line, &self.config.protocols) {
            Ok(r) => r,
            Err(r) => {
                let (op, slot) = protocol::peek(line);
                let entry = Entry {
                    op: op.as_deref(),
                    slot: slot.as_deref(),
                    ..Entry::default()
                };
                return Answer {
                    reply: refused(&r),
                    audit: Some(audit::line(peer.pid, peer.uid, &entry, Some(r.code))),
                };
            }
        };
        let (op, slot, unit, command) = audit::describe(&request);
        let changes = !matches!(request, Request::Hello | Request::List);
        let result = self.run(request, files);
        let refusal = result.as_ref().err().map(|r| r.code);
        let audit = (changes || refusal.is_some()).then(|| {
            let entry = Entry {
                op: Some(op),
                slot: slot.as_deref(),
                unit: unit.as_deref(),
                command: command.as_deref(),
            };
            audit::line(peer.pid, peer.uid, &entry, refusal)
        });
        let reply = match result {
            Ok(mut reply) => {
                reply["ok"] = json!(true);
                reply
            }
            Err(r) => refused(&r),
        };
        Answer { reply, audit }
    }

    fn run(&mut self, request: Request, files: Vec<OwnedFd>) -> Result<Value, Refusal> {
        match request {
            Request::Hello => Ok(json!({
                "service": "mulebox-slices",
                "version": mulebox_common::VERSION,
                "protocols": self.config.protocols,
                "features": FEATURES,
                "owner_uid": self.config.owner_uid,
                "max_slots": MAX_SLOTS,
            })),
            Request::List => Ok(json!({"units": self.units()?.iter().map(|u| json!({
                "unit": u.name, "active": u.active, "sub": u.sub,
                "slot": Slot::of_unit(&u.name).map(|s| s.as_str().to_owned()),
            })).collect::<Vec<_>>()})),
            Request::Open { slot, level } => self.open(&slot, level),
            Request::Level { slot, level } => {
                let slice = self.loaded_slice(&slot)?;
                self.mark(&slice, level)?;
                Ok(json!({"slice": slice, "yielding": !self.boosted.is_empty()
                    && !self.boosted.contains(&slice)}))
            }
            Request::Share { weight } => {
                self.weigh(PARENT, (weight, weight))?;
                Ok(json!({"slice": PARENT}))
            }
            Request::Freeze { slot, on } => {
                let slice = self.loaded_slice(&slot)?;
                self.systemd.freeze(&slice, on).map_err(systemd_failed)?;
                Ok(json!({"slice": slice, "frozen": on}))
            }
            Request::Close { slot } => self.close(&slot),
            Request::Start(start) => self.start(start, files),
        }
    }

    fn units(&mut self) -> Result<Vec<UnitState>, Refusal> {
        let units = self.systemd.list().map_err(systemd_failed)?;
        Ok(units
            .into_iter()
            .filter(|u| Slot::of_unit(&u.name).is_some())
            .collect())
    }

    fn loaded_slice(&mut self, slot: &Slot) -> Result<String, Refusal> {
        let slice = slot.slice();
        if self.units()?.iter().any(|u| u.name == slice) {
            Ok(slice)
        } else {
            Err(Refusal::new(
                code::NO_SLOT,
                format!("no open slot {}", slot.as_str()),
            ))
        }
    }

    fn weigh(&mut self, unit: &str, (cpu, io): (u64, u64)) -> Result<(), Refusal> {
        let properties = vec![Property::CpuWeight(cpu), Property::IoWeight(io)];
        self.systemd
            .set_properties(unit, properties)
            .map_err(systemd_failed)
    }

    /// A slot's weights now: boosted, yielding to a boosted one, or normal.
    fn weights(&self, slice: &str) -> (u64, u64) {
        if self.boosted.contains(slice) {
            (BOOSTED, BOOSTED)
        } else if self.boosted.is_empty() {
            (NORMAL, NORMAL)
        } else {
            (YIELD_CPU, YIELD_IO)
        }
    }

    /// Takes a slot's level and weighs it; when the boosted set changes, every slot.
    fn mark(&mut self, slice: &str, level: Level) -> Result<(), Refusal> {
        let changed = if level == Level::Boosted {
            self.boosted.insert(slice.to_owned())
        } else {
            self.boosted.remove(slice)
        };
        if changed {
            self.reweigh()
        } else {
            self.weigh(slice, self.weights(slice))
        }
    }

    /// Every loaded slot's slice at its weights, forgetting boosts of slots gone.
    fn reweigh(&mut self) -> Result<(), Refusal> {
        let slices: Vec<String> = self
            .units()?
            .into_iter()
            .filter(|u| Slot::of_unit(&u.name).is_some_and(|s| s.slice() == u.name))
            .map(|u| u.name)
            .collect();
        self.boosted.retain(|b| slices.contains(b));
        for slice in &slices {
            self.weigh(slice, self.weights(slice))?;
        }
        Ok(())
    }

    fn open(&mut self, slot: &Slot, level: Level) -> Result<Value, Refusal> {
        let slice = slot.slice();
        let units = self.units()?;
        if units.iter().any(|u| u.name == slice) {
            self.mark(&slice, level)?;
            return Ok(json!({"slice": slice, "made": false}));
        }
        if units
            .iter()
            .filter(|u| Slot::of_unit(&u.name).is_some_and(|s| s.slice() == u.name))
            .count()
            >= MAX_SLOTS
        {
            return Err(Refusal::new(
                code::TOO_MANY,
                format!("at most {MAX_SLOTS} slots are open at once: close one first"),
            ));
        }
        let boosted = level == Level::Boosted;
        if boosted {
            self.boosted.insert(slice.clone());
        }
        let properties = unit::slice(slot, self.weights(&slice));
        self.systemd
            .start_transient(&slice, properties)
            .map_err(systemd_failed)?;
        if boosted && self.boosted.len() == 1 {
            self.reweigh()?; // the first boost: the others yield
        }
        Ok(json!({"slice": slice, "made": true}))
    }

    fn close(&mut self, slot: &Slot) -> Result<Value, Refusal> {
        let units = self.units()?;
        let mut closed = Vec::new();
        for service in slot.services() {
            let Some(unit) = units.iter().find(|u| u.name == service) else {
                continue;
            };
            if unit.active != "failed" && unit.active != "inactive" {
                self.systemd.stop(&service).map_err(systemd_failed)?;
            }
            // A failed unit stays loaded until its result is forgotten; the worker read it.
            let _ = self.systemd.reset_failed(&service);
            closed.push(service);
        }
        let slice = slot.slice();
        if units.iter().any(|u| u.name == slice) {
            self.systemd.stop(&slice).map_err(systemd_failed)?;
            closed.push(slice.clone());
        }
        if self.boosted.remove(&slice) {
            self.reweigh()?; // the last boost gone: the others back to normal
        }
        Ok(json!({"closed": closed}))
    }

    fn start(&mut self, start: Start, files: Vec<OwnedFd>) -> Result<Value, Refusal> {
        let files = files::check(files, self.inspect)?;
        let slice = self.loaded_slice(&start.slot)?;
        let unit = start.slot.service(start.kind)?;
        let owner = (self.config.owner_uid, self.config.owner_gid);
        let properties = unit::service(start, slice, &unit, &self.launcher, owner, files);
        self.systemd
            .start_transient(&unit, properties)
            .map_err(systemd_failed)?;
        Ok(json!({"unit": unit}))
    }
}
