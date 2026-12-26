//! The relay's settings, `/etc/mulebox-relay/relay.json` as `mulebox relay install` writes it
//! (docs/install.md, A relay on a VPS). Every key may be left out for its default; an unknown key
//! is refused, so a typo never passes as a setting.

use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::time::Duration;

use serde::Deserialize;

use crate::Error;

#[derive(Debug, Clone, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Settings {
    /// Free text, such as who wrote the file; JSON has no comments.
    pub comment: Option<String>,
    /// Where it listens: a loopback address only, behind the VPS's web server.
    pub listen: SocketAddr,
    /// Its folder: the homes file.
    pub state: PathBuf,
    /// Where it writes what is connected now, for `mulebox relay status`; none for not at all.
    pub status_file: Option<PathBuf>,
    /// Connections at once, all tokens together.
    pub max_connections: usize,
    /// Connections at once per device token (control and bulk, and a few being replaced).
    pub device_connections: usize,
    /// Connections at once per home token: its control connection and one per joined device.
    pub home_connections: usize,
    /// New connections per minute per device token.
    pub device_handshakes_per_minute: u32,
    /// New connections per minute per home token.
    pub home_handshakes_per_minute: u32,
    /// Bytes per second per device token, both ways and all its connections together.
    pub device_bytes_per_second: u64,
    /// Refused requests per minute from one address before the rest are not even looked at.
    pub failed_per_minute: u32,
    /// Device tokens a home may list.
    pub max_devices: usize,
    /// Devices waiting for their home's accept at once, per home.
    pub max_waiting: usize,
    /// A connection with nothing heard for this long is closed.
    pub idle_s: u64,
    /// The relay pings a control connection this often.
    pub ping_s: u64,
    /// How long a device waits for its home to accept it.
    pub accept_wait_s: u64,
    /// How long a request may take to send its head.
    pub header_timeout_s: u64,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            comment: None,
            listen: SocketAddr::from(([127, 0, 0, 1], 8478)),
            state: PathBuf::from("/var/lib/mulebox-relay"),
            status_file: Some(PathBuf::from("/run/mulebox-relay/status.json")),
            max_connections: 512,
            // Above the gateway's 12 sessions a device (its limits.rs), so that limit is the one met.
            device_connections: 16,
            home_connections: 64,
            device_handshakes_per_minute: 60,
            home_handshakes_per_minute: 240,
            device_bytes_per_second: 32 * 1024 * 1024,
            failed_per_minute: 30,
            max_devices: 256,
            max_waiting: 32,
            idle_s: 60,
            ping_s: 20,
            accept_wait_s: 10,
            header_timeout_s: 10,
        }
    }
}

impl Settings {
    /// The settings in `path`, checked.
    ///
    /// # Errors
    /// When the file cannot be read, does not parse, or asks for what the relay never does.
    pub fn load(path: &Path) -> Result<Self, Error> {
        let text = std::fs::read_to_string(path)
            .map_err(|e| Error::new("relay.config", format!("{}: {e}", path.display())))?;
        let settings: Self = serde_json::from_str(&text)
            .map_err(|e| Error::new("relay.config", format!("{}: {e}", path.display())))?;
        settings.check()?;
        Ok(settings)
    }

    /// Refuses what the relay never does: listening beyond this machine, or a limit of nothing.
    ///
    /// # Errors
    /// Naming the setting.
    pub fn check(&self) -> Result<(), Error> {
        if !self.listen.ip().is_loopback() {
            return Err(Error::new(
                "relay.config",
                format!(
                    "listen is {}: the relay listens on this machine's loopback only, behind its \
                     web server",
                    self.listen
                ),
            ));
        }
        let counts = [
            ("max_connections", self.max_connections),
            ("device_connections", self.device_connections),
            ("home_connections", self.home_connections),
            ("max_devices", self.max_devices),
            ("max_waiting", self.max_waiting),
        ];
        let times = [
            ("idle_s", self.idle_s),
            ("ping_s", self.ping_s),
            ("accept_wait_s", self.accept_wait_s),
            ("header_timeout_s", self.header_timeout_s),
            ("device_bytes_per_second", self.device_bytes_per_second),
        ];
        let zero = counts
            .iter()
            .find(|(_, v)| *v == 0)
            .map(|(k, _)| *k)
            .or_else(|| times.iter().find(|(_, v)| *v == 0).map(|(k, _)| *k));
        if let Some(name) = zero {
            return Err(Error::new(
                "relay.config",
                format!("{name} must be above 0"),
            ));
        }
        if self.ping_s >= self.idle_s {
            return Err(Error::new(
                "relay.config",
                "ping_s must be below idle_s, or a quiet control connection is closed",
            ));
        }
        Ok(())
    }

    #[must_use]
    pub fn idle(&self) -> Duration {
        Duration::from_secs(self.idle_s)
    }

    #[must_use]
    pub fn ping(&self) -> Duration {
        Duration::from_secs(self.ping_s)
    }

    #[must_use]
    pub fn accept_wait(&self) -> Duration {
        Duration::from_secs(self.accept_wait_s)
    }

    #[must_use]
    pub fn header_timeout(&self) -> Duration {
        Duration::from_secs(self.header_timeout_s)
    }
}

#[cfg(test)]
mod tests {
    use super::Settings;

    #[test]
    fn the_defaults_pass_their_own_check() {
        Settings::default().check().unwrap();
    }

    #[test]
    fn a_public_address_is_refused() {
        let s: Settings = serde_json::from_str(r#"{"listen": "0.0.0.0:8478"}"#).unwrap();
        assert!(s.check().unwrap_err().message.contains("loopback"));
    }

    #[test]
    fn an_unknown_key_and_a_zero_limit_are_refused() {
        assert!(serde_json::from_str::<Settings>(r#"{"lisen": "127.0.0.1:1"}"#).is_err());
        let s: Settings = serde_json::from_str(r#"{"max_devices": 0}"#).unwrap();
        assert!(s.check().unwrap_err().message.contains("max_devices"));
    }
}
