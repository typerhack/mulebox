//! `mulebox-tray`: mulebox in a Linux desktop's bar (docs/design.md, mulebox in the desktop's bar).
//! `mulebox tray install` puts it in place and starts it at login; nobody runs it by hand.
//!
//!     mulebox-tray --version
//!     mulebox-tray run [--icons <folder>] -- <mulebox> [<argument>...]
//!                         draw what that mulebox says, until stopped; the drawings go to <folder>
//!     mulebox-tray probe  whether this desktop has a tray, as JSON: {"bus", "watcher", "host", "panel"}
//!
//! Exit 0, 1 when the session bus is not there or went away, 2 for a usage error.

use std::path::PathBuf;
use std::process::ExitCode;

use mulebox_tray::bus::watcher;
use mulebox_tray::feeder::Pace;
use mulebox_tray::{app, mulebox::Mulebox};

const USAGE: &str = "usage: mulebox-tray --version | probe | run [--icons <folder>] -- <mulebox> \
                     [<argument>...]";

#[tokio::main(flavor = "current_thread")]
async fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let words: Vec<&str> = args.iter().map(String::as_str).collect();
    let (icons, command) = match words.as_slice() {
        ["--version" | "-V"] => {
            println!("{}", mulebox_common::version_line("mulebox-tray"));
            return ExitCode::SUCCESS;
        }
        ["probe"] => return probe().await,
        ["run", "--icons", folder, "--", command @ ..] => (Some(PathBuf::from(folder)), command),
        ["run", "--", command @ ..] => (None, command),
        _ => (None, &[][..]),
    };
    let command = command.iter().map(ToString::to_string).collect();
    let Some(mulebox) = Mulebox::new(command) else {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    };
    match app::run(mulebox, icons.as_deref(), Pace::default()).await {
        Ok(()) => ExitCode::SUCCESS,
        Err(why) => {
            eprintln!("mulebox-tray: {why}");
            ExitCode::from(1)
        }
    }
}

async fn probe() -> ExitCode {
    let bus = zbus::Connection::session().await;
    let tray = match &bus {
        Ok(bus) => watcher::look(bus).await.unwrap_or_default(),
        Err(_) => watcher::Tray::default(),
    };
    println!(
        "{}",
        serde_json::json!({"bus": bus.is_ok(), "watcher": tray.watcher.is_some(), "host": tray.host,
            "panel": tray.panel})
    );
    ExitCode::SUCCESS
}
