//! The parts that speak to Linux: the socket with its peer check and passed files (server.rs),
//! the environment's seals (inspect.rs) and systemd over D-Bus (dbus.rs).

pub mod dbus;
pub mod inspect;
pub mod reader;
pub mod server;
