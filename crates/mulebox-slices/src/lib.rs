//! `mulebox-slices`: the small root service that puts each job in a slice of its own under
//! `mulebox.slice`, so a boost reaches every part of a job (docs/design.md, A boost that reaches
//! every part of a job, M16.14).
//!
//! The service asks systemd, over D-Bus, to make, weigh, freeze and stop units in
//! `mulebox.slice`, for one caller: the node's owner, checked by the peer's uid. What keeps a
//! caller harmless is what the service will do, not who asks: every unit it starts runs as the
//! owner, with fixed properties and never an `Environment=` (a system unit's properties are
//! readable by every local user); the job's environment travels in a sealed memfd, read by the
//! launcher (`mulebox-slices exec-env`). It runs nothing itself, never a shell.
//!
//! The parts that speak to the kernel and to systemd are Linux only (`linux`); the protocol, its
//! checks and the service's decisions build and are tested everywhere, against a fake systemd.

pub mod audit;
pub mod config;
pub mod error;
pub mod files;
pub mod install;
pub mod launcher;
pub mod limits;
pub mod names;
pub mod press;
pub mod protocol;
pub mod service;
pub mod systemd;
pub mod unit;
pub mod wire;

#[cfg(target_os = "linux")]
pub mod linux;

pub use error::Refusal;

/// The protocol versions this build speaks (design.md, Versions). A newer build keeps the older
/// ones for a while; `hello` names those the configuration allows.
pub const PROTOCOLS: &[u32] = &[1];

/// What this build offers beyond protocol 1's requests, announced by `hello`: a caller uses a
/// feature only when it is named here.
pub const FEATURES: &[&str] = &["exec-env", "freeze", "share", "yield", "press"];

/// Where the service listens by default.
pub const SOCKET: &str = "/run/mulebox-slices/socket";

/// The configuration written at install, root's.
pub const CONFIG: &str = "/etc/mulebox/slices.toml";
