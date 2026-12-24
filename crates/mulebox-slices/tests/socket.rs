//! The real socket on Linux, with the fake systemd behind it: the socket's mode, a request with
//! three files passed by `SCM_RIGHTS`, a sealed memfd taken and an unsealed file refused.
#![cfg(target_os = "linux")]

mod common;

use std::io::{BufRead as _, BufReader, IoSlice};
use std::mem::MaybeUninit;
use std::os::fd::{AsFd as _, OwnedFd};
use std::os::unix::fs::PermissionsExt as _;
use std::os::unix::net::UnixStream;
use std::sync::{Mutex, PoisonError};

use mulebox_slices::config::Config;
use mulebox_slices::linux::{inspect, server};
use mulebox_slices::service::Service;
use rustix::fs::{MemfdFlags, SealFlags};
use rustix::net::{SendAncillaryBuffer, SendAncillaryMessage, SendFlags};
use serde_json::{Value, json};

/// `server::bind` sets the umask for a moment, which is the whole process's: a folder another test
/// makes just then could not be entered. So the tests here take turns.
static UMASK: Mutex<()> = Mutex::new(());

const EVERY: SealFlags = SealFlags::WRITE
    .union(SealFlags::GROW)
    .union(SealFlags::SHRINK)
    .union(SealFlags::SEAL);

fn memfd(content: &[u8], seals: SealFlags) -> OwnedFd {
    let flags = MemfdFlags::CLOEXEC | MemfdFlags::ALLOW_SEALING;
    let fd = rustix::fs::memfd_create("env", flags).unwrap();
    rustix::io::write(&fd, content).unwrap();
    rustix::fs::fcntl_add_seals(&fd, seals).unwrap();
    fd
}

fn out() -> OwnedFd {
    common::output("socket")
}

fn ask(
    stream: &UnixStream,
    reader: &mut BufReader<UnixStream>,
    line: &Value,
    files: &[OwnedFd],
) -> Value {
    let bytes = format!("{line}\n");
    let borrowed: Vec<_> = files.iter().map(|f| f.as_fd()).collect();
    let mut space = [MaybeUninit::uninit(); rustix::cmsg_space!(ScmRights(3))];
    let mut control = SendAncillaryBuffer::new(&mut space);
    if !borrowed.is_empty() {
        assert!(control.push(SendAncillaryMessage::ScmRights(&borrowed)));
    }
    rustix::net::sendmsg(
        stream,
        &[IoSlice::new(bytes.as_bytes())],
        &mut control,
        SendFlags::empty(),
    )
    .unwrap();
    let mut reply = String::new();
    reader.read_line(&mut reply).unwrap();
    serde_json::from_str(&reply).unwrap()
}

#[test]
fn a_start_passes_its_files_over_the_socket() {
    let _turn = UMASK.lock().unwrap_or_else(PoisonError::into_inner);
    let dir = std::path::Path::new(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("slices-{}", std::process::id()));
    let socket = dir.join("socket");
    let (uid, gid) = (
        rustix::process::getuid().as_raw(),
        rustix::process::getgid().as_raw(),
    );
    let listener = server::bind(&socket, uid, gid, uid).unwrap();
    let mode = std::fs::metadata(&socket).unwrap().permissions().mode();
    assert_eq!(mode & 0o777, 0o600);
    assert_eq!(
        std::fs::metadata(&dir).unwrap().permissions().mode() & 0o777,
        0o750
    );
    let config = Config {
        owner_uid: uid,
        owner_gid: gid,
        protocols: vec![1],
    };
    let service = Service::new(
        config,
        common::Fake::default(),
        common::LAUNCHER.into(),
        inspect::facts,
    );
    std::thread::spawn(move || server::serve(&listener, service));

    let stream = UnixStream::connect(&socket).unwrap();
    let mut reader = BufReader::new(stream.try_clone().unwrap());
    let hello = ask(&stream, &mut reader, &json!({"v": 1, "op": "hello"}), &[]);
    assert_eq!(hello["owner_uid"], uid);
    let open = json!({"v": 1, "op": "open", "slot": common::ID, "level": "normal"});
    assert_eq!(ask(&stream, &mut reader, &open, &[])["ok"], true);

    let start = json!({"v": 1, "op": "start", "slot": common::ID, "kind": "job",
                       "argv": ["/bin/true"], "cwd": "/tmp"});
    let mut try_files =
        |files: [OwnedFd; 3]| ask(&stream, &mut reader, &start, &files)["code"].clone();
    let no_seal_seal = SealFlags::WRITE | SealFlags::GROW | SealFlags::SHRINK;
    assert_eq!(
        try_files([memfd(b"A=1\0", SealFlags::empty()), out(), out()]),
        "slices.env_not_sealed"
    );
    assert_eq!(
        try_files([memfd(b"A=1\0", no_seal_seal), out(), out()]),
        "slices.env_not_sealed"
    );
    let large = vec![b'x'; 512 * 1024 + 1];
    assert_eq!(
        try_files([memfd(&large, EVERY), out(), out()]),
        "slices.env_too_large"
    );
    // A plain file is no memfd; a device, a directory or a file opened read-only is no output.
    let plain = common::env_file("socket-plain", 4);
    assert_eq!(try_files([plain, out(), out()]), "slices.bad_fd");
    let null: OwnedFd = std::fs::File::create("/dev/null").unwrap().into();
    assert_eq!(
        try_files([memfd(b"A=1\0", EVERY), null, out()]),
        "slices.bad_fd"
    );
    let folder: OwnedFd = std::fs::File::open(&dir).unwrap().into();
    assert_eq!(
        try_files([memfd(b"A=1\0", EVERY), out(), folder]),
        "slices.bad_fd"
    );
    let read_only: OwnedFd = common::env_file("socket-read-only", 1);
    assert_eq!(
        try_files([memfd(b"A=1\0", EVERY), read_only, out()]),
        "slices.bad_fd"
    );
    let two = [memfd(b"A=1\0", EVERY), out()];
    assert_eq!(
        ask(&stream, &mut reader, &start, &two)["code"],
        "slices.files_missing"
    );
    let (_, pipe) = std::io::pipe().unwrap();
    let files = [memfd(b"A=1\0", EVERY), pipe.into(), out()];
    let reply = ask(&stream, &mut reader, &start, &files);
    assert_eq!(
        reply["unit"],
        format!("mulebox-job-{}.service", common::ID),
        "{reply}"
    );
    let _ = std::fs::remove_dir_all(dir);
}

#[test]
fn a_folder_not_as_required_is_refused() {
    let _turn = UMASK.lock().unwrap_or_else(PoisonError::into_inner);
    let base = std::path::Path::new(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("slices-link-{}", std::process::id()));
    let real = base.join("real");
    std::fs::create_dir_all(&real).unwrap();
    let link = base.join("link");
    let _ = std::fs::remove_file(&link);
    std::os::unix::fs::symlink(&real, &link).unwrap();
    let (uid, gid) = (
        rustix::process::getuid().as_raw(),
        rustix::process::getgid().as_raw(),
    );
    assert!(
        server::bind(&link.join("socket"), uid, gid, uid).is_err(),
        "a symlinked folder"
    );
    assert!(
        server::bind(&real.join("socket"), uid, gid, uid + 1).is_err(),
        "another's folder"
    );
    let _ = std::fs::remove_dir_all(base);
}
