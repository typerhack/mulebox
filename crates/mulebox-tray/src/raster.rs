//! Draws the icons of assets/tray/ as pixels, for a desktop that takes no themed icon and for the
//! small ones beside the menu's rows. Those files hold one or two filled paths that do not overlap,
//! each with an opacity of its own or none, of M, L, Q and Z with absolute numbers
//! (`tools/tray_icons.py`), so this reads that and nothing else of SVG.

type Point = (f32, f32);

const LINES_PER_PIXEL: u8 = 8;
const CURVE_STEPS: u8 = 8;

fn attribute<'a>(of: &'a str, name: &str) -> Option<&'a str> {
    let start = format!(" {name}=\"");
    let rest = &of[of.find(&start)? + start.len()..];
    rest.get(..rest.find('"')?)
}

/// The closed outlines of a path, in its own units.
fn outlines(mut rest: &str) -> Option<Vec<Vec<Point>>> {
    let mut all: Vec<Vec<Point>> = Vec::new();
    while let Some(verb) = rest.chars().next() {
        rest = &rest[1..];
        let end = rest
            .find(|c: char| c.is_ascii_alphabetic())
            .unwrap_or(rest.len());
        let numbers: Vec<f32> = rest[..end]
            .split_whitespace()
            .map(|n| n.parse().ok())
            .collect::<Option<_>>()?;
        rest = &rest[end..];
        match (verb, numbers.as_slice()) {
            ('M', &[x, y]) => all.push(vec![(x, y)]),
            ('L', &[x, y]) => all.last_mut()?.push((x, y)),
            ('Q', &[cx, cy, x, y]) => {
                let line = all.last_mut()?;
                let start = *line.last()?;
                let steps = (1..=CURVE_STEPS).map(|s| f32::from(s) / f32::from(CURVE_STEPS));
                line.extend(steps.map(|part| curve(start, (cx, cy), (x, y), part)));
            }
            ('Z', []) => {}
            _ => return None,
        }
    }
    Some(all)
}

/// The point `part` of the way along a quadratic curve.
fn curve(from: Point, control: Point, to: Point, part: f32) -> Point {
    let left = 1.0 - part;
    let mix = |a: f32, b: f32, c: f32| left * left * a + 2.0 * part * left * b + part * part * c;
    (mix(from.0, control.0, to.0), mix(from.1, control.1, to.1))
}

/// How opaque the icon is at each pixel, 0 to 255, for a square of `size` pixels, row by row. None
/// for a file that is not one of `tools/tray_icons.py`'s.
#[must_use]
pub fn coverage(svg: &str, size: u8) -> Option<Vec<u8>> {
    let units: f32 = attribute(svg, "viewBox")?
        .rsplit(' ')
        .next()?
        .parse()
        .ok()?;
    let mut whole = vec![0.0; usize::from(size) * usize::from(size)];
    for path in svg.split("<path").skip(1) {
        let path = path.split('>').next()?;
        let opacity = attribute(path, "opacity").map_or(Some(1.0), |o| o.parse().ok())?;
        let covered = covered(&outlines(attribute(path, "d")?)?, units, size);
        for (all, one) in whole.iter_mut().zip(covered) {
            *all += one * opacity;
        }
    }
    Some(whole.into_iter().map(to_byte).collect())
}

/// How much of each pixel the outlines cover, 0 to 1.
fn covered(outlines: &[Vec<Point>], units: f32, size: u8) -> Vec<f32> {
    let scale = f32::from(size) / units;
    let edges: Vec<(Point, Point)> = outlines
        .iter()
        .flat_map(|line| line.iter().zip(line.iter().cycle().skip(1)))
        .map(|(a, b)| ((a.0 * scale, a.1 * scale), (b.0 * scale, b.1 * scale)))
        .collect();
    let mut pixels = Vec::with_capacity(usize::from(size) * usize::from(size));
    for y in 0..size {
        let mut row = vec![0.0_f32; usize::from(size)];
        for line in 0..LINES_PER_PIXEL {
            let at = f32::from(y) + (f32::from(line) + 0.5) / f32::from(LINES_PER_PIXEL);
            let mut crossings: Vec<f32> = edges
                .iter()
                .filter(|(a, b)| (a.1 <= at) != (b.1 <= at))
                .map(|(a, b)| a.0 + (at - a.1) / (b.1 - a.1) * (b.0 - a.0))
                .collect();
            crossings.sort_by(f32::total_cmp);
            for inside in crossings.as_chunks::<2>().0 {
                for (x, pixel) in (0..size).zip(row.iter_mut()) {
                    let left = inside[0].max(f32::from(x));
                    let right = inside[1].min(f32::from(x) + 1.0);
                    *pixel += (right - left).max(0.0) / f32::from(LINES_PER_PIXEL);
                }
            }
        }
        pixels.extend(row);
    }
    pixels
}

#[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)] // clamped to a byte first
fn to_byte(part: f32) -> u8 {
    (part.clamp(0.0, 1.0) * 255.0).round() as u8
}

#[cfg(test)]
mod tests {
    use super::coverage;

    fn icon(d: &str) -> String {
        format!(r#"<svg viewBox="0 0 4 4"><path class="x" d="{d}"/></svg>"#)
    }

    #[test]
    fn a_square_fills_its_pixels_and_a_hole_is_left_out() {
        let square = "M0 0L4 0L4 4L0 4Z";
        assert_eq!(coverage(&icon(square), 2).unwrap(), [255; 4]);
        let ring = coverage(&icon(&format!("{square}M1 1L3 1L3 3L1 3Z")), 4).unwrap();
        assert_eq!(ring[0..4], [255; 4]);
        assert_eq!(ring[4..8], [255, 0, 0, 255]);
    }

    #[test]
    fn a_faint_path_is_as_faint_as_it_says() {
        let two = r#"<svg viewBox="0 0 4 4"><path opacity="0.5" d="M0 0L2 0L2 4L0 4Z"/>
            <path class="x" d="M2 0L4 0L4 4L2 4Z"/></svg>"#;
        assert_eq!(coverage(two, 2).unwrap(), [128, 255, 128, 255]);
    }

    #[test]
    fn half_a_pixel_is_half_covered() {
        let half = coverage(&icon("M0 0L2 0L2 4L0 4Z"), 1).unwrap();
        assert_eq!(half, [128]);
        let round = coverage(&icon("M0 0Q4 0 4 4L0 4Z"), 1).unwrap()[0];
        assert!((210..216).contains(&round), "{round}"); // five sixths
    }

    #[test]
    fn what_it_cannot_read_is_nothing() {
        for d in ["M0 0C1 1 2 2 3 3Z", "L1 1", "M0 zero"] {
            assert_eq!(coverage(&icon(d), 4), None, "{d}");
        }
    }
}
