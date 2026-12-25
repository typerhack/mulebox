//! A small PNG of one colour with an opacity per pixel: how dbusmenu takes a row's picture. The desktop
//! asks for all of them at a click, so a pixel is four bits, one of sixteen opacities of the colour:
//! an eighth of the four bytes it would be in full, with nothing to compress.

fn crc(bytes: &[u8]) -> u32 {
    !bytes.iter().fold(!0_u32, |crc, byte| {
        (0..8).fold(crc ^ u32::from(*byte), |c, _| {
            if c & 1 == 1 {
                0xEDB8_8320 ^ (c >> 1)
            } else {
                c >> 1
            }
        })
    })
}

fn adler(bytes: &[u8]) -> u32 {
    let (a, b) = bytes.iter().fold((1_u32, 0_u32), |(a, b), byte| {
        let a = (a + u32::from(*byte)) % 65_521;
        (a, (b + a) % 65_521)
    });
    (b << 16) | a
}

fn chunk(out: &mut Vec<u8>, name: [u8; 4], body: &[u8]) {
    let length = u32::try_from(body.len()).expect("an icon is small");
    out.extend(length.to_be_bytes());
    let start = out.len();
    out.extend(name);
    out.extend(body);
    let sum = crc(&out[start..]);
    out.extend(sum.to_be_bytes());
}

const LEVELS: u8 = 16;

/// A square PNG, `size` pixels a side, of `colour` with the opacities `alpha`.
///
/// # Panics
/// When `alpha` is not `size` times `size` long, or the picture is over 64 KB.
#[must_use]
pub fn of(size: u8, colour: [u8; 3], alpha: &[u8]) -> Vec<u8> {
    let width = usize::from(size);
    assert_eq!(alpha.len(), width * width);
    let step = u8::MAX / (LEVELS - 1);
    let level = |a: &u8| a.saturating_add(step / 2) / step;
    let mut raw = Vec::new();
    for line in alpha.chunks_exact(width) {
        raw.push(0); // no filter
        raw.extend(
            line.chunks(2)
                .map(|two| (level(&two[0]) << 4) | two.get(1).map_or(0, level)),
        );
    }
    let length = u16::try_from(raw.len()).expect("a row's picture is small");
    let mut packed = vec![0x78, 0x01, 1]; // zlib, one last block, stored as it is
    packed.extend(length.to_le_bytes());
    packed.extend((!length).to_le_bytes());
    packed.extend(&raw);
    packed.extend(adler(&raw).to_be_bytes());

    let mut head = Vec::new();
    head.extend(u32::from(size).to_be_bytes());
    head.extend(u32::from(size).to_be_bytes());
    head.extend([4, 3, 0, 0, 0]); // 4 bits, a palette
    let opacities: Vec<u8> = (0..LEVELS).map(|l| l * step).collect();
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    chunk(&mut out, *b"IHDR", &head);
    chunk(&mut out, *b"PLTE", &colour.repeat(usize::from(LEVELS)));
    chunk(&mut out, *b"tRNS", &opacities);
    chunk(&mut out, *b"IDAT", &packed);
    chunk(&mut out, *b"IEND", &[]);
    out
}

#[cfg(test)]
mod tests {
    use super::{adler, crc, of};

    #[test]
    fn the_sums_are_the_published_ones() {
        assert_eq!(crc(b"123456789"), 0xCBF4_3926);
        assert_eq!(adler(b"Wikipedia"), 0x11E6_0398);
    }

    #[test]
    fn a_png_has_its_size_and_pixels() {
        let png = of(2, [1, 2, 3], &[0, 255, 128, 7]);
        assert_eq!(&png[..8], b"\x89PNG\r\n\x1a\n");
        assert_eq!(&png[16..24], [0, 0, 0, 2, 0, 0, 0, 2]);
        let has = |bytes: &[u8]| png.windows(bytes.len()).any(|w| w == bytes);
        assert!(has(&[0, 0x0F, 0, 0x80])); // none, whole; half, almost none
        assert!(has(b"PLTE\x01\x02\x03\x01") && has(b"tRNS\x00\x11\x22"));
        assert!(png.ends_with(b"IEND\xAE\x42\x60\x82"));
    }
}
