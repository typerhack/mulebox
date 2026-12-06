//! What mulebox's Rust parts share (docs/phases.md, M28).

pub mod hex;
pub mod qr;

/// mulebox's version, from the repository's VERSION file when this crate was built.
pub const VERSION: &str = env!("MULEBOX_VERSION");

/// The line `<program> --version` prints, as the Python CLI prints `mulebox <version>`.
#[must_use]
pub fn version_line(program: &str) -> String {
    format!("{program} {VERSION}")
}

#[cfg(test)]
mod tests {
    use super::{VERSION, version_line};

    #[test]
    fn the_version_is_the_repositorys() {
        let file = include_str!("../../../VERSION");
        assert_eq!(VERSION, file.trim());
    }

    #[test]
    fn the_version_line_names_the_program() {
        assert_eq!(
            version_line("mulebox-relay"),
            format!("mulebox-relay {VERSION}")
        );
    }
}
