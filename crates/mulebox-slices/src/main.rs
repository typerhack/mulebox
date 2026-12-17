//! `mulebox-slices`: the root service that keeps each job in a slice of its own (M16.14).
//!
//!     mulebox-slices --version
//!     mulebox-slices serve [--config <file>] [--socket <path>]   the service, as root (Linux)
//!     mulebox-slices exec-env -- <command> [<arg>...]   the launcher every unit starts with:
//!                                    the job's environment from the sealed memfd on stdin
//!     mulebox-slices systemd-unit        the service's unit file, for the install script
//!     mulebox-slices slice-unit --weight <10..100>   mulebox.slice's unit file
//!     mulebox-slices config --uid <uid> --gid <gid>  /etc/mulebox/slices.toml (never root)
//!
//! The three printers write what the one-time install puts in place (install.rs), so the script
//! never formats a file in shell.
//!
//! Exit 0, 1 when the service cannot start, 2 for a usage error (a weight out of range or root
//! as the owner included), 127 when the launcher cannot run its command.

use std::process::ExitCode;

use mulebox_slices::install;

const USAGE: &str = "usage: mulebox-slices --version | serve [--config <file>] [--socket <path>] \
                     | exec-env -- <command> [<arg>...] | systemd-unit \
                     | slice-unit --weight <10..100> | config --uid <uid> --gid <gid>";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    match args.as_slice() {
        ["--version" | "-V"] => {
            println!("{}", mulebox_common::version_line("mulebox-slices"));
            ExitCode::SUCCESS
        }
        ["exec-env", rest @ ..] => mulebox_slices::launcher::run(rest),
        ["systemd-unit"] => printed(Ok(install::service_unit())),
        ["slice-unit", "--weight", weight] => match weight.parse() {
            Ok(w) => printed(install::slice_unit(w)),
            Err(_) => usage(),
        },
        ["config", "--uid", uid, "--gid", gid] => match (uid.parse(), gid.parse()) {
            (Ok(u), Ok(g)) => printed(install::config(u, g)),
            _ => usage(),
        },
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

/// A file's text on stdout, or why not with exit 2.
fn printed(text: Result<String, String>) -> ExitCode {
    match text {
        Ok(text) => {
            print!("{text}");
            ExitCode::SUCCESS
        }
        Err(why) => {
            eprintln!("mulebox-slices: {why}");
            ExitCode::from(2)
        }
    }
}

fn usage() -> ExitCode {
    eprintln!("{USAGE}");
    ExitCode::from(2)
}

#[cfg(target_os = "linux")]
fn serve(config: &str, socket: &str) -> ExitCode {
    use mulebox_slices::linux::{dbus::Dbus, gauge, inspect, server};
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
    let service = Service::new(config, systemd, launcher, inspect::facts)
        .with_gauge(Box::new(gauge::Kernel::default()));
    server::serve(&listener, service);
    ExitCode::from(1)
}

#[cfg(not(target_os = "linux"))]
fn serve(_config: &str, _socket: &str) -> ExitCode {
    eprintln!("mulebox-slices: the service runs on Linux only (cgroup v2 and systemd)");
    ExitCode::from(1)
}
