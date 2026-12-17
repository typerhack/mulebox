//! The properties of the units the service makes: fixed, but for the slot, the command, its
//! folder and its time limit. Every service runs as the owner (systemd adds their groups), its
//! whole group killed on a stop, its stdin the job's environment for the launcher, its output
//! the files the worker opened, so root never opens a path of the owner's. No `Environment=`.
//!
//! Privileges are fixed by what is left out: no `AmbientCapabilities`, no
//! `CapabilityBoundingSet`, no `SupplementaryGroups` (the owner's own groups come from `User=`,
//! as in today's user unit), no other identity. `NoNewPrivileges` is left off on purpose, the
//! owner's decision: it would break `sudo apt-get` in host workflows and setuid helpers such as
//! Chromium's sandbox, which today's job units allow (design.md, Weighed and left out).
//!
//! The command and folder reach the program literally: `ExecStartEx` with `no-env-expand`
//! expands no `$`, and systemd resolves no `%` specifier in a command set over D-Bus (it escapes
//! them in the transient unit's file); `cwd` may hold no `%` at all (protocol.rs).

use std::os::fd::OwnedFd;

use crate::names::Slot;
use crate::protocol::Start;
use crate::systemd::Property;

/// A stopped unit is killed whole after this long (`KillMode=control-group`).
pub const STOP_US: u64 = 10_000_000;

/// A slot's slice, at its CPU and I/O weights and CPU cap (press.rs).
#[must_use]
pub fn slice(slot: &Slot, (cpu, io, cap): (u64, u64, u64)) -> Vec<Property> {
    vec![
        Property::Description(format!("mulebox slot {}", slot.as_str())),
        Property::CpuWeight(cpu),
        Property::IoWeight(io),
        Property::CpuQuotaPerSecUSec(cap),
    ]
}

/// A slot's service: `launcher exec-env -- <argv...>` in `slice`, as the owner (`uid`, `gid`),
/// with the environment, stdout and stderr passed.
#[must_use]
pub fn service(
    start: Start,
    slice: String,
    unit: &str,
    launcher: &str,
    (uid, gid): (u32, u32),
    [env, stdout, stderr]: [OwnedFd; 3],
) -> Vec<Property> {
    let mut command = vec![launcher.to_owned(), "exec-env".into(), "--".into()];
    command.extend(start.argv);
    let kind = unit.split('-').nth(1).unwrap_or("unit");
    let mut properties = vec![
        Property::Description(format!("mulebox {kind} {}", start.slot.as_str())),
        Property::Slice(slice),
        Property::User(uid.to_string()),
        Property::Group(gid.to_string()),
        Property::ExecStart(command),
        Property::WorkingDirectory(start.cwd),
        Property::KillMode("control-group"),
        Property::TimeoutStopUSec(STOP_US),
        Property::StandardInput(env),
        Property::StandardOutput(stdout),
        Property::StandardError(stderr),
    ];
    if let Some(s) = start.runtime_s {
        properties.push(Property::RuntimeMaxUSec(s * 1_000_000));
    }
    properties
}
