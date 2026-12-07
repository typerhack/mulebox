//! `mulebox-release`: the maintainer's side of signed releases, never shipped (binaries.yml packs
//! only the programs a machine runs).
//!
//!     mulebox-release keygen --out <path>          a new key there (never over a file), 0600;
//!                                                  prints its id and its public key as hex
//!     mulebox-release sign --key <path> <manifest> writes <manifest>.sig
//!     mulebox-release verify <manifest> <sig>      with the keys compiled in; exit 0 or 4

use std::fs::OpenOptions;
use std::io::Write as _;
use std::os::unix::fs::OpenOptionsExt as _;
use std::path::Path;
use std::process::ExitCode;

use mulebox_common::hex;
use mulebox_release::{keys, manifest::Manifest, signature};

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let done = match args.iter().map(String::as_str).collect::<Vec<_>>().as_slice() {
        ["keygen", "--out", path] => keygen(Path::new(path)),
        ["sign", "--key", key, manifest] => sign(Path::new(key), Path::new(manifest)),
        ["verify", manifest, sig] => return verify(Path::new(manifest), Path::new(sig)),
        _ => Err("usage: mulebox-release keygen --out <path> | sign --key <path> <manifest> | verify <manifest> <sig>".into()),
    };
    match done {
        Ok(()) => ExitCode::SUCCESS,
        Err(why) => {
            eprintln!("mulebox-release: {why}");
            ExitCode::from(1)
        }
    }
}

fn keygen(path: &Path) -> Result<(), String> {
    let (private, public) = signature::generate()?;
    let mut file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(path)
        .map_err(|e| format!("{}: {e}", path.display()))?;
    file.write_all(&private).map_err(|e| e.to_string())?;
    println!(
        "id {}\npublic {}",
        signature::key_id(&public),
        hex::encode(&public)
    );
    Ok(())
}

fn sign(key: &Path, manifest: &Path) -> Result<(), String> {
    let bytes = std::fs::read(manifest).map_err(|e| format!("{}: {e}", manifest.display()))?;
    Manifest::parse(&bytes)?; // never sign what a node would refuse to read
    let private = std::fs::read(key).map_err(|e| format!("{}: {e}", key.display()))?;
    let sig = signature::sign(&bytes, &private)?;
    let out = manifest.with_extension("json.sig");
    std::fs::write(&out, sig).map_err(|e| format!("{}: {e}", out.display()))?;
    println!("{}", out.display());
    Ok(())
}

fn verify(manifest: &Path, sig: &Path) -> ExitCode {
    let read = |p: &Path| std::fs::read(p).map_err(|e| format!("{}: {e}", p.display()));
    let checked = read(manifest).and_then(|m| {
        let s =
            String::from_utf8(read(sig)?).map_err(|_| "the signature is not text".to_owned())?;
        let id = signature::verify(&m, &s, keys::TRUSTED)?;
        Manifest::parse(&m).map(|parsed| (id, parsed))
    });
    match checked {
        Ok((id, parsed)) => {
            println!(
                "signed by {id}: mulebox {} ({})",
                parsed.version, parsed.commit
            );
            ExitCode::SUCCESS
        }
        Err(why) => {
            eprintln!("mulebox-release: {why}");
            ExitCode::from(4)
        }
    }
}
