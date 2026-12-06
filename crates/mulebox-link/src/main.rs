//! `mulebox-link`: the dev machine's side of remote access (docs/design.md, Remote access through
//! a relay). For now (M27.4) what pairing needs; holding sessions comes with M27.7.
//!
//!     mulebox-link --version
//!     mulebox-link key --out <path>   make the device key there (never over a file), print its
//!                                     public half as JSON; the private key never leaves the file
//!     mulebox-link qr                 the text on stdin as a QR code for a terminal
//!
//! Exit 0, 1 when it could not, 2 for a usage error.

use std::io::Read as _;
use std::path::Path;
use std::process::ExitCode;

use mulebox_tls::{Algorithm, Key};
use qrcode::QrCode;
use qrcode::render::unicode::Dense1x2;

const USAGE: &str = "usage: mulebox-link --version | key --out <path> | qr";
/// An `otpauth://` address is about 120 bytes; nothing longer is drawn.
const MAX_QR_TEXT: u64 = 1024;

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
        .take(MAX_QR_TEXT + 1)
        .read_to_string(&mut text)
        .map_err(|e| format!("stdin: {e}"))?;
    let text = text.trim();
    if text.is_empty() || text.len() as u64 > MAX_QR_TEXT {
        return Err(format!("give 1 to {MAX_QR_TEXT} bytes of text on stdin"));
    }
    let code = QrCode::new(text.as_bytes()).map_err(|e| e.to_string())?;
    let picture = code
        .render::<Dense1x2>()
        .dark_color(Dense1x2::Light)
        .light_color(Dense1x2::Dark)
        .quiet_zone(true)
        .build();
    println!("{picture}");
    Ok(())
}
