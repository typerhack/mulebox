//! The icons: the six states of each of the five logos and the steps of an upgrade, both also with the
//! relay's mark, and the few pictures beside the menu's rows,
//! from assets/tray/ (`tools/tray_icons.py`).
//!
//! A logo goes to the desktop by name, `mulebox-<logo>-<state>-symbolic`, from a folder this program
//! writes, so the desktop gives it its own colour. A desktop that finds no file by that name takes
//! the pixels sent beside it, in a grey readable on a light and on a dark panel. A row's picture is
//! pixels alone, which no desktop colours, so it has one colour for a light and a dark menu.

use std::collections::BTreeMap;
use std::path::Path;
use std::sync::OnceLock;

use crate::feed::{Logo, State, UPGRADE_STEPS};
use crate::{png, raster};

/// `GREY` of `tools/tray_icons.py`.
pub const GREY: [u8; 3] = [0x8a, 0x8a, 0x8a];
/// The pictures of a row that say how a job does, as readable on a light menu as on a dark one; as
/// `COLOURS` in `client/tray_mac/menu.js`.
const TEAL: [u8; 3] = [0x12, 0x9a, 0x8f];
const GREEN: [u8; 3] = [0x2f, 0x9a, 0x5b];
const RED: [u8; 3] = [0xde, 0x52, 0x4b];
const SIZES: [u8; 5] = [16, 22, 24, 32, 48];
const ROW_SIZE: u8 = 32;

macro_rules! rows {
    ($($name:literal),* $(,)?) => {
        [$(($name, include_str!(concat!("../../../assets/tray/rows/", $name, ".svg")))),*]
    };
}

static ROWS: &[(&str, &str)] = &rows![
    "bot",
    "circle-check",
    "circle-dashed",
    "circle-slash",
    "circle-stop",
    "circle-x",
    "clock",
    "ellipsis",
    "eye-off",
    "history",
    "layout-dashboard",
    "pause",
    "play",
    "power",
    "rotate-cw",
    "route",
    "terminal",
    "ring-0",
    "ring-1",
    "ring-2",
    "ring-3",
    "ring-4",
    "ring-5",
    "ring-6",
    "ring-7",
    "pie-0",
    "pie-1",
    "pie-2",
    "pie-3",
    "pie-4",
    "pie-5",
    "pie-6",
    "pie-7",
    "pie-8",
];

/// One drawing: its name, as the desktop looks it up, and its file.
type Drawing = (&'static str, &'static str);

macro_rules! drawings {
    ($($logo:literal),*) => {
        [$([
            drawings!(@ $logo, "idle"),
            drawings!(@ $logo, "running"),
            drawings!(@ $logo, "needs-you"),
            drawings!(@ $logo, "paused"),
            drawings!(@ $logo, "off"),
            drawings!(@ $logo, "unreachable"),
            drawings!(@ $logo, "upgrade-0"),
            drawings!(@ $logo, "upgrade-1"),
            drawings!(@ $logo, "upgrade-2"),
            drawings!(@ $logo, "upgrade-3"),
            drawings!(@ $logo, "upgrade-4"),
            drawings!(@ $logo, "upgrade-5"),
            drawings!(@ $logo, "upgrade-6"),
            drawings!(@ $logo, "upgrade-7"),
            drawings!(@ $logo, "idle-relay"),
            drawings!(@ $logo, "running-relay"),
            drawings!(@ $logo, "needs-you-relay"),
            drawings!(@ $logo, "paused-relay"),
            drawings!(@ $logo, "off-relay"),
            drawings!(@ $logo, "upgrade-0-relay"),
            drawings!(@ $logo, "upgrade-1-relay"),
            drawings!(@ $logo, "upgrade-2-relay"),
            drawings!(@ $logo, "upgrade-3-relay"),
            drawings!(@ $logo, "upgrade-4-relay"),
            drawings!(@ $logo, "upgrade-5-relay"),
            drawings!(@ $logo, "upgrade-6-relay"),
            drawings!(@ $logo, "upgrade-7-relay"),
        ]),*]
    };
    (@ $logo:literal, $state:literal) => {
        (
            concat!("mulebox-", $logo, "-", $state, "-symbolic"),
            include_str!(concat!(
                "../../../assets/tray/mulebox-", $logo, "-", $state, "-symbolic.svg"
            )),
        )
    };
}

/// In the order of `Logo::ALL`, each in the order of `State::ALL`, then an upgrade's steps; then those again
/// with the relay's mark, but for `Unreachable`, which has none.
static DRAWINGS: [[Drawing; 27]; 5] = drawings!["a", "b", "c", "d", "e"];

fn drawing(logo: Logo, state: State, relay: bool) -> Drawing {
    let plain = match state {
        State::Idle => 0,
        State::Running => 1,
        State::NeedsYou => 2,
        State::Paused => 3,
        State::Off => 4,
        State::Unreachable => 5,
        State::Upgrading(part) => State::ALL.len() + usize::from(part.min(UPGRADE_STEPS - 1)),
    };
    let steps = State::ALL.len() + usize::from(UPGRADE_STEPS);
    let at = match state {
        State::Unreachable => plain,
        State::Upgrading(_) if relay => steps + plain - 1,
        _ if relay => steps + plain,
        _ => plain,
    };
    DRAWINGS[logo as usize][at]
}

/// The icon's name, as the desktop looks it up.
#[must_use]
pub fn name(logo: Logo, state: State, relay: bool) -> &'static str {
    drawing(logo, state, relay).0
}

/// One picture as the tray's protocol wants it: width, height, and ARGB bytes.
pub type Pixmap = (i32, i32, Vec<u8>);

/// The state's icon in every size a bar may ask for.
#[must_use]
pub fn pixmaps(logo: Logo, state: State, relay: bool) -> Vec<Pixmap> {
    let [r, g, b] = GREY;
    SIZES
        .iter()
        .filter_map(|size| {
            let alpha = raster::coverage(drawing(logo, state, relay).1, *size)?;
            let argb = alpha.iter().flat_map(|a| [*a, r, g, b]).collect();
            Some((i32::from(*size), i32::from(*size), argb))
        })
        .collect()
}

fn colour_of(picture: &str) -> [u8; 3] {
    match picture.split('-').next() {
        Some("ring" | "pie") => TEAL,
        _ if picture == "circle-check" => GREEN,
        _ if picture == "circle-x" => RED,
        _ => GREY,
    }
}

/// A row's picture as a PNG, by its name; None for one this program does not have.
#[must_use]
pub fn row(name: &str) -> Option<&'static [u8]> {
    static DRAWN: OnceLock<BTreeMap<&str, Vec<u8>>> = OnceLock::new();
    DRAWN
        .get_or_init(|| {
            ROWS.iter()
                .filter_map(|(name, svg)| {
                    let alpha = raster::coverage(svg, ROW_SIZE)?;
                    let colour = colour_of(name);
                    Some((*name, png::of(ROW_SIZE, colour, &alpha)))
                })
                .collect()
        })
        .get(name)
        .map(Vec::as_slice)
}

/// The name of a row's picture as a file; bus/panel.rs gives the panel the bare name.
fn row_file(name: &str) -> String {
    format!("mulebox-row-{name}-symbolic")
}

/// Writes the drawings under `folder`: loose, where GTK looks, and in `hicolor`, where KDE does. A
/// file that is there already as it should be is left alone.
///
/// # Errors
/// The folder cannot be written; the pixels sent beside the name then serve.
pub fn write(folder: &Path) -> std::io::Result<()> {
    let themed = folder.join("hicolor/scalable/status");
    std::fs::create_dir_all(&themed)?;
    // The rows' pictures too, which mulebox's own panel gives the colour of its light or dark side.
    let rows = ROWS.iter().map(|(name, svg)| (row_file(name), *svg));
    let logos = DRAWINGS.iter().flatten();
    let logos = logos.map(|(name, svg)| ((*name).to_owned(), *svg));
    for (name, svg) in logos.chain(rows) {
        for place in [folder, &themed] {
            let file = place.join(format!("{name}.svg"));
            if std::fs::read(&file).is_ok_and(|now| now == svg.as_bytes()) {
                continue;
            }
            let new = file.with_extension("new");
            std::fs::write(&new, svg)?;
            std::fs::rename(&new, &file)?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{DRAWINGS, GREY, ROWS, SIZES, name, pixmaps, row};
    use crate::feed::{Logo, State, UPGRADE_STEPS};

    fn states() -> impl Iterator<Item = State> {
        let steps = (0..UPGRADE_STEPS).map(State::Upgrading);
        State::ALL.into_iter().chain(steps)
    }

    #[test]
    fn an_upgrade_fills_the_logo_step_by_step() {
        for logo in Logo::ALL {
            let ink = |part| {
                let (_, _, argb) = &pixmaps(logo, State::Upgrading(part), false)[4];
                argb.iter().step_by(4).map(|a| u32::from(*a)).sum::<u32>()
            };
            assert!((1..UPGRADE_STEPS).all(|part| ink(part) > ink(part - 1)));
            assert_eq!(ink(200), ink(UPGRADE_STEPS - 1));
        }
        let name = name(Logo::E, State::Upgrading(3), false);
        assert_eq!(name, "mulebox-e-upgrade-3-symbolic");
    }

    #[test]
    fn every_drawing_is_read_and_no_two_are_alike() {
        for (name, _) in ROWS {
            assert!(row(name).is_some(), "{name}");
        }
        assert_eq!(row("no-such-icon"), None);
        let ways = || states().flat_map(|s| [(s, false), (s, true)]);
        let ways = || ways().filter(|way| *way != (State::Unreachable, true));
        let all = Logo::ALL
            .iter()
            .flat_map(|l| ways().map(|(s, relay)| pixmaps(*l, s, relay)));
        let drawn: Vec<_> = all.collect();
        assert_eq!(drawn.len(), 135);
        for (i, one) in drawn.iter().enumerate() {
            assert_eq!(one.len(), SIZES.len());
            for (w, h, argb) in one {
                assert_eq!(argb.len(), usize::try_from(w * h * 4).unwrap());
            }
            assert!(drawn[i + 1..].iter().all(|other| other[0] != one[0]));
        }
    }

    #[test]
    fn idle_is_the_running_logo_made_faint() {
        for logo in Logo::ALL {
            let alpha = |state| {
                let (_, _, argb) = &pixmaps(logo, state, false)[0];
                argb.iter().step_by(4).map(|a| u32::from(*a)).sum::<u32>()
            };
            let (idle, running) = (alpha(State::Idle), alpha(State::Running));
            assert!(
                idle * 9 < running * 5 && idle * 11 > running * 5,
                "{logo:?}"
            );
        }
        assert_eq!(
            name(Logo::E, State::NeedsYou, false),
            "mulebox-e-needs-you-symbolic"
        );
        assert_eq!(name(Logo::A, State::Idle, false), "mulebox-a-idle-symbolic");
    }

    #[test]
    fn the_relays_mark_goes_with_every_state_but_no_connection() {
        for state in states() {
            let (plain, relay) = (name(Logo::B, state, false), name(Logo::B, state, true));
            let marked = plain.replace("-symbolic", "-relay-symbolic");
            let lost = state == State::Unreachable;
            assert_eq!(relay, if lost { plain } else { &marked });
        }
    }

    #[test]
    fn a_desktop_can_colour_them_and_the_grey_is_the_files() {
        let [r, g, b] = GREY;
        for (name, svg) in DRAWINGS.iter().flatten() {
            assert!(svg.contains(&format!("color:#{r:02x}{g:02x}{b:02x}")));
            assert!(!svg.contains("stroke") && !svg.contains("mask"), "{name}");
        }
    }

    #[test]
    fn the_files_are_written_once() {
        let folder =
            std::env::temp_dir().join(format!("mulebox-tray-icons-{}", std::process::id()));
        super::write(&folder).unwrap();
        let file = folder.join("mulebox-e-idle-symbolic.svg");
        let made = std::fs::metadata(&file).unwrap().modified().unwrap();
        super::write(&folder).unwrap();
        assert_eq!(std::fs::metadata(&file).unwrap().modified().unwrap(), made);
        let themed = folder.join("hicolor/scalable/status");
        assert!(themed.join("mulebox-c-unreachable-symbolic.svg").is_file());
        std::fs::remove_dir_all(&folder).unwrap();
    }
}
