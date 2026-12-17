//! Reading one connection: request lines, the files passed with each (`SCM_RIGHTS`), and the
//! deadlines: a line begun must end within `LINE_DEADLINE`, and a connection idle longer than
//! `IDLE` is closed (the worker connects again, design.md, Absent or older). At most
//! `MAX_LINE` and one more chunk are held at once.

use std::io::IoSliceMut;
use std::mem::MaybeUninit;
use std::os::fd::OwnedFd;
use std::os::unix::net::UnixStream;
use std::time::{Duration, Instant};

use rustix::net::{RecvAncillaryBuffer, RecvAncillaryMessage, RecvFlags};

use crate::protocol::MAX_LINE;

/// How long a request line may take from its first byte to its newline.
pub const LINE_DEADLINE: Duration = Duration::from_secs(10);
/// How long a connection may wait between requests.
pub const IDLE: Duration = Duration::from_secs(600);
/// Files kept with one request: `start` takes three, one more tells a request that sent extra.
const MAX_FILES: usize = 4;
const CHUNK: usize = 64 * 1024;

/// Why a connection ended other than by its peer closing it.
pub type Ended = &'static str;

#[derive(Default)]
pub struct Reader {
    bytes: Vec<u8>,
    files: Vec<OwnedFd>,
    begun: Option<Instant>,
    over: bool,
}

impl Reader {
    /// The next line and the files that came with it. `Ok(None)` when the peer closed; after a
    /// line past the longest, that line (which the service refuses) and then the end.
    ///
    /// # Errors
    /// A deadline passed, or the socket failed.
    pub fn next(&mut self, stream: &UnixStream) -> Result<Option<(String, Vec<OwnedFd>)>, Ended> {
        loop {
            if let Some(end) = self.bytes.iter().position(|b| *b == b'\n') {
                let line: Vec<u8> = self.bytes.drain(..=end).collect();
                self.begun = (!self.bytes.is_empty()).then(Instant::now);
                let line = String::from_utf8(line).unwrap_or_default();
                return Ok(Some((
                    line.trim_end().to_owned(),
                    std::mem::take(&mut self.files),
                )));
            }
            if self.over {
                return Ok(None);
            }
            if self.bytes.len() > MAX_LINE {
                self.over = true;
                let line = String::from_utf8_lossy(&std::mem::take(&mut self.bytes)).into_owned();
                return Ok(Some((line, std::mem::take(&mut self.files))));
            }
            let wait = match self.begun {
                None => IDLE,
                Some(at) => LINE_DEADLINE.saturating_sub(at.elapsed()),
            };
            if wait.is_zero() {
                return Err("a request line took longer than its deadline");
            }
            stream
                .set_read_timeout(Some(wait))
                .map_err(|_| "the socket's deadline could not be set")?;
            self.read(stream)?;
        }
    }

    fn read(&mut self, stream: &UnixStream) -> Result<(), Ended> {
        let mut chunk = vec![0u8; CHUNK];
        let mut space = [MaybeUninit::uninit(); rustix::cmsg_space!(ScmRights(8))];
        let mut control = RecvAncillaryBuffer::new(&mut space);
        let got = rustix::net::recvmsg(
            stream,
            &mut [IoSliceMut::new(&mut chunk)],
            &mut control,
            RecvFlags::CMSG_CLOEXEC,
        )
        .map_err(|e| match e {
            rustix::io::Errno::AGAIN => "no request within the deadline",
            _ => "the socket failed",
        })?;
        for message in control.drain() {
            if let RecvAncillaryMessage::ScmRights(files) = message {
                for file in files {
                    if self.files.len() < MAX_FILES {
                        self.files.push(file); // past it, closed here
                    }
                }
            }
        }
        if got.bytes == 0 {
            self.over = true;
            return Ok(());
        }
        self.begun.get_or_insert_with(Instant::now);
        self.bytes.extend_from_slice(&chunk[..got.bytes]);
        Ok(())
    }
}
