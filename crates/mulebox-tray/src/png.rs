//! A PNG of one colour with an alpha per pixel, uncompressed: how dbusmenu takes a row's icon.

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

/// A square PNG, `size` pixels a side, of `colour` with the opacities `alpha`.
///
/// # Panics
/// When `alpha` is not `size` times `size` long, or the icon is over 64 KB.
#[must_use]
pub fn of(size: u8, colour: [u8; 3], alpha: &[u8]) -> Vec<u8> {
    assert_eq!(alpha.len(), usize::from(size) * usize::from(size));
    let mut raw = Vec::new();
    for line in alpha.chunks_exact(usize::from(size)) {
        raw.push(0); // no filter
        for a in line {
            raw.extend([colour[0], colour[1], colour[2], *a]);
        }
    }
    let length = u16::try_from(raw.len()).expect("an icon is small");
    let mut packed = vec![0x78, 0x01, 1]; // zlib, one last block, stored as it is
    packed.extend(length.to_le_bytes());
    packed.extend((!length).to_le_bytes());
    packed.extend(&raw);
    packed.extend(adler(&raw).to_be_bytes());

    let mut head = Vec::new();
    head.extend(u32::from(size).to_be_bytes());
    head.extend(u32::from(size).to_be_bytes());
    head.extend([8, 6, 0, 0, 0]); // 8 bits, RGBA
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    chunk(&mut out, *b"IHDR", &head);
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
        let first_line = [0, 1, 2, 3, 0, 1, 2, 3, 255];
        assert!(png.windows(9).any(|w| w == first_line));
        assert!(png.ends_with(b"IEND\xAE\x42\x60\x82"));
    }
}
