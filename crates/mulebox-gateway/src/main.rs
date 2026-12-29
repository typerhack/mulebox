//! `mulebox-gateway`: the coordinator's gateway for remote access (docs/design.md, Remote access
//! through a relay): its store and pairing (M27.4), and its service (M27.6).
//!
//!     mulebox-gateway --version
//!     mulebox-gateway --store <dir> serve [--entry <socket>]   the service, under the gateway's
//!                                    own user: dials out to the relay while away mode is on
//!     mulebox-gateway --store <dir> relay set --url <wss://...>   the home's relay token on stdin
//!                                    (asked at a terminal with echo off), never as an argument;
//!                                    a node's first relay is always connected from then on, but
//!                                    with `--for-a-time` after the address
//!     mulebox-gateway systemd-unit [--store <dir>] [--entry <socket>]   the service's unit
//!     mulebox-gateway --store <dir> init [--label <name>]   at a terminal: the trust root and
//!                                    the owner's 2FA secret, kept once a first code came back
//!     mulebox-gateway --store <dir> init --on-page [--label <name>]   the same, with a one-time key
//!                                    for the dashboard in place of the QR code (enroll.rs)
//!     mulebox-gateway --store <dir> request [--unprotected]  one JSON request on stdin, its
//!                                    reply on stdout; --unprotected only for a store under the
//!                                    node's own user, where pairing may set 2FA up itself
//!     mulebox-gateway --store <dir> reset-2fa    forget the 2FA secret (a lost phone)
//!
//! Exit 0 with a reply, 1 when the reply refuses, 2 for a usage error.

use std::io::{BufRead as _, IsTerminal as _, Read as _, Write as _};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use mulebox_gateway::store::Store;
use mulebox_gateway::{
    Error, Settings, admin, enroll, now, relay_link, request, serve, setup, trial,
};

const USAGE: &str = "usage: mulebox-gateway --version | --store <dir> init [--on-page] [--label <name>] \
                     | --store <dir> request [--unprotected] | --store <dir> reset-2fa \
                     | --store <dir> serve [--entry <socket>] | --store <dir> relay set --url \
                     <url> [--for-a-time] | systemd-unit [--store <dir>] [--entry <socket>]";
const STORE: &str = "/var/lib/mulebox-gateway";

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
        ["systemd-unit", rest @ ..] => return print_unit(rest),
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
        ["serve"] => return serve(&dir, Path::new(serve::ENTRY)),
        ["serve", "--entry", entry] => return serve(&dir, Path::new(entry)),
        ["relay", "set", "--url", url] => return relay_set(&dir, url, false),
        ["relay", "set", "--url", url, "--for-a-time"] => return relay_set(&dir, url, true),
        ["init"] => return init(&dir, "home"),
        ["init", "--label", label] => return init(&dir, label),
        ["init", "--on-page"] => return offer(&dir, "home"),
        ["init", "--on-page", "--label", label] => return offer(&dir, label),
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
    trial::answer(dir, &line, now, settings)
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

/// What `init` shows is for a person only: never into a log or another program's output.
fn at_a_terminal() -> bool {
    let person = std::io::stdin().is_terminal() && std::io::stdout().is_terminal();
    if !person {
        eprintln!(
            "mulebox-gateway: init shows the 2FA secret, or its one-time key: run it at a terminal"
        );
    }
    person
}

fn offer(dir: &Path, label: &str) -> ExitCode {
    if !at_a_terminal() {
        return ExitCode::from(2);
    }
    match Store::open(dir).and_then(|s| enroll::offer(&s, label, now())) {
        Ok(Some(key)) => {
            println!("One-time key: {key}");
            println!(
                "Type it on the dashboard, in Settings, 2FA, within {} minutes. It works once.",
                enroll::MINUTES
            );
            ExitCode::SUCCESS
        }
        Ok(None) => {
            println!("2FA is set up already: nothing changed");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("mulebox-gateway: {e} [{}]", e.code());
            ExitCode::from(1)
        }
    }
}

fn init(dir: &Path, label: &str) -> ExitCode {
    if !at_a_terminal() {
        return ExitCode::from(2);
    }
    match setup::init(dir, label, &mut Terminal, &now) {
        Ok(done) if done["made"] == true => {
            println!("2FA is set up: the app now shows the codes mulebox asks for.");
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

fn serve(dir: &Path, entry: &Path) -> ExitCode {
    let config = serve::Config {
        store: dir.to_path_buf(),
        entry: entry.to_path_buf(),
        settings: Settings::default(),
        clock: now,
        silence: mulebox_remote::SILENCE,
    };
    let runtime = match tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()
    {
        Ok(r) => r,
        Err(e) => {
            eprintln!("mulebox-gateway: {e}");
            return ExitCode::from(1);
        }
    };
    match runtime.block_on(serve::run(config, stopped())) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("mulebox-gateway: {e} [{}]", e.code());
            ExitCode::from(1)
        }
    }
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

/// Reads the home's token without showing it: echo off at a terminal (`stty`), else one line on
/// stdin. Never an argument, which any user on the node could read with `ps`.
fn relay_set(dir: &Path, url: &str, for_a_time: bool) -> ExitCode {
    let terminal = std::io::stdin().is_terminal();
    let echo = |on: bool| {
        if terminal {
            let _ = std::process::Command::new("stty")
                .arg(if on { "echo" } else { "-echo" })
                .stdin(std::process::Stdio::inherit())
                .status();
        }
    };
    echo(false); // before the prompt: a token typed or pasted at once is never shown
    if terminal {
        eprint!("the home's token from `mulebox-relay home add` (not shown): ");
    }
    let mut line = String::new();
    let read = std::io::stdin().lock().take(4096).read_line(&mut line);
    echo(true);
    if terminal {
        eprintln!();
    }
    if read.is_err() || line.trim().is_empty() {
        eprintln!("mulebox-gateway: no token given");
        return ExitCode::from(2);
    }
    let by = "the gateway's user on the node";
    let done =
        Store::open(dir).and_then(|s| relay_link::set_up(&s, url, &line, for_a_time, by, now()));
    line.clear();
    match done {
        Ok(kept) => {
            println!(
                "kept: the gateway dials {} {}",
                kept["url"].as_str().unwrap_or_default(),
                if kept["always"] == true {
                    "from now on, until you turn remote access off: always connected"
                } else {
                    "while away mode is on"
                }
            );
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("mulebox-gateway: {e} [{}]", e.code());
            ExitCode::from(1)
        }
    }
}

/// The systemd unit of the service, for the one-time sudo step: run as the gateway's user, which
/// may write only its store and reach only the entry's folder.
fn print_unit(rest: &[&str]) -> ExitCode {
    let (mut store, mut entry) = (STORE, serve::ENTRY);
    let mut words = rest.iter();
    while let Some(word) = words.next() {
        match (*word, words.next()) {
            ("--store", Some(v)) => store = v,
            ("--entry", Some(v)) => entry = v,
            _ => return usage(),
        }
    }
    let entry_dir = Path::new(entry)
        .parent()
        .map_or("/", |p| p.to_str().unwrap_or("/"));
    print!(
        "\
# Written by `mulebox-gateway systemd-unit` (docs/install.md, Remote access: the gateway).
[Unit]
Description=mulebox gateway for remote access
After=network-online.target
Wants=network-online.target

[Service]
User=mulebox-gateway
Group=mulebox-gateway
ExecStart=/usr/local/bin/mulebox-gateway --store {store} serve --entry {entry}
Restart=always
RestartSec=5
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
CapabilityBoundingSet=
ReadWritePaths={store} {entry_dir}

[Install]
WantedBy=multi-user.target
"
    );
    ExitCode::SUCCESS
}
