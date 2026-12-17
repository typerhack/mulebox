//! The configuration, `/etc/mulebox/slices.toml`, root's, written at install: the owner's uid and
//! gid (the one identity every unit runs as, and the only caller) and the protocol versions it
//! allows. No request changes it.
//!
//! ```toml
//! owner_uid = 1000
//! owner_gid = 1000
//! protocols = [1]
//! ```
//!
//! Read by a strict parser of exactly these keys (a subset of TOML: no other key, no table, no
//! repeated key), so a root service takes in no general parser for three numbers.

use std::path::Path;

use crate::PROTOCOLS;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Config {
    pub owner_uid: u32,
    pub owner_gid: u32,
    /// The versions this node speaks: those of the file this build also knows.
    pub protocols: Vec<u32>,
}

/// Reads the configuration at `path`.
///
/// # Errors
/// When it cannot be read or is not exactly as above.
pub fn load(path: &Path) -> Result<Config, String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    parse(&text).map_err(|e| format!("{}: {e}", path.display()))
}

/// Parses the configuration's text.
///
/// # Errors
/// An unknown or repeated key, a value that is not as above, a key missing, root as the owner
/// (units would run as root), or no protocol this build speaks.
pub fn parse(text: &str) -> Result<Config, String> {
    let (mut uid, mut gid, mut protocols) = (None, None, None);
    for (n, raw) in text.lines().enumerate() {
        let line = raw.split('#').next().unwrap_or("").trim();
        if line.is_empty() {
            continue;
        }
        let at = n + 1;
        let (key, value) = line
            .split_once('=')
            .ok_or_else(|| format!("line {at}: not `key = value`"))?;
        let (key, value) = (key.trim(), value.trim());
        let slot = match key {
            "owner_uid" => &mut uid,
            "owner_gid" => &mut gid,
            "protocols" => {
                if protocols.is_some() {
                    return Err(format!("line {at}: `protocols` twice"));
                }
                protocols = Some(list(value).ok_or_else(|| format!("line {at}: `protocols`"))?);
                continue;
            }
            _ => return Err(format!("line {at}: unknown key `{key}`")),
        };
        if slot.is_some() {
            return Err(format!("line {at}: `{key}` twice"));
        }
        *slot = Some(number(value).ok_or_else(|| format!("line {at}: `{key}` is not a number"))?);
    }
    let owner = uid.ok_or("`owner_uid` missing")?;
    let group = gid.ok_or("`owner_gid` missing")?;
    if owner == 0 || group == 0 {
        return Err("the owner may not be root: every unit runs as the owner".into());
    }
    let protocols: Vec<u32> = protocols
        .ok_or("`protocols` missing")?
        .into_iter()
        .filter(|v| PROTOCOLS.contains(v))
        .collect();
    if protocols.is_empty() {
        return Err(format!("no protocol this build speaks ({PROTOCOLS:?})"));
    }
    Ok(Config {
        owner_uid: owner,
        owner_gid: group,
        protocols,
    })
}

fn number(s: &str) -> Option<u32> {
    (!s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()))
        .then(|| s.parse().ok())
        .flatten()
}

fn list(s: &str) -> Option<Vec<u32>> {
    let inner = s.strip_prefix('[')?.strip_suffix(']')?.trim();
    if inner.is_empty() {
        return Some(Vec::new());
    }
    inner.split(',').map(|v| number(v.trim())).collect()
}

#[cfg(test)]
mod tests {
    use super::parse;

    #[test]
    fn the_installed_file_reads() {
        let c =
            parse("# written by mulebox\nowner_uid = 1000\nowner_gid = 1001\nprotocols = [1]\n")
                .unwrap();
        assert_eq!(
            (c.owner_uid, c.owner_gid, c.protocols),
            (1000, 1001, vec![1])
        );
    }

    #[test]
    fn versions_this_build_does_not_speak_are_left_out() {
        let c = parse("owner_uid = 1000\nowner_gid = 1000\nprotocols = [1, 9]").unwrap();
        assert_eq!(c.protocols, vec![1]);
        assert!(parse("owner_uid = 1000\nowner_gid = 1000\nprotocols = [9]").is_err());
    }

    #[test]
    fn anything_else_is_refused() {
        for bad in [
            "owner_uid = 0\nowner_gid = 0\nprotocols = [1]",
            "owner_uid = 1000\nowner_gid = 1000\nprotocols = [1]\nshell = 1",
            "owner_uid = 1000\nowner_uid = 1001\nowner_gid = 1000\nprotocols = [1]",
            "owner_uid = -1\nowner_gid = 1000\nprotocols = [1]",
            "owner_uid = 1000\nprotocols = [1]",
            "[owner]\nowner_uid = 1000\nowner_gid = 1000\nprotocols = [1]",
        ] {
            assert!(parse(bad).is_err(), "{bad}");
        }
    }
}
