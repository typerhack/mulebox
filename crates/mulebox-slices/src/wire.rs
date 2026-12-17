//! A request as it comes off the socket: one flat object read field by field, so parsing builds
//! no tree of values, and a command's words are counted as they are read. What one request may
//! hold in memory is its line (1 MiB) and at most `MAX_ARGV` bytes of `MAX_ARGV_WORDS` words.

use std::fmt;

use serde::de::{IgnoredAny, SeqAccess, Visitor};
use serde::{Deserialize, Deserializer};

/// The longest command, its words' bytes together.
pub const MAX_ARGV: usize = 256 * 1024;
/// The most words a command may have.
pub const MAX_ARGV_WORDS: usize = 4096;

#[derive(Deserialize, Default)]
#[serde(deny_unknown_fields)]
pub struct Wire {
    pub v: Option<u64>,
    pub op: Option<String>,
    pub slot: Option<String>,
    pub level: Option<String>,
    pub kind: Option<String>,
    pub argv: Option<Argv>,
    pub cwd: Option<String>,
    pub runtime_s: Option<u64>,
    pub weight: Option<u64>,
    pub on: Option<bool>,
}

impl Wire {
    /// The fields present, besides `v` and `op`.
    #[must_use]
    pub fn present(&self) -> Vec<&'static str> {
        let fields = [
            ("slot", self.slot.is_some()),
            ("level", self.level.is_some()),
            ("kind", self.kind.is_some()),
            ("argv", self.argv.is_some()),
            ("cwd", self.cwd.is_some()),
            ("runtime_s", self.runtime_s.is_some()),
            ("weight", self.weight.is_some()),
            ("on", self.on.is_some()),
        ];
        fields.iter().filter(|(_, p)| *p).map(|(f, _)| *f).collect()
    }
}

/// A command as read: its words, or too long (the rest skipped, never kept).
#[derive(Debug, PartialEq, Eq)]
pub enum Argv {
    Words(Vec<String>),
    TooLong,
}

impl<'de> Deserialize<'de> for Argv {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        d.deserialize_seq(Words)
    }
}

struct Words;

impl<'de> Visitor<'de> for Words {
    type Value = Argv;

    fn expecting(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("a list of words")
    }

    fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Argv, A::Error> {
        let (mut words, mut bytes) = (Vec::new(), 0usize);
        while let Some(word) = seq.next_element::<String>()? {
            bytes += word.len();
            if bytes > MAX_ARGV || words.len() == MAX_ARGV_WORDS {
                drop(words);
                while seq.next_element::<IgnoredAny>()?.is_some() {}
                return Ok(Argv::TooLong);
            }
            words.push(word);
        }
        Ok(Argv::Words(words))
    }
}

/// Only the request's `op` and `slot`, everything else skipped: for the audit line of a request
/// refused before it was read whole.
#[derive(Deserialize)]
pub struct Peek {
    pub op: Option<String>,
    pub slot: Option<String>,
}

#[cfg(test)]
mod tests {
    use super::{Argv, MAX_ARGV_WORDS, Wire};

    fn argv(json: &str) -> Argv {
        let wire: Wire = serde_json::from_str(&format!(r#"{{"argv": {json}}}"#)).unwrap();
        wire.argv.unwrap()
    }

    #[test]
    fn words_are_counted_as_they_are_read() {
        assert_eq!(
            argv(r#"["a", "b"]"#),
            Argv::Words(vec!["a".into(), "b".into()])
        );
        let many = vec!["\"\""; MAX_ARGV_WORDS + 1].join(",");
        assert_eq!(argv(&format!("[{many}]")), Argv::TooLong);
        let long = format!(r#"["{}", "x"]"#, "y".repeat(256 * 1024));
        assert_eq!(argv(&long), Argv::TooLong);
    }
}
