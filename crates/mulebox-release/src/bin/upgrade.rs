//! `mulebox-gateway-upgrade`: upgrades the gateway's service from a release the maintainer signed,
//! run by the node's user through one sudoers rule, with no password (docs/design.md, Upgrading
//! the gateway with no password).
//!
//!     mulebox-gateway-upgrade                  upgrade from the user's ~/.mulebox/upgrade/
//!     mulebox-gateway-upgrade --setup <user>   once, with sudo: its settings and sudoers rule
//!     mulebox-gateway-upgrade --version
//!
//! Exit 0 upgraded or already this version, 1 failed (the version before back in place),
//! 2 usage, 4 refused (not signed, not newer, not this target, not set up). Its last line says
//! which, as `mulebox-gateway-upgrade: <outcome>: <words>`.

use std::io::Write as _;
use std::path::Path;
use std::process::ExitCode;

use mulebox_release::layout::Layout;
use mulebox_release::service::Systemd;
use mulebox_release::upgrade::{self, Outcome};
use mulebox_release::version::Version;
use mulebox_release::{TARGET, keys, setup};

const NAME: &str = "mulebox-gateway-upgrade";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let layout = Layout::system();
    match args
        .iter()
        .map(String::as_str)
        .collect::<Vec<_>>()
        .as_slice()
    {
        [] => upgrade(&layout),
        ["--version" | "-V"] => {
            println!("{}", mulebox_common::version_line(NAME));
            ExitCode::SUCCESS
        }
        ["--setup", user] => {
            match setup::run(
                &layout,
                user,
                Path::new("/etc/passwd"),
                Path::new("/usr/sbin/visudo"),
            ) {
                Ok(folder) => end(
                    0,
                    "set up",
                    &format!("{user} may upgrade from {}", folder.display()),
                ),
                Err(why) => end(1, "failed", &why),
            }
        }
        _ => {
            eprintln!("usage: {NAME} [--setup <user> | --version]");
            ExitCode::from(2)
        }
    }
}

fn upgrade(layout: &Layout) -> ExitCode {
    let staged = match setup::staging(layout) {
        Ok(folder) => folder,
        Err(why) => return end(4, "refused", &why),
    };
    let Ok(floor) = Version::parse(mulebox_common::VERSION) else {
        return end(1, "failed", "this upgrader's own version cannot be read");
    };
    // Never stopped by its output: a caller can close the pipe it reads.
    let mut say = |line: &str| {
        let _ = writeln!(std::io::stdout(), "{NAME}: {line}");
    };
    match upgrade::run(
        layout,
        &staged,
        keys::TRUSTED,
        TARGET,
        floor,
        &Systemd::gateway(),
        &mut say,
    ) {
        Ok(Outcome::Upgraded { from, to }) => end(0, "upgraded", &format!("{from} -> {to}")),
        Ok(Outcome::Already(version)) => end(0, "already", &version),
        Err(f) if f.refused => end(4, "refused", &f.message),
        Err(f) => end(1, "failed", &f.message),
    }
}

fn end(code: u8, outcome: &str, words: &str) -> ExitCode {
    let _ = writeln!(std::io::stdout(), "{NAME}: {outcome}: {words}");
    ExitCode::from(code)
}
