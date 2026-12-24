//! The icons: the four states of the mule head (option B, docs/design-system/m31/bar.html) and the
//! Lucide outlines beside the menu's rows, from assets/tray/ (`tools/tray_icons.py`).
//!
//! The head goes to the desktop by name, `mulebox-<state>-symbolic`, from a folder this program
//! writes, so the desktop gives it its own colour. A desktop that finds no file by that name takes
//! the pixels sent beside it, in a grey readable on a light and on a dark panel.

use std::collections::BTreeMap;
use std::path::Path;
use std::sync::OnceLock;

use crate::feed::State;
use crate::{png, raster};

/// `GREY` of `tools/tray_icons.py`.
pub const GREY: [u8; 3] = [0x8a, 0x8a, 0x8a];
const SIZES: [u8; 5] = [16, 22, 24, 32, 48];
const ROW_SIZE: u8 = 32;

macro_rules! rows {
    ($($name:literal),* $(,)?) => {
        [$(($name, include_str!(concat!("../../../assets/tray/rows/", $name, ".svg")))),*]
    };
}

static ROWS: &[(&str, &str)] = &rows![
    "ban",
    "bot",
    "circle-check",
    "circle-pause",
    "circle-slash",
    "circle-x",
    "clock",
    "ellipsis",
    "external-link",
    "eye-off",
    "hourglass",
    "house",
    "laptop",
    "layout-dashboard",
    "log-in",
    "pause",
    "play",
    "radio",
    "rotate-cw",
    "server",
    "triangle-alert",
    "unplug",
    "wifi-off",
];

/// The icon's name, as the desktop looks it up.
#[must_use]
pub fn name(state: State) -> &'static str {
    match state {
        State::Idle => "mulebox-idle-symbolic",
        State::Running => "mulebox-running-symbolic",
        State::NeedsYou => "mulebox-needs-you-symbolic",
        State::Unreachable => "mulebox-unreachable-symbolic",
    }
}

fn svg(state: State) -> &'static str {
    match state {
        State::Idle => include_str!("../../../assets/tray/mulebox-idle-symbolic.svg"),
        State::Running => include_str!("../../../assets/tray/mulebox-running-symbolic.svg"),
        State::NeedsYou => include_str!("../../../assets/tray/mulebox-needs-you-symbolic.svg"),
        State::Unreachable => {
            include_str!("../../../assets/tray/mulebox-unreachable-symbolic.svg")
        }
    }
}

/// One picture as the tray's protocol wants it: width, height, and ARGB bytes.
pub type Pixmap = (i32, i32, Vec<u8>);

/// The state's icon in every size a bar may ask for.
#[must_use]
pub fn pixmaps(state: State) -> Vec<Pixmap> {
    let [r, g, b] = GREY;
    SIZES
        .iter()
        .filter_map(|size| {
            let alpha = raster::coverage(svg(state), *size)?;
            let argb = alpha.iter().flat_map(|a| [*a, r, g, b]).collect();
            Some((i32::from(*size), i32::from(*size), argb))
        })
        .collect()
}

/// A row's icon as a PNG, by its Lucide name; None for one this program does not have.
#[must_use]
pub fn row(name: &str) -> Option<&'static [u8]> {
    static DRAWN: OnceLock<BTreeMap<&str, Vec<u8>>> = OnceLock::new();
    DRAWN
        .get_or_init(|| {
            ROWS.iter()
                .filter_map(|(name, svg)| {
                    let alpha = raster::coverage(svg, ROW_SIZE)?;
                    Some((*name, png::of(ROW_SIZE, GREY, &alpha)))
                })
                .collect()
        })
        .get(name)
        .map(Vec::as_slice)
}

/// Writes the four drawings under `folder`: loose, where GTK looks, and in `hicolor`, where KDE
/// does. A file that is there already as it should be is left alone.
///
/// # Errors
/// The folder cannot be written; the pixels sent beside the name then serve.
pub fn write(folder: &Path) -> std::io::Result<()> {
    let themed = folder.join("hicolor/scalable/status");
    std::fs::create_dir_all(&themed)?;
    for state in State::ALL {
        for place in [folder, &themed] {
            let file = place.join(format!("{}.svg", name(state)));
            if std::fs::read(&file).is_ok_and(|now| now == svg(state).as_bytes()) {
                continue;
            }
            let new = file.with_extension("new");
            std::fs::write(&new, svg(state))?;
            std::fs::rename(&new, &file)?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{GREY, ROWS, SIZES, name, pixmaps, row, svg};
    use crate::feed::State;

    #[test]
    fn every_drawing_is_read_and_the_four_states_differ() {
        for (name, _) in ROWS {
            assert!(row(name).is_some(), "{name}");
        }
        assert_eq!(row("no-such-icon"), None);
        let drawn: Vec<_> = State::ALL.iter().map(|s| pixmaps(*s)).collect();
        for (i, one) in drawn.iter().enumerate() {
            assert_eq!(one.len(), SIZES.len());
            for (w, h, argb) in one {
                assert_eq!(argb.len(), usize::try_from(w * h * 4).unwrap());
            }
            assert!(drawn[i + 1..].iter().all(|other| other[0] != one[0]));
        }
    }

    #[test]
    fn a_desktop_can_colour_them_and_the_grey_is_the_files() {
        let [r, g, b] = GREY;
        for state in State::ALL {
            let svg = svg(state);
            assert!(name(state).ends_with("-symbolic"));
            assert!(svg.contains(&format!("color:#{r:02x}{g:02x}{b:02x}")));
            assert!(
                !svg.contains("stroke") && !svg.contains("mask"),
                "{state:?}"
            );
        }
    }

    #[test]
    fn the_files_are_written_once() {
        let folder =
            std::env::temp_dir().join(format!("mulebox-tray-icons-{}", std::process::id()));
        super::write(&folder).unwrap();
        let file = folder.join("mulebox-idle-symbolic.svg");
        let made = std::fs::metadata(&file).unwrap().modified().unwrap();
        super::write(&folder).unwrap();
        assert_eq!(std::fs::metadata(&file).unwrap().modified().unwrap(), made);
        assert!(
            folder
                .join("hicolor/scalable/status/mulebox-idle-symbolic.svg")
                .is_file()
        );
        std::fs::remove_dir_all(&folder).unwrap();
    }
}
