//! What can go wrong, in words a person can act on.

use std::fmt;

#[derive(Debug)]
pub enum Error {
    /// rustls refused a setting or a handshake.
    Tls(rustls::Error),
    /// A certificate could not be made or read.
    Certificate(String),
    /// A session that completed but is not what mulebox allows (protocol, group, ALPN).
    Session(String),
    /// A key or certificate file could not be read or written.
    Io(std::io::Error),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Tls(e) => write!(f, "tls: {e}"),
            Self::Certificate(e) => write!(f, "certificate: {e}"),
            Self::Session(e) => write!(f, "session refused: {e}"),
            Self::Io(e) => write!(f, "file: {e}"),
        }
    }
}

impl std::error::Error for Error {}

impl From<rustls::Error> for Error {
    fn from(e: rustls::Error) -> Self {
        Self::Tls(e)
    }
}

impl From<rcgen::Error> for Error {
    fn from(e: rcgen::Error) -> Self {
        Self::Certificate(e.to_string())
    }
}

impl From<std::io::Error> for Error {
    fn from(e: std::io::Error) -> Self {
        Self::Io(e)
    }
}
