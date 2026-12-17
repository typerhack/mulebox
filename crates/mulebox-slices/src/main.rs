//! `mulebox-slices`: the root service that keeps each job in a slice of its own (M16.14).
//!
//!     mulebox-slices --version
//!     mulebox-slices serve [--config <file>] [--socket <path>]   the service, as root (Linux)
//!     mulebox-slices exec-env -- <command> [<arg>...]   the launcher every unit starts with:
//!                                    the job's environment from the sealed memfd on stdin
//!
//! Exit 0, 1 when the service cannot start, 2 for a usage error, 127 when the launcher cannot
//! run its command.

use std::process::ExitCode;

const USAGE: &str = "usage: mulebox-slices --version | serve [--config <file>] [--socket <path>] \
                     | exec-env -- <command> [<arg>...]";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    match args.as_slice() {
        ["--version" | "-V"] => {
            println!("{}", mulebox_common::version_line("mulebox-slices"));
            ExitCode::SUCCESS
        }
        ["exec-env", rest @ ..] => mulebox_slices::launcher::run(rest),
        ["serve", rest @ ..] => {
            let (mut config, mut socket) = (mulebox_slices::CONFIG, mulebox_slices::SOCKET);
            let mut words = rest.iter();
            while let Some(word) = words.next() {
                match (*word, words.next()) {
                    ("--config", Some(v)) => config = v,
                    ("--socket", Some(v)) => socket = v,
                    _ => return usage(),
                }
            }
            serve(config, socket)
        }
        _ => usage(),
    }
}

fn usage() -> ExitCode {
    eprintln!("{USAGE}");
    ExitCode::from(2)
}

#[cfg(target_os = "linux")]
fn serve(config: &str, socket: &str) -> ExitCode {
    use mulebox_slices::linux::{dbus::Dbus, inspect, server};
    use mulebox_slices::service::Service;

    let fail = |what: &str, e: &dyn std::fmt::Display| {
        eprintln!("mulebox-slices: {what}: {e}");
        ExitCode::from(1)
    };
    let config = match mulebox_slices::config::load(std::path::Path::new(config)) {
        Ok(c) => c,
        Err(e) => return fail("the configuration", &e),
    };
    // The launcher is this program, from its root-owned folder.
    let launcher = match std::env::current_exe() {
        Ok(p) => p.to_string_lossy().into_owned(),
        Err(e) => return fail("this program's path", &e),
    };
    let listener = match server::bind(socket.as_ref(), config.owner_uid, config.owner_gid, 0) {
        Ok(l) => l,
        Err(e) => return fail(socket, &e),
    };
    let systemd = match Dbus::system() {
        Ok(s) => s,
        Err(e) => return fail("the system bus", &e),
    };
    eprintln!(
        "mulebox-slices {} listening on {socket} for uid {}",
        mulebox_common::VERSION,
        config.owner_uid
    );
    let service = Service::new(config, systemd, launcher, inspect::facts);
    server::serve(&listener, service);
    ExitCode::from(1)
}

#[cfg(not(target_os = "linux"))]
fn serve(_config: &str, _socket: &str) -> ExitCode {
    eprintln!("mulebox-slices: the service runs on Linux only (cgroup v2 and systemd)");
    ExitCode::from(1)
}
