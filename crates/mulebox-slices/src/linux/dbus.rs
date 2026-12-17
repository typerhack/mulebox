//! systemd over the system bus (`org.freedesktop.systemd1.Manager`), with zbus on a Tokio runtime
//! of its own, one thread: the service's requests are few and one at a time.

use std::time::Duration;

use serde::Serialize;
use zbus::{DynamicType, Fd, OwnedObjectPath, Variant};

use crate::systemd::{Failed, Property, Systemd, UnitState};

const DESTINATION: &str = "org.freedesktop.systemd1";
const PATH: &str = "/org/freedesktop/systemd1";
const MANAGER: &str = "org.freedesktop.systemd1.Manager";
/// What the service lists: its slots' slices and services, never another unit.
const PATTERNS: &[&str] = &[
    "mulebox-*.slice",
    "mulebox-job-*.service",
    "mulebox-run-*.service",
    "mulebox-listen-*.service",
];
const CALL_TIMEOUT: Duration = Duration::from_secs(30);

/// `ListUnitsByPatterns`'s row: name, description, load, active, sub, following, path, job id,
/// job type, job path.
type Row = (
    String,
    String,
    String,
    String,
    String,
    String,
    OwnedObjectPath,
    u32,
    String,
    OwnedObjectPath,
);

pub struct Dbus {
    runtime: tokio::runtime::Runtime,
    connection: zbus::Connection,
}

fn failed(e: impl std::fmt::Display) -> Failed {
    e.to_string()
}

/// A property as systemd's D-Bus interface takes it.
fn variant(property: Property) -> (&'static str, Variant<'static>) {
    let name = property.name();
    let value = match property {
        Property::Description(s)
        | Property::Slice(s)
        | Property::User(s)
        | Property::Group(s)
        | Property::WorkingDirectory(s) => Variant::from(s),
        Property::KillMode(s) => Variant::from(s),
        Property::ExecStart(argv) => {
            let path = argv.first().cloned().unwrap_or_default();
            Variant::from(vec![(path, argv, vec!["no-env-expand".to_owned()])])
        }
        Property::TimeoutStopUSec(n)
        | Property::RuntimeMaxUSec(n)
        | Property::CpuWeight(n)
        | Property::IoWeight(n)
        | Property::CpuQuotaPerSecUSec(n) => Variant::from(n),
        Property::StandardInput(fd)
        | Property::StandardOutput(fd)
        | Property::StandardError(fd) => Variant::from(Fd::from(fd)),
    };
    (name, value)
}

impl Dbus {
    /// Connects to the system bus.
    ///
    /// # Errors
    /// When the runtime or the connection cannot be made.
    pub fn system() -> Result<Self, Failed> {
        let runtime = tokio::runtime::Builder::new_multi_thread()
            .worker_threads(1)
            .enable_all()
            .build()
            .map_err(failed)?;
        let connection = runtime
            .block_on(
                zbus::connection::Builder::system()
                    .method_timeout(CALL_TIMEOUT)
                    .build(),
            )
            .map_err(failed)?;
        Ok(Self {
            runtime,
            connection,
        })
    }

    fn call<B>(&self, method: &str, body: &B) -> Result<zbus::Message, Failed>
    where
        B: Serialize + DynamicType,
    {
        self.runtime
            .block_on(self.connection.call_method(
                Some(DESTINATION),
                PATH,
                Some(MANAGER),
                method,
                body,
            ))
            .map_err(failed)
    }
}

impl Systemd for Dbus {
    fn start_transient(&mut self, unit: &str, properties: Vec<Property>) -> Result<(), Failed> {
        let properties: Vec<_> = properties.into_iter().map(variant).collect();
        let aux: Vec<(&str, Vec<(&str, Variant<'_>)>)> = Vec::new();
        self.call("StartTransientUnit", &(unit, "fail", properties, aux))
            .map(drop)
    }

    fn set_properties(&mut self, unit: &str, properties: Vec<Property>) -> Result<(), Failed> {
        let properties: Vec<_> = properties.into_iter().map(variant).collect();
        self.call("SetUnitProperties", &(unit, true, properties))
            .map(drop)
    }

    fn freeze(&mut self, unit: &str, on: bool) -> Result<(), Failed> {
        let method = if on { "FreezeUnit" } else { "ThawUnit" };
        self.call(method, &(unit,)).map(drop)
    }

    fn stop(&mut self, unit: &str) -> Result<(), Failed> {
        self.call("StopUnit", &(unit, "replace")).map(drop)
    }

    fn reset_failed(&mut self, unit: &str) -> Result<(), Failed> {
        self.call("ResetFailedUnit", &(unit,)).map(drop)
    }

    fn list(&mut self) -> Result<Vec<UnitState>, Failed> {
        let states: Vec<&str> = Vec::new();
        let reply = self.call("ListUnitsByPatterns", &(states, PATTERNS))?;
        let rows: Vec<Row> = reply.body().deserialize().map_err(failed)?;
        Ok(rows
            .into_iter()
            .map(|(name, _, _, active, sub, ..)| UnitState { name, active, sub })
            .collect())
    }
}
