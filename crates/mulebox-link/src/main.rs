//! `mulebox-link`: the dev machine's side of remote access (docs/design.md, Remote access through
//! a relay). What pairing needs (M27.4), a request through the relay (M27.6), and sessions held
//! warm between requests (M27.7, `hold`).
//!
//!     mulebox-link --version
//!     mulebox-link call [--dir <dir>] <op> [<word>...]   one request of the node's streams
//!                                     (`rpc`, `rpc-upload <job> <sha256>`, ...) through the relay,
//!                                     stdin as its input and its output on stdout, exit as the node's
//!     mulebox-link hold [--dir <dir>]   keep sessions warm for this user's calls (`call` starts
//!                                     it by itself; it stops after 30 minutes with none)
//!     mulebox-link key --out <path>   make the device key there (never over a file), print its
//!                                     public half as JSON; the private key never leaves the file
//!     mulebox-link qr                 the text on stdin as a QR code for a terminal
//!     mulebox-link verify-release <manifest> <sig>   a release's manifest checked with the keys
//!                                     compiled in (M27.17); prints the manifest, exit 4 if not
//!
//! Exit 0, 1 when it could not, 2 for a usage error.

use std::io::Read as _;
use std::path::Path;
use std::process::ExitCode;

use mulebox_tls::{Algorithm, Key};

mod call;
mod forward;
mod hold;
mod local;
mod pool;
mod roads;

const USAGE: &str = "usage: mulebox-link --version | key --out <path> | qr | verify-release <manifest> <sig> | hold [--dir <dir>] | call [--dir <dir>] \
                     <op> [<word>...]";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let done = match args
        .iter()
        .map(String::as_str)
        .collect::<Vec<_>>()
        .as_slice()
    {
        ["--version" | "-V"] => {
            println!("{}", mulebox_common::version_line("mulebox-link"));
            Ok(())
        }
        ["key", "--out", path] => make_key(Path::new(path)),
        ["qr"] => draw_qr(),
        ["verify-release", manifest, sig] => {
            return verify_release(Path::new(manifest), Path::new(sig));
        }
        ["hold"] => return hold::run(&call::default_dir()),
        ["hold", "--dir", dir] => return hold::run(Path::new(dir)),
        ["call", "--dir", dir, op, words @ ..] => return call::run(Path::new(dir), op, words),
        ["call", op, words @ ..] if *op != "--dir" => {
            return call::run(&call::default_dir(), op, words);
        }
        _ => {
            eprintln!("{USAGE}");
            return ExitCode::from(2);
        }
    };
    match done {
        Ok(()) => ExitCode::SUCCESS,
        Err(why) => {
            eprintln!("mulebox-link: {why}");
            ExitCode::from(1)
        }
    }
}

fn make_key(path: &Path) -> Result<(), String> {
    let key = Key::generate(Algorithm::Ed25519).map_err(|e| e.to_string())?;
    key.write_private(path)
        .map_err(|e| format!("{}: {e}", path.display()))?;
    let public = key.public();
    let reply = serde_json::json!({
        "algorithm": key.algorithm().name(),
        "public_key": mulebox_common::hex::encode(public.bits()),
        "fingerprint": key.fingerprint().text(),
        "short": key.fingerprint().short(),
    });
    println!("{reply}");
    Ok(())
}

fn draw_qr() -> Result<(), String> {
    let mut text = String::new();
    std::io::stdin()
        .take(mulebox_common::qr::MAX_TEXT as u64 + 1)
        .read_to_string(&mut text)
        .map_err(|e| format!("stdin: {e}"))?;
    let picture = mulebox_common::qr::draw(text.trim()).map_err(|e| format!("{e} on stdin"))?;
    println!("{picture}");
    Ok(())
}

/// Prints the manifest, signature checked, for setup to take the upgrader's SHA-256 from.
fn verify_release(manifest: &Path, sig: &Path) -> ExitCode {
    let read = |p: &Path| std::fs::read(p).map_err(|e| format!("{}: {e}", p.display()));
    let checked = read(manifest).and_then(|bytes| {
        let sig =
            String::from_utf8(read(sig)?).map_err(|_| "the signature is not text".to_owned())?;
        mulebox_release::signature::verify(&bytes, &sig, mulebox_release::keys::TRUSTED)?;
        mulebox_release::manifest::Manifest::parse(&bytes)
    });
    match checked.and_then(|m| serde_json::to_string(&m).map_err(|e| e.to_string())) {
        Ok(json) => {
            println!("{json}");
            ExitCode::SUCCESS
        }
        Err(why) => {
            eprintln!("mulebox-link: {why} [release.unsigned]");
            ExitCode::from(4)
        }
    }
}
