//! The parts that speak to Linux: the socket with its peer check and passed files (server.rs),
//! the environment's seals (inspect.rs), systemd over D-Bus (dbus.rs) and the kernel's CPU
//! readings (gauge.rs).

pub mod dbus;
pub mod gauge;
pub mod inspect;
pub mod reader;
pub mod server;
