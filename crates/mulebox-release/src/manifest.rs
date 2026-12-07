//! What a release holds: `mulebox-<version>-manifest.json`, written and signed on the
//! maintainer's machine (`scripts/sign_release.py`) after checking CI's attestations.
//!
//! ```json
//! {"format": 1, "version": "1.76.0", "tag": "v1.76.0", "commit": "<40 hex>",
//!  "files": [{"program": "mulebox-gateway", "target": "x86_64-unknown-linux-musl",
//!             "sha256": "<64 hex, of the plain binary>"}]}
//! ```

use serde::{Deserialize, Serialize};

use crate::version::Version;

/// A manifest is small; anything larger is not one.
pub const MOST_BYTES: usize = 64 * 1024;
pub const FORMAT: u32 = 1;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Manifest {
    pub format: u32,
    pub version: String,
    pub tag: String,
    pub commit: String,
    pub files: Vec<Entry>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Entry {
    pub program: String,
    pub target: String,
    pub sha256: String,
}

impl Manifest {
    /// Reads and checks a manifest's bytes (after its signature was checked).
    ///
    /// # Errors
    /// Too large, not this format, or a field that is not what it says.
    pub fn parse(bytes: &[u8]) -> Result<Self, String> {
        if bytes.len() > MOST_BYTES {
            return Err("the manifest is too large".into());
        }
        let manifest: Self =
            serde_json::from_slice(bytes).map_err(|e| format!("the manifest: {e}"))?;
        if manifest.format != FORMAT {
            return Err(format!(
                "manifest format {} is not {FORMAT}",
                manifest.format
            ));
        }
        let version = manifest.version()?;
        if manifest.tag != format!("v{version}") {
            return Err(format!(
                "the manifest's tag {:?} is not v{version}",
                manifest.tag
            ));
        }
        if !is_hex(&manifest.commit, 40) {
            return Err("the manifest's commit is not a git commit".into());
        }
        for entry in &manifest.files {
            let plain = |w: &str| {
                (1..=64).contains(&w.len())
                    && w.bytes()
                        .all(|b| b.is_ascii_alphanumeric() || b"-_".contains(&b))
            };
            if !plain(&entry.program) || !plain(&entry.target) || !is_hex(&entry.sha256, 64) {
                return Err(format!(
                    "the manifest's entry for {:?} is not valid",
                    entry.program
                ));
            }
        }
        Ok(manifest)
    }

    /// # Errors
    /// Not a version.
    pub fn version(&self) -> Result<Version, String> {
        Version::parse(&self.version)
    }

    /// The one entry for `program` built for `target`, if the release has it.
    #[must_use]
    pub fn entry(&self, program: &str, target: &str) -> Option<&Entry> {
        let mut found = self
            .files
            .iter()
            .filter(|e| e.program == program && e.target == target);
        let first = found.next();
        if found.next().is_some() {
            return None; // two entries for one file: trust neither
        }
        first
    }
}

fn is_hex(text: &str, len: usize) -> bool {
    text.len() == len && text.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}
