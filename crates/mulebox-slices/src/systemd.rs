//! What the service asks of systemd, behind a trait: the real one speaks D-Bus (linux/dbus.rs),
//! tests use a fake that records every unit.
//!
//! A unit's properties are only those `Property` can say. It has no `Environment=`,
//! `EnvironmentFile=`, `PassEnvironment=`, credential or `User=` other than the owner's (the
//! service fills that in from its configuration): a system unit's properties are readable by
//! every local user, and a caller's words become no property but these.

use std::os::fd::OwnedFd;

/// Weights of a slot's slice: normal and boosted (cpu.weight and io.weight).
pub const NORMAL: u64 = 100;
pub const BOOSTED: u64 = 10_000;
/// A slot yielding to a boosted one: systemd's idle CPU weight (`CPUWeight=idle`, 0 on D-Bus,
/// the slice's `cpu.idle`), which runs only on time no other slice wants, and the lowest I/O
/// weight. Weights alone gave a boosted job 2 to 3 times an unboosted one's cores on a real
/// node, as the kernel balances them per CPU; idle gave it about 8 times.
pub const YIELD_CPU: u64 = 0;
pub const YIELD_IO: u64 = 1;

#[derive(Debug)]
pub enum Property {
    Description(String),
    /// The slice a service runs in.
    Slice(String),
    /// The owner's uid, as systemd reads `User=`.
    User(String),
    Group(String),
    /// The command, with systemd's expansion of `$` in it turned off (`ExecStartEx`'s
    /// `no-env-expand`): it reaches the program exactly as given.
    ExecStart(Vec<String>),
    WorkingDirectory(String),
    KillMode(&'static str),
    TimeoutStopUSec(u64),
    RuntimeMaxUSec(u64),
    /// The job's environment, a sealed memfd, read by the launcher.
    StandardInput(OwnedFd),
    StandardOutput(OwnedFd),
    StandardError(OwnedFd),
    CpuWeight(u64),
    IoWeight(u64),
    /// A yielding slot's cap while the boosted one is short (press.rs); `u64::MAX` for none.
    CpuQuotaPerSecUSec(u64),
}

impl Property {
    /// The property's name, as systemd's D-Bus interface knows it.
    #[must_use]
    pub fn name(&self) -> &'static str {
        match self {
            Self::Description(_) => "Description",
            Self::Slice(_) => "Slice",
            Self::User(_) => "User",
            Self::Group(_) => "Group",
            Self::ExecStart(_) => "ExecStartEx",
            Self::WorkingDirectory(_) => "WorkingDirectory",
            Self::KillMode(_) => "KillMode",
            Self::TimeoutStopUSec(_) => "TimeoutStopUSec",
            Self::RuntimeMaxUSec(_) => "RuntimeMaxUSec",
            Self::StandardInput(_) => "StandardInputFileDescriptor",
            Self::StandardOutput(_) => "StandardOutputFileDescriptor",
            Self::StandardError(_) => "StandardErrorFileDescriptor",
            Self::CpuWeight(_) => "CPUWeight",
            Self::IoWeight(_) => "IOWeight",
            Self::CpuQuotaPerSecUSec(_) => "CPUQuotaPerSecUSec",
        }
    }
}

/// A unit of mulebox's as systemd lists it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct UnitState {
    pub name: String,
    /// `ActiveState`: active, failed, inactive, activating, deactivating.
    pub active: String,
    /// `SubState`: running, exited, dead, frozen and the like.
    pub sub: String,
}

/// What went wrong in systemd, as its message says it.
pub type Failed = String;

pub trait Systemd {
    /// Starts a transient unit (a slice or a service) with these properties.
    ///
    /// # Errors
    /// systemd's refusal.
    fn start_transient(&mut self, unit: &str, properties: Vec<Property>) -> Result<(), Failed>;

    /// Changes properties of a loaded unit at runtime (weights).
    ///
    /// # Errors
    /// systemd's refusal.
    fn set_properties(&mut self, unit: &str, properties: Vec<Property>) -> Result<(), Failed>;

    /// Freezes (`on`) or thaws a unit and everything under it.
    ///
    /// # Errors
    /// systemd's refusal.
    fn freeze(&mut self, unit: &str, on: bool) -> Result<(), Failed>;

    /// Stops a unit.
    ///
    /// # Errors
    /// systemd's refusal.
    fn stop(&mut self, unit: &str) -> Result<(), Failed>;

    /// Forgets a failed unit's result, once the worker read it.
    ///
    /// # Errors
    /// systemd's refusal.
    fn reset_failed(&mut self, unit: &str) -> Result<(), Failed>;

    /// The loaded units of mulebox's: slots' slices and services, never another unit.
    ///
    /// # Errors
    /// systemd's refusal.
    fn list(&mut self) -> Result<Vec<UnitState>, Failed>;
}
