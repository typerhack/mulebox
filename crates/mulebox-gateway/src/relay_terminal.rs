//! `mulebox-gateway relay set|add`: a relay given by the gateway's own user at the node's terminal, its home
//! token on stdin; `relay decoy`: the hash of the decoy on its VPS (decoy.rs). No 2FA code: whoever is that user holds the store itself.

use std::io::{BufRead as _, IsTerminal as _, Read as _};
use std::path::Path;
use std::process::ExitCode;

use mulebox_gateway::store::Store;
use mulebox_gateway::{Error, always, decoy, now, relay_link, relays};

const BY: &str = "the gateway's user on the node";
const TOLD: &str = "if the decoy token on its VPS is ever used, the dashboard tells you";
const LOST: &str = "this relay had an alarm for a break-in (a decoy on its VPS) and is no longer watched: the line \
                    given had no hash of one. Give it with `relay decoy`, from `mulebox relay install` on the VPS";

/// Runs the words after `relay`; None when they are not a command.
pub fn run(dir: &Path, words: &[&str]) -> Option<ExitCode> {
    match words {
        ["decoy"] => return Some(take_decoy(dir, None)),
        ["decoy", "--name", name] => return Some(take_decoy(dir, Some(name))),
        _ => {}
    }
    let (words, for_a_time) = match words {
        [words @ .., "--for-a-time"] => (words, true),
        _ => (words, false),
    };
    let (name, url) = match words {
        ["set", "--url", url] => (None, *url),
        ["add", "--name", name, "--url", url] => (Some(*name), *url),
        _ => return None,
    };
    let Some(token) = read_line("the home's token from `mulebox relay home add`", false) else {
        eprintln!("mulebox-gateway: no token given");
        return Some(ExitCode::from(2));
    };
    let done = Store::open(dir).and_then(|store| match name {
        None => relay_link::set_up(&store, url, &token, for_a_time, BY, now()).map(|kept| {
            let url = kept["url"].as_str().unwrap_or_default().to_owned();
            (url, kept["always"] == true)
        }),
        Some(name) => add(&store, name, url, &token, for_a_time),
    });
    Some(match done {
        Ok((url, always)) => {
            println!(
                "kept: the gateway dials {url} {}",
                if always {
                    "from now on, until you turn remote access off: always connected"
                } else {
                    "while away mode is on"
                }
            );
            if name.is_some() {
                println!("no machine uses it yet: pick who does on the dashboard, Remote access");
            }
            if decoy::split(token.trim()).1.is_some() {
                println!("{TOLD}");
            }
            let all = relays::load(dir, now()).unwrap_or_default();
            if (all.iter()).any(|r| r.config.url == url && decoy::lost(dir, r)) {
                eprintln!("{LOST}");
            }
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("mulebox-gateway: {e} [{}]", e.code());
            ExitCode::from(1)
        }
    })
}

fn add(
    store: &Store,
    name: &str,
    url: &str,
    token: &str,
    for_a_time: bool,
) -> Result<(String, bool), Error> {
    let config = relays::to_add(store, Some(name), url, token, now())?;
    let id = relays::add(store, &config, BY, now())?;
    if !for_a_time {
        always::on(store, &id, BY, now())?;
    }
    Ok((config.url, !for_a_time))
}

/// The hash of the decoy on the VPS of the relay called `name`, or of the first.
fn take_decoy(dir: &Path, name: Option<&str>) -> ExitCode {
    let Some(hash) = read_line("the decoy's hash from `mulebox relay install`", true) else {
        eprintln!("mulebox-gateway: no hash given");
        return ExitCode::from(2);
    };
    let done = Store::open(dir).and_then(|store| {
        let all = relays::load(dir, now())?;
        let id = match name {
            None => relays::asked(&store, None, now())?,
            Some(name) => (all.iter().find(|r| r.name().eq_ignore_ascii_case(name)))
                .map(|r| r.id.clone())
                .ok_or_else(|| {
                    Error::refused("remote.relay_unset", format!("no relay is called {name}"))
                })?,
        };
        match decoy::checked(&store, &id, &hash, now())? {
            Some(relay) => decoy::set(&store, &relay, &hash, BY, now()),
            None => Ok(()),
        }
    });
    match done {
        Ok(()) => {
            println!("kept: {TOLD}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("mulebox-gateway: {e} [{}]", e.code());
            ExitCode::from(1)
        }
    }
}

/// One line on stdin, asked for at a terminal, with echo off (`stty`) unless it is `plain`. Never an argument,
/// which any user on the node could read with `ps`.
fn read_line(what: &str, plain: bool) -> Option<String> {
    let person = std::io::stdin().is_terminal();
    let terminal = person && !plain;
    let echo = |on: bool| {
        if terminal {
            let _ = std::process::Command::new("stty")
                .arg(if on { "echo" } else { "-echo" })
                .stdin(std::process::Stdio::inherit())
                .status();
        }
    };
    echo(false); // before the prompt: a token typed or pasted at once is never shown
    if person {
        eprint!("{what}{}: ", if plain { "" } else { " (not shown)" });
    }
    let mut line = String::new();
    let read = std::io::stdin().lock().take(4096).read_line(&mut line);
    echo(true);
    if terminal {
        eprintln!();
    }
    (read.is_ok() && !line.trim().is_empty()).then_some(line)
}
