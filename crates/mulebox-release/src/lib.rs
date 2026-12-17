//! Releases mulebox trusts by signature, not by where they came from (docs/design.md, Upgrading
//! the gateway with no password, M27.17).
//!
//! - [`version`]: `MAJOR.MINOR.PATCH`, compared as numbers.
//! - [`manifest`]: what a release holds, program by program and target by target, with the
//!   SHA-256 of each plain binary.
//! - [`signature`]: Ed25519 over a manifest's exact bytes, checked against [`keys`], the public
//!   keys compiled in (the one in use and an offline spare).
//! - [`upgrade`]: what the root program `mulebox-gateway-upgrade` does for each program it keeps
//!   (the gateway and the slices service, [`program`], [`report`]), with every path and the
//!   service passed in ([`layout`], [`service`]), so it is tested without root.

pub mod files;
pub mod keys;
pub mod layout;
pub mod manifest;
pub mod program;
pub mod report;
pub mod service;
pub mod setup;
pub mod signature;
pub mod upgrade;
pub mod version;

/// The target this program was built for (build.rs).
pub const TARGET: &str = env!("MULEBOX_TARGET");

/// The SHA-256 of `bytes`, as lowercase hex.
#[must_use]
pub fn sha256_hex(bytes: &[u8]) -> String {
    mulebox_common::hex::encode(
        aws_lc_rs::digest::digest(&aws_lc_rs::digest::SHA256, bytes).as_ref(),
    )
}
