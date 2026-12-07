//! `mulebox-link call`: one request through the relay to the node, with what pairing kept in
//! `~/.mulebox/remote/` (`client/remote_state.py`): the device's key and certificate, the root,
//! the gateway's pinned key, and the relay's address with this device's token. stdin is the
//! request's input, its output goes to stdout, what the node said on stderr to stderr, and it
//! exits as the node's command would. A refusal is said as `[<code>]`, with exit 3 when the
//! node could not be reached and 4 when it refused.

use std::path::{Path, PathBuf};
use std::process::ExitCode;

use mulebox_remote::device::{self, CallError, Credentials, Session};

use crate::local;
use mulebox_remote::dial::{self, DialError};
use mulebox_remote::frames::Open;
use mulebox_tls::{Algorithm, Fingerprint, Key};
use rustls::pki_types::CertificateDer;
use rustls::pki_types::pem::PemObject as _;
use serde_json::Value;

/// `~/.mulebox/remote`.
pub fn default_dir() -> PathBuf {
    std::env::var_os("HOME")
        .map_or_else(PathBuf::new, PathBuf::from)
        .join(".mulebox/remote")
}

fn read(dir: &Path, name: &str) -> Result<String, (u8, String)> {
    std::fs::read_to_string(dir.join(name)).map_err(|e| {
        (
            2,
            format!(
                "{}: {e}; pair this dev machine at home (`mulebox remote pair`) [remote.not_paired]",
                dir.join(name).display()
            ),
        )
    })
}

pub fn credentials(dir: &Path) -> Result<Credentials, (u8, String)> {
    let bad = |what: &str| {
        (
            2,
            format!(
                "{what} in {} is not valid [remote.not_paired]",
                dir.display()
            ),
        )
    };
    let pairing: Value =
        serde_json::from_str(&read(dir, "pairing.json")?).map_err(|_| bad("pairing.json"))?;
    let relay: Value = serde_json::from_str(&read(dir, "relay.json").map_err(|_| {
        (2, "no relay token here: pair again at home once the node's relay is set [remote.not_paired]".to_owned())
    })?)
    .map_err(|_| bad("relay.json"))?;
    let pin = pairing["gateway_pin"]
        .as_str()
        .and_then(|t| t.strip_prefix("sha256:"))
        .and_then(mulebox_common::hex::decode)
        .and_then(|b| <[u8; 32]>::try_from(b).ok())
        .ok_or_else(|| bad("the gateway's pin"))?;
    let url = relay["url"]
        .as_str()
        .ok_or_else(|| bad("the relay's address"))?;
    let target = dial::parse(url).map_err(|e| (2, format!("{e} [relay.unreachable]")))?;
    let key = Key::from_pem(&read(dir, "device.key")?, Algorithm::Ed25519)
        .map_err(|_| bad("device.key"))?;
    Ok(Credentials {
        root: CertificateDer::from_pem_slice(read(dir, "root.crt")?.as_bytes())
            .map_err(|_| bad("root.crt"))?,
        cert: CertificateDer::from_pem_slice(read(dir, "device.crt")?.as_bytes())
            .map_err(|_| bad("device.crt"))?,
        key: key.der(),
        gateway_pin: Fingerprint(pin),
        relay: target,
        token: relay["token"]
            .as_str()
            .ok_or_else(|| bad("the relay token"))?
            .to_owned(),
    })
}

pub fn said(e: &CallError) -> (u8, String) {
    match e {
        CallError::Dial(DialError::Status(404)) => (
            3,
            format!(
                "{e}: the node is not connected to the relay (away mode off on the node), or this \
             device's token is not listed [remote.away_off]"
            ),
        ),
        CallError::Dial(DialError::Status(_)) => (3, format!("{e} [relay.refused]")),
        CallError::Dial(_) => (3, format!("{e} [relay.unreachable]")),
        CallError::Tls(_) | CallError::Broken(_) => (3, format!("{e} [remote.session]")),
        CallError::Bye(bye) => {
            // As error_codes.py registers them: these say the node is out of reach (exit 3).
            let code = match bye.error.as_str() {
                "remote.away_off" | "remote.session_ended" | "remote.session" => 3,
                _ => 4,
            };
            (code, format!("{} [{}]", bye.message, bye.error))
        }
    }
}

pub fn run(dir: &Path, op: &str, words: &[&str]) -> ExitCode {
    let open = Open {
        op: op.to_owned(),
        args: words.iter().map(|w| (*w).to_owned()).collect(),
    };
    let Ok(runtime) = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
    else {
        eprintln!("mulebox-link: could not start its runtime");
        return ExitCode::from(1);
    };
    let done = runtime.block_on(async {
        // Through `mulebox-link hold`'s warm session when it can be used, else a session of its own.
        if let Some(stream) = local::connect(dir).await {
            return Session::over(stream)
                .call(
                    &open,
                    tokio::io::stdin(),
                    tokio::io::stdout(),
                    tokio::io::stderr(),
                )
                .await
                .map_err(|e| said(&e));
        }
        let creds = credentials(dir)?;
        let mut session = device::connect(creds).await.map_err(|e| said(&e))?;
        session
            .call(
                &open,
                tokio::io::stdin(),
                tokio::io::stdout(),
                tokio::io::stderr(),
            )
            .await
            .map_err(|e| said(&e))
    });
    // tokio reads stdin on a thread of its own, which a live call's open stdin keeps in a
    // read: dropping the runtime would wait for it, so a call the gateway ended (a revoked
    // device mid-watch) would hang until stdin closed. The call is over: do not wait.
    runtime.shutdown_background();
    match done {
        Ok(exit) => {
            if let Some(code) = &exit.error {
                eprintln!(
                    "mulebox-link: {} [{code}]",
                    exit.message.as_deref().unwrap_or("refused")
                );
            }
            ExitCode::from(u8::try_from(exit.code).unwrap_or(1))
        }
        Err((code, why)) => {
            eprintln!("mulebox-link: {why}");
            ExitCode::from(code)
        }
    }
}
