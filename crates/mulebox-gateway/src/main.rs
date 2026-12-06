//! `mulebox-gateway`: the coordinator's gateway for remote access (docs/design.md, Remote access
//! through a relay). For now (M27.4) its store and pairing; serving comes with M27.6.
//!
//!     mulebox-gateway --version
//!     mulebox-gateway --store <dir> request      one JSON request on stdin, its reply on stdout
//!     mulebox-gateway --store <dir> reset-2fa    forget the 2FA secret (a lost phone)
//!
//! Exit 0 with a reply, 1 when the reply refuses, 2 for a usage error.

use std::io::Read as _;
use std::path::PathBuf;
use std::process::ExitCode;
use std::time::{SystemTime, UNIX_EPOCH};

use mulebox_gateway::store::Store;
use mulebox_gateway::{Error, Settings, admin, request};

const USAGE: &str =
    "usage: mulebox-gateway --version | --store <dir> request | --store <dir> reset-2fa";

fn now() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| i64::try_from(d.as_secs()).unwrap_or(i64::MAX))
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let (store, command) = match args.as_slice() {
        [flag] if flag == "--version" || flag == "-V" => {
            println!("{}", mulebox_common::version_line("mulebox-gateway"));
            return ExitCode::SUCCESS;
        }
        [flag, dir, command] if flag == "--store" => (PathBuf::from(dir), command.as_str()),
        _ => {
            eprintln!("{USAGE}");
            return ExitCode::from(2);
        }
    };
    let reply = match command {
        "request" => read_request().and_then(|line| {
            Store::open(&store).map(|s| request::answer(&s, &line, now(), &Settings::default()))
        }),
        "reset-2fa" => Store::open(&store).and_then(|s| {
            admin::reset_2fa(&s, "the gateway's user on the node", now())
                .map(|v| serde_json::json!({"ok": true, "two_factor": v["two_factor"]}))
        }),
        _ => {
            eprintln!("{USAGE}");
            return ExitCode::from(2);
        }
    };
    let reply = reply.unwrap_or_else(|e| request::reply_error(&e));
    println!("{reply}");
    if reply["ok"] == serde_json::Value::Bool(true) {
        ExitCode::SUCCESS
    } else {
        ExitCode::from(1)
    }
}

fn read_request() -> Result<String, Error> {
    let mut line = String::new();
    std::io::stdin()
        .take(request::MAX_BYTES as u64 + 1)
        .read_to_string(&mut line)
        .map_err(|e| Error::refused("remote.request_invalid", format!("stdin: {e}")))?;
    Ok(line)
}
