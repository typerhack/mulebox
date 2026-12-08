//! The relay on a VPS for remote access (docs/design.md, Remote access through a relay, The relay
//! and The relay's protocol). It joins a device's connection to its home's coordinator and moves
//! the bytes between them, which are the inner TLS of mulebox-tls: it can neither read nor forge
//! them. It keeps the homes' admission token hashes in one small file and everything else, the
//! devices' token hashes and the live connections, in memory only, and logs no payload.

pub mod config;
pub mod control;
pub mod homes;
pub mod http;
pub mod hub;
pub mod limits;
pub mod server;
pub mod splice;
pub mod status;
pub mod token;
pub mod until;
pub mod wire;

/// An error that ends a relay command, with the code of `common/error_codes.py` it stands for.
#[derive(Debug)]
pub struct Error {
    pub code: &'static str,
    pub message: String,
}

impl Error {
    #[must_use]
    pub fn new(code: &'static str, message: impl Into<String>) -> Self {
        Self {
            code,
            message: message.into(),
        }
    }
}

impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for Error {}

impl From<std::io::Error> for Error {
    fn from(e: std::io::Error) -> Self {
        Self::new("relay.state", e.to_string())
    }
}

/// Seconds since 1970, for the homes file and the status file.
#[must_use]
pub fn unix_now() -> i64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| i64::try_from(d.as_secs()).unwrap_or(i64::MAX))
}
