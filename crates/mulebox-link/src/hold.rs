//! `mulebox-link hold`: keeps sessions to the gateway open for this dev machine's calls (design.md,
//! Speed, One held session), so a warm command costs one round trip through the relay and no
//! handshakes. `mulebox-link call` starts it when it is not running (local.rs) and sends its call
//! through it.
//!
//! It listens on `hold.sock` in the pairing's folder (`~/.mulebox/remote`, mode 0700), the socket
//! itself 0600: only this user's programs reach it, and they could read the device key anyway. It
//! stops after [`IDLE`] with no call in progress or begun, or as soon as its socket is gone (a
//! pairing removed, a test folder cleaned). One runs per folder: it holds `hold.lock` for as long
//! as it runs, and another that finds it held leaves at once, before touching the socket.

use std::os::unix::fs::{OpenOptionsExt as _, PermissionsExt as _};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Duration;

use tokio::net::UnixListener;

use crate::{forward, pool::Pool};

pub const SOCKET: &str = "hold.sock";
const LOCK: &str = "hold.lock";
const IDLE: Duration = Duration::from_mins(30);
const LOOK: Duration = Duration::from_secs(5);

pub fn socket(dir: &Path) -> PathBuf {
    dir.join(SOCKET)
}

/// How long it stays with no call: [`IDLE`], or `MULEBOX_LINK_IDLE_S` (the tests).
fn idle() -> Duration {
    std::env::var("MULEBOX_LINK_IDLE_S")
        .ok()
        .and_then(|s| s.parse().ok())
        .map_or(IDLE, Duration::from_secs)
}

pub fn run(dir: &Path) -> ExitCode {
    let Ok(runtime) = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
    else {
        return ExitCode::from(1);
    };
    match runtime.block_on(serve(dir)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(why) => {
            eprintln!("mulebox-link: hold: {why}");
            ExitCode::from(1)
        }
    }
}

async fn serve(dir: &Path) -> Result<(), String> {
    let only_one = std::fs::OpenOptions::new()
        .create(true)
        .truncate(false)
        .write(true)
        .mode(0o600)
        .open(dir.join(LOCK))
        .map_err(|e| format!("{LOCK}: {e}"))?;
    if only_one.try_lock().is_err() {
        return Ok(()); // one is running already, or starting
    }
    let path = socket(dir);
    let _ = std::fs::remove_file(&path); // left by one that stopped
    let listener = UnixListener::bind(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600))
        .map_err(|e| e.to_string())?;
    let made = inode(&path);
    let pool = Pool::new(dir);
    let active = Arc::new(AtomicUsize::new(0));
    let wait = idle();
    let mut last = tokio::time::Instant::now();
    let mut look = tokio::time::interval(LOOK);
    loop {
        tokio::select! {
            got = listener.accept() => {
                if let Ok((stream, _)) = got {
                    last = tokio::time::Instant::now();
                    tokio::spawn(forward::serve(stream, pool.clone(), active.clone()));
                }
            }
            _ = look.tick() => {
                if active.load(Ordering::SeqCst) > 0 {
                    last = tokio::time::Instant::now(); // a long watch or upload is use
                }
                if inode(&path) != made || last.elapsed() >= wait {
                    if inode(&path) == made {
                        let _ = std::fs::remove_file(&path);
                    }
                    return Ok(());
                }
            }
        }
    }
}

fn inode(path: &Path) -> Option<u64> {
    use std::os::unix::fs::MetadataExt as _;
    std::fs::metadata(path).ok().map(|m| m.ino())
}
