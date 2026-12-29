//! The status file (`/run/mulebox-relay/status.json`), written every few seconds while the relay
//! runs, for `mulebox relay status`: which homes are connected and how many connections there
//! are, when it stops by itself, whether nodes in other places keep it on, never a token, a hash or a payload. Also one log line a minute when requests were refused,
//! so a scan does not fill the log line by line.

use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::Duration;

use crate::hub::Hub;
use crate::server::log;
use crate::until;

const EVERY: Duration = Duration::from_secs(5);

/// Writes the status to `path` every few seconds, forever. `state`: the folder with the end time.
pub async fn keep_writing(hub: Arc<Hub>, path: Option<PathBuf>, state: PathBuf) {
    let mut tick = tokio::time::interval(EVERY);
    let mut refused_told = 0u64;
    let mut rounds = 0u32;
    loop {
        tick.tick().await;
        let mut now = hub.snapshot();
        now["until"] = until::end(&state).into();
        now["nodes"] = until::nodes(&state).into();
        if let Some(path) = &path
            && let Err(e) = write(path, &now)
        {
            log(&format!("the status file was not written: {e}"));
        }
        rounds += 1;
        if rounds.is_multiple_of(12) {
            let refused = now["refused"].as_u64().unwrap_or(0);
            if refused > refused_told {
                log(&format!(
                    "refused {} requests in the last minute (404)",
                    refused - refused_told
                ));
            }
            refused_told = refused;
        }
    }
}

fn write(path: &Path, value: &serde_json::Value) -> std::io::Result<()> {
    use std::io::Write as _;
    use std::os::unix::fs::OpenOptionsExt as _;
    let temp = path.with_extension("json.new");
    let _ = std::fs::remove_file(&temp);
    let mut file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o644)
        .open(&temp)?;
    file.write_all(value.to_string().as_bytes())?;
    // readable by `mulebox relay status` without root, whatever the service's umask
    std::fs::set_permissions(&temp, std::os::unix::fs::PermissionsExt::from_mode(0o644))?;
    std::fs::rename(&temp, path)
}
