//! The socket: `/run/mulebox-slices/socket`, the owner's, mode 0600, made by the service itself
//! (no socket unit). Each connection's peer is checked by `SO_PEERCRED` before a byte is read;
//! then one JSON request a line, files passed with a line by `SCM_RIGHTS`, one reply a line.
//!
//! Its folder must be root's and no symlink; the service gives it to the owner's group, mode
//! 0750. The socket is made with umask 0177 (mode 0600, root's), then given to the owner: no
//! moment when anyone else could connect. Bounds: 16 connections, each with its deadlines
//! (reader.rs) and at most 20 requests a second; at most 4 requests waiting for systemd, which
//! is asked one request at a time. Every refusal and failure is audited, within the audit's rate.

use std::io::Write as _;
use std::os::unix::fs::PermissionsExt as _;
use std::os::unix::fs::{DirBuilderExt as _, FileTypeExt as _, MetadataExt as _};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::Path;
use std::sync::{Mutex, PoisonError};
use std::time::{Duration, Instant};

use rustix::fs::Mode;

use super::reader::Reader;
use crate::audit::{self, Auditor};
use crate::error::code;
use crate::limits::{Gate, Rate};
use crate::service::{Peer, Service};
use crate::systemd::Systemd;

const MAX_CONNECTIONS: usize = 16;
/// Requests waiting for, or in, the one systemd call at a time.
const MAX_PENDING: usize = 4;
const REQUESTS_PER_SECOND: u32 = 20;
const WRITE_DEADLINE: Duration = Duration::from_secs(10);

static AUDIT: Mutex<Option<Auditor>> = Mutex::new(None);

fn audit(line: &serde_json::Value) {
    let mut auditor = AUDIT.lock().unwrap_or_else(PoisonError::into_inner);
    auditor.get_or_insert_with(Auditor::default).write(line);
}

fn invalid(message: String) -> std::io::Error {
    std::io::Error::other(message)
}

/// Checks the socket's folder (it must be `dir_uid`'s, root's in service, and no symlink; made
/// if missing), gives it to the owner's group with mode 0750, and binds the socket for the owner
/// (`uid`, `gid`), replacing a stale one.
///
/// # Errors
/// A folder not as above, or a socket that cannot be made or given.
pub fn bind(socket: &Path, uid: u32, gid: u32, dir_uid: u32) -> std::io::Result<UnixListener> {
    let dir = socket
        .parent()
        .ok_or_else(|| invalid("the socket needs a folder".into()))?;
    if std::fs::symlink_metadata(dir).is_err() {
        std::fs::DirBuilder::new().mode(0o700).create(dir)?;
    }
    let meta = std::fs::symlink_metadata(dir)?;
    if !meta.file_type().is_dir() || meta.uid() != dir_uid {
        return Err(invalid(format!(
            "{} must be a folder of uid {dir_uid}'s, not a symlink",
            dir.display()
        )));
    }
    std::os::unix::fs::lchown(dir, None, Some(gid))?;
    std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o750))?;
    match std::fs::symlink_metadata(socket) {
        Ok(m) if m.file_type().is_socket() => std::fs::remove_file(socket)?,
        Ok(_) => return Err(invalid(format!("{} is no socket", socket.display()))),
        Err(_) => {}
    }
    let before = rustix::process::umask(Mode::from_bits_truncate(0o177));
    let bound = UnixListener::bind(socket);
    rustix::process::umask(before);
    let listener = bound?;
    std::os::unix::fs::lchown(socket, Some(uid), Some(gid))?;
    let mode = std::fs::symlink_metadata(socket)?.mode() & 0o777;
    if mode != 0o600 {
        return Err(invalid(format!("{} has mode {mode:o}", socket.display())));
    }
    Ok(listener)
}

/// Serves connections until the listener fails.
pub fn serve<S: Systemd + Send + 'static>(listener: &UnixListener, service: Service<S>) {
    let service: &'static Mutex<Service<S>> = Box::leak(Box::new(Mutex::new(service)));
    let (connections, pending) = (Gate::new(MAX_CONNECTIONS), Gate::new(MAX_PENDING));
    for stream in listener.incoming() {
        let Ok(stream) = stream else {
            audit(&audit::event(None, code::TRANSPORT, "accept failed"));
            continue;
        };
        let _ = stream.set_write_timeout(Some(WRITE_DEADLINE));
        let Some(pass) = connections.try_take() else {
            refuse(&stream, code::BUSY, "too many connections");
            continue;
        };
        let pending = pending.clone();
        let spawned = std::thread::Builder::new()
            .name("mulebox-slices-connection".into())
            .spawn(move || {
                let _pass = pass; // given back however the connection ends
                connection(&stream, service, &pending);
            });
        if spawned.is_err() {
            // The closure, its stream and its pass, were dropped with the error.
            audit(&audit::event(
                None,
                code::BUSY,
                "no thread for a connection",
            ));
        }
    }
}

fn send(stream: &UnixStream, reply: &serde_json::Value) -> bool {
    let mut stream = stream;
    stream.write_all(format!("{reply}\n").as_bytes()).is_ok()
}

fn refuse(stream: &UnixStream, code: &str, detail: &str) {
    let peer = rustix::net::sockopt::socket_peercred(stream)
        .ok()
        .map(|c| (c.pid.as_raw_nonzero().get(), c.uid.as_raw()));
    audit(&audit::event(peer, code, detail));
    send(
        stream,
        &serde_json::json!({"ok": false, "code": code, "message": detail}),
    );
}

fn connection<S: Systemd>(stream: &UnixStream, service: &Mutex<Service<S>>, pending: &Gate) {
    let Ok(cred) = rustix::net::sockopt::socket_peercred(stream) else {
        audit(&audit::event(None, code::TRANSPORT, "no peer credentials"));
        return;
    };
    let peer = Peer {
        pid: cred.pid.as_raw_nonzero().get(),
        uid: cred.uid.as_raw(),
    };
    let lock = || service.lock().unwrap_or_else(PoisonError::into_inner);
    if let Some(answer) = lock().admit(peer) {
        answer.audit.as_ref().map(audit);
        send(stream, &answer.reply);
        return;
    }
    let (mut reader, mut rate) = (
        Reader::default(),
        Rate::new(REQUESTS_PER_SECOND, Duration::from_secs(1)),
    );
    let who = Some((peer.pid, peer.uid));
    loop {
        let (line, files) = match reader.next(stream) {
            Ok(Some(next)) => next,
            Ok(None) => return,
            Err(why) => return audit(&audit::event(who, code::TRANSPORT, why)),
        };
        let answer = if !rate.allow(Instant::now()) {
            drop(files);
            refusal(who, code::RATE_LIMITED, "more than 20 requests a second")
        } else if let Some(_waiting) = pending.try_take() {
            let answer = lock().handle(peer, &line, files);
            answer.audit.as_ref().map(audit);
            answer.reply
        } else {
            drop(files);
            refusal(who, code::BUSY, "too many requests wait for systemd")
        };
        if !send(stream, &answer) {
            return audit(&audit::event(
                who,
                code::TRANSPORT,
                "the reply could not be sent",
            ));
        }
    }
}

fn refusal(who: Option<(i32, u32)>, code: &str, detail: &str) -> serde_json::Value {
    audit(&audit::event(who, code, detail));
    serde_json::json!({"ok": false, "code": code, "message": detail})
}
