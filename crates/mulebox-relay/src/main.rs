//! `mulebox-relay`: the relay on a VPS for remote access (docs/design.md, Remote access through
//! a relay, The relay). `mulebox relay` (mulebox/relay/) installs it and runs these for the owner.
//!
//!     mulebox-relay --version
//!     mulebox-relay serve [--config <file>]        serve until stopped (its systemd service)
//!     mulebox-relay check [--config <file>]        check the settings and say what they are
//!     mulebox-relay --state <dir> home add <name> [--replace]   a home's token, shown once
//!     mulebox-relay --state <dir> home remove <name>
//!     mulebox-relay --state <dir> home list [--json]
//!     mulebox-relay --state <dir> until             the time it stops by itself, on stdin
//!                                                   (until.rs; away mode), `no end`, `nodes on|off`
//!                                                   or `back <asked> <before>`
//!
//! Exit 0 when done, 1 when it failed (`[relay.<code>]` on stderr), 2 for a usage error.

use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use mulebox_relay::config::Settings;
use mulebox_relay::hub::Hub;
use mulebox_relay::{Error, homes, server, status, until};

const USAGE: &str = "usage: mulebox-relay --version | serve [--config <file>] | check \
                     [--config <file>] | --state <dir> home add <name> [--replace] | --state \
                     <dir> home remove <name> | --state <dir> home list [--json] | --state <dir> until";
const CONFIG: &str = "/etc/mulebox-relay/relay.json";
const SETTLE: std::time::Duration = std::time::Duration::from_secs(2);

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    let done = match args.as_slice() {
        ["--version" | "-V"] => {
            println!("{}", mulebox_common::version_line("mulebox-relay"));
            Ok(())
        }
        ["serve"] => settings(None).and_then(serve),
        ["serve", "--config", file] => settings(Some(file)).and_then(serve),
        ["check"] => settings(None).map(|s| say_settings(&s)),
        ["check", "--config", file] => settings(Some(file)).map(|s| say_settings(&s)),
        ["--state", dir, "home", rest @ ..] => home(Path::new(dir), rest),
        ["--state", dir, "until"] => set_until(Path::new(dir)),
        _ => {
            eprintln!("{USAGE}");
            return ExitCode::from(2);
        }
    };
    match done {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) if e.code == "usage.invalid" => {
            eprintln!("{USAGE}");
            ExitCode::from(2)
        }
        Err(e) => {
            eprintln!("mulebox-relay: {e} [{}]", e.code);
            ExitCode::from(1)
        }
    }
}

/// The settings file named, else the installed one when it is there, else the defaults.
fn settings(file: Option<&str>) -> Result<Settings, Error> {
    match file {
        Some(file) => Settings::load(Path::new(file)),
        None if Path::new(CONFIG).exists() => Settings::load(Path::new(CONFIG)),
        None => {
            let s = Settings::default();
            s.check()?;
            Ok(s)
        }
    }
}

fn say_settings(s: &Settings) {
    println!(
        "listens on {}, state in {}, {} connections at most",
        s.listen,
        s.state.display(),
        s.max_connections
    );
}

fn serve(settings: Settings) -> Result<(), Error> {
    let runtime = tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()?;
    runtime.block_on(async move {
        let listener = tokio::net::TcpListener::bind(settings.listen)
            .await
            .map_err(|e| Error::new("relay.listen", format!("{}: {e}", settings.listen)))?;
        server::log(&format!(
            "{} listens on {}",
            mulebox_common::version_line("mulebox-relay"),
            settings.listen
        ));
        let status_file: Option<PathBuf> = settings.status_file.clone();
        let state = settings.state.clone();
        let hub = Hub::new(settings);
        tokio::spawn(status::keep_writing(
            hub.clone(),
            status_file,
            state.clone(),
        ));
        let ends = async move {
            tokio::select! {
                () = stopped() => {}
                held = until::reached(state) => {
                    server::log("its time ended");
                    // Kept until the process is gone: a switch at this moment waits, then starts it anew.
                    std::mem::forget(held);
                }
            }
        };
        server::serve(listener, hub, ends).await;
        server::log("stopped");
        Ok(())
    })
}

async fn stopped() {
    let kind = tokio::signal::unix::SignalKind::terminate();
    let Ok(mut term) = tokio::signal::unix::signal(kind) else {
        return std::future::pending().await;
    };
    tokio::select! {
        _ = term.recv() => {}
        _ = tokio::signal::ctrl_c() => {}
    }
}

/// What stdin says (until.rs) into the state folder, and what came of it as JSON. `can` names the words an
/// older relay refuses, so that a dev machine uses them only where they are known.
fn set_until(state: &Path) -> Result<(), Error> {
    let mut input = String::new();
    std::io::stdin().take(64).read_to_string(&mut input)?;
    let lock = until::lock(state)?;
    let told = match lock.tell(&input, mulebox_relay::unix_now())? {
        until::Told::Until { until, was, nodes } => {
            serde_json::json!({ "until": until, "was": was, "nodes": nodes, "can": ["back"] })
        }
        until::Told::NoEnd => serde_json::json!({ "until": null }),
        until::Told::Nodes(on) => serde_json::json!({ "nodes": on }),
        until::Told::Back { done, nodes, until } => {
            serde_json::json!({ "back": done, "nodes": nodes, "until": until })
        }
    };
    let waited = lock.waited;
    drop(lock);
    if waited {
        // Perhaps for a relay that has just ended: systemd must have seen it go, or the `systemctl
        // start` that follows finds it running and does nothing.
        std::thread::sleep(SETTLE);
    }
    println!("{told}");
    Ok(())
}

fn home(state: &Path, rest: &[&str]) -> Result<(), Error> {
    match rest {
        ["add", name] => println!("{}", homes::add(state, name, false)?),
        ["add", name, "--replace"] => println!("{}", homes::add(state, name, true)?),
        ["remove", name] => homes::remove(state, name)?,
        ["list"] => {
            for h in homes::list(state)? {
                println!(
                    "{}  made {}  token {}...",
                    h.name,
                    h.made,
                    mulebox_relay::token::short(&h.hash)
                );
            }
        }
        ["list", "--json"] => {
            let rows: Vec<serde_json::Value> = homes::list(state)?
                .into_iter()
                .map(|h| serde_json::json!({"name": h.name, "made": h.made}))
                .collect();
            println!("{}", serde_json::json!({ "homes": rows }));
        }
        _ => return Err(Error::new("usage.invalid", "")),
    }
    Ok(())
}
