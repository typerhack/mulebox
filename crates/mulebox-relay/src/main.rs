//! `mulebox-relay`: the relay on a VPS for remote access (docs/design.md, Remote access through
//! a relay). Only `--version` for now; serving comes with M27.5.

use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.as_slice() {
        [flag] if flag == "--version" || flag == "-V" => {
            println!("{}", mulebox_common::version_line("mulebox-relay"));
            ExitCode::SUCCESS
        }
        _ => {
            eprintln!("usage: mulebox-relay --version (the relay itself comes with M27.5)");
            ExitCode::from(2)
        }
    }
}
