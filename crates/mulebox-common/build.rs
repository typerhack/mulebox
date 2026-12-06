//! Reads the repository's VERSION (the one place the version lives, AGENTS.md) into the build.

use std::fs;
use std::path::Path;

fn main() {
    let path = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../VERSION");
    println!("cargo::rerun-if-changed={}", path.display());
    let text = fs::read_to_string(&path).expect("VERSION at the repository's top");
    let version = text.trim();
    let parts: Vec<&str> = version.split('.').collect();
    assert!(
        parts.len() == 3
            && parts
                .iter()
                .all(|p| !p.is_empty() && p.bytes().all(|b| b.is_ascii_digit())),
        "VERSION must be MAJOR.MINOR.PATCH, found {version:?}"
    );
    println!("cargo::rustc-env=MULEBOX_VERSION={version}");
}
