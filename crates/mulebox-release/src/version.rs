//! A release's version, `MAJOR.MINOR.PATCH`, each part at most five digits, compared as numbers
//! (so 1.10.0 is newer than 1.9.0, and no huge number can stand in the way of later releases).

use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Version(pub u32, pub u32, pub u32);

impl Version {
    /// # Errors
    /// Anything but three parts of 1 to 5 digits.
    pub fn parse(text: &str) -> Result<Self, String> {
        let parts: Vec<&str> = text.split('.').collect();
        let number = |p: &str| {
            (!p.is_empty() && p.len() <= 5 && p.bytes().all(|b| b.is_ascii_digit()))
                .then(|| p.parse::<u32>().ok())
                .flatten()
        };
        match parts.as_slice() {
            [a, b, c] => match (number(a), number(b), number(c)) {
                (Some(a), Some(b), Some(c)) => Ok(Self(a, b, c)),
                _ => Err(format!("{text:?} is not a version (MAJOR.MINOR.PATCH)")),
            },
            _ => Err(format!("{text:?} is not a version (MAJOR.MINOR.PATCH)")),
        }
    }
}

impl fmt::Display for Version {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}.{}.{}", self.0, self.1, self.2)
    }
}

#[cfg(test)]
mod tests {
    use super::Version;

    #[test]
    fn versions_compare_as_numbers_and_odd_ones_are_refused() {
        assert!(Version::parse("1.10.0").unwrap() > Version::parse("1.9.9").unwrap());
        for bad in [
            "1.2",
            "1.2.3.4",
            "1.2.x",
            "1..2",
            "01.2.3x",
            "123456.0.0",
            " 1.2.3",
            "",
        ] {
            assert!(Version::parse(bad).is_err(), "{bad}");
        }
        assert_eq!(Version::parse("1.75.0").unwrap().to_string(), "1.75.0");
    }
}
