//! `mulebox-gateway`: the coordinator's gateway for remote access (docs/design.md, Remote access
//! through a relay). For now (M27.4) its store and pairing; serving comes with M27.6.
//!
//!     mulebox-gateway --version
//!     mulebox-gateway --store <dir> init [--label <name>]   at a terminal: the trust root and
//!                                    the owner's 2FA secret, kept once a first code came back
//!     mulebox-gateway --store <dir> request [--unprotected]  one JSON request on stdin, its
//!                                    reply on stdout; --unprotected only for a store under the
//!                                    node's own user, where pairing may set 2FA up itself
//!     mulebox-gateway --store <dir> reset-2fa    forget the 2FA secret (a lost phone)
//!
//! Exit 0 with a reply, 1 when the reply refuses, 2 for a usage error.

use std::io::{BufRead as _, IsTerminal as _, Read as _, Write as _};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::time::{SystemTime, UNIX_EPOCH};

use mulebox_gateway::store::Store;
use mulebox_gateway::{Error, Settings, admin, request, setup};

const USAGE: &str = "usage: mulebox-gateway --version | --store <dir> init [--label <name>] \
                     | --store <dir> request [--unprotected] | --store <dir> reset-2fa";

fn now() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| i64::try_from(d.as_secs()).unwrap_or(i64::MAX))
}

fn usage() -> ExitCode {
    eprintln!("{USAGE}");
    ExitCode::from(2)
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    let (dir, rest) = match args.as_slice() {
        ["--version" | "-V"] => {
            println!("{}", mulebox_common::version_line("mulebox-gateway"));
            return ExitCode::SUCCESS;
        }
        ["--store", dir, rest @ ..] => (PathBuf::from(dir), rest),
        _ => return usage(),
    };
    let reply = match rest {
        ["request"] => answer(&dir, &Settings::default()),
        ["request", "--unprotected"] => answer(
            &dir,
            &Settings {
                setup_at_pairing: true,
                ..Settings::default()
            },
        ),
        ["reset-2fa"] => Store::open(&dir).and_then(|s| {
            admin::reset_2fa(&s, "the gateway's user on the node", now())
                .map(|v| serde_json::json!({"ok": true, "two_factor": v["two_factor"]}))
        }),
        ["init"] => return init(&dir, "home"),
        ["init", "--label", label] => return init(&dir, label),
        _ => return usage(),
    };
    let reply = reply.unwrap_or_else(|e| request::reply_error(&e));
    println!("{reply}");
    if reply["ok"] == serde_json::Value::Bool(true) {
        ExitCode::SUCCESS
    } else {
        ExitCode::from(1)
    }
}

fn answer(dir: &Path, settings: &Settings) -> Result<serde_json::Value, Error> {
    let line = read_request()?;
    Store::open(dir).map(|s| request::answer(&s, &line, now(), settings))
}

fn read_request() -> Result<String, Error> {
    let mut line = String::new();
    std::io::stdin()
        .take(request::MAX_BYTES as u64 + 1)
        .read_to_string(&mut line)
        .map_err(|e| Error::refused("remote.request_invalid", format!("stdin: {e}")))?;
    Ok(line)
}

/// The owner at the node's terminal: the QR code on stdout, codes typed on stdin.
struct Terminal;

impl setup::Owner for Terminal {
    fn show(&mut self, text: &str) {
        println!("{text}");
    }

    fn code(&mut self) -> Option<String> {
        print!("code from the app: ");
        let _ = std::io::stdout().flush();
        let mut line = String::new();
        match std::io::stdin().lock().read_line(&mut line) {
            Ok(n) if n > 0 => Some(line.trim().to_owned()),
            _ => None,
        }
    }
}

fn init(dir: &Path, label: &str) -> ExitCode {
    // The secret is shown only to a person: never into a log or another program's output.
    if !std::io::stdin().is_terminal() || !std::io::stdout().is_terminal() {
        eprintln!(
            "mulebox-gateway: init shows the 2FA secret and asks a code: run it at a terminal"
        );
        return ExitCode::from(2);
    }
    match setup::init(dir, label, &mut Terminal, &now) {
        Ok(done) if done["made"] == true => {
            println!("2FA is set up. Pair a dev machine with `mulebox remote pair`, at home.");
            println!(
                "the gateway's key: {}",
                done["gateway_short"].as_str().unwrap_or("")
            );
            ExitCode::SUCCESS
        }
        Ok(_) => {
            println!(
                "2FA is set up already: nothing changed (reset-2fa first to make a new secret)"
            );
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("mulebox-gateway: {e} [{}]", e.code());
            ExitCode::from(1)
        }
    }
}
