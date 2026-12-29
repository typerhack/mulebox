//! What the gateway refuses, each with the code of `common/error_codes.py`, so the dev machine prints
//! it with its fix.

use std::fmt;

#[derive(Debug)]
pub enum Error {
    /// A refusal the asker can act on, with its `remote.*` code.
    Refused { code: &'static str, message: String },
    /// The store could not be read or written, or is not safe to keep keys in.
    Store(String),
    /// Something was taken away, but the audit log could not say so (reserve.rs): a disk that is full.
    Unrecorded(String),
    /// A key or certificate could not be made.
    Tls(mulebox_tls::Error),
}

impl Error {
    pub fn refused(code: &'static str, message: impl Into<String>) -> Self {
        Self::Refused {
            code,
            message: message.into(),
        }
    }

    /// The code the dev machine looks its fix up by.
    #[must_use]
    pub fn code(&self) -> &'static str {
        match self {
            Self::Refused { code, .. } => code,
            Self::Store(_) | Self::Unrecorded(_) => "remote.store",
            Self::Tls(_) => "remote.internal",
        }
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Refused { message, .. } => f.write_str(message),
            Self::Store(e) => write!(f, "the gateway's store: {e}"),
            Self::Unrecorded(e) => write!(
                f,
                "that is done, but it could not be written to the node's log ({e}): look at the disk of the \
                 node"
            ),
            Self::Tls(e) => write!(f, "{e}"),
        }
    }
}

impl std::error::Error for Error {}

impl From<std::io::Error> for Error {
    fn from(e: std::io::Error) -> Self {
        Self::Store(e.to_string())
    }
}

impl From<mulebox_tls::Error> for Error {
    fn from(e: mulebox_tls::Error) -> Self {
        Self::Tls(e)
    }
}
