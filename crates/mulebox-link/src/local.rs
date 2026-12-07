//! The caller's side of `mulebox-link hold`: its socket, the process started when none answers.
//! None when it cannot be used (`MULEBOX_LINK_HOLD=0`, a socket path too long, the process not
//! starting): `call` then connects through the relay itself, as before.

use std::path::Path;
use std::process::{Command, Stdio};
use std::time::Duration;

use tokio::net::UnixStream;

use crate::hold;

const START_WAIT: Duration = Duration::from_secs(3);
const SOCKET_PATH_MAX: usize = 100;
const STEP: Duration = Duration::from_millis(25);

pub async fn connect(dir: &Path) -> Option<UnixStream> {
    if std::env::var("MULEBOX_LINK_HOLD").is_ok_and(|v| v == "0") {
        return None;
    }
    let path = hold::socket(dir);
    if path.as_os_str().len() >= SOCKET_PATH_MAX {
        return None; // a Unix socket's path is limited (104 bytes on macOS)
    }
    if let Ok(stream) = UnixStream::connect(&path).await {
        return Some(stream);
    }
    start(dir)?;
    let deadline = tokio::time::Instant::now() + START_WAIT;
    while tokio::time::Instant::now() < deadline {
        tokio::time::sleep(STEP).await;
        if let Ok(stream) = UnixStream::connect(&path).await {
            return Some(stream);
        }
    }
    None
}

/// Starts `mulebox-link hold` in a process group of its own, so a Ctrl-C on the command that
/// started it does not stop it.
fn start(dir: &Path) -> Option<()> {
    use std::os::unix::process::CommandExt as _;
    let program = std::env::current_exe().ok()?;
    Command::new(program)
        .arg("hold")
        .arg("--dir")
        .arg(dir)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .process_group(0)
        .spawn()
        .ok()
        .map(|_| ())
}
