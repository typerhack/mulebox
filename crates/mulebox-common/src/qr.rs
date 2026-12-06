//! A QR code drawn in text for a terminal: how the owner's authenticator app takes the 2FA secret,
//! from `mulebox-link qr` on the dev machine and from `mulebox-gateway init` on the node.

use qrcode::QrCode;
use qrcode::render::unicode::Dense1x2;

/// An `otpauth://` address is about 120 bytes; nothing longer is drawn.
pub const MAX_TEXT: usize = 1024;

/// `text` as a QR code of half-height blocks, light on dark as a terminal shows it best.
///
/// # Errors
/// When the text is empty, longer than [`MAX_TEXT`], or does not fit a QR code.
pub fn draw(text: &str) -> Result<String, String> {
    if text.is_empty() || text.len() > MAX_TEXT {
        return Err(format!("give 1 to {MAX_TEXT} bytes of text"));
    }
    let code = QrCode::new(text.as_bytes()).map_err(|e| e.to_string())?;
    Ok(code
        .render::<Dense1x2>()
        .dark_color(Dense1x2::Light)
        .light_color(Dense1x2::Dark)
        .quiet_zone(true)
        .build())
}

#[cfg(test)]
mod tests {
    use super::{MAX_TEXT, draw};

    #[test]
    fn an_address_is_drawn_in_blocks() {
        let picture = draw("otpauth://totp/mulebox:build-1?secret=ABC").unwrap();
        assert!(picture.lines().count() > 10);
        assert!(picture.contains('\u{2580}') || picture.contains('\u{2584}'));
    }

    #[test]
    fn empty_and_long_text_is_refused() {
        assert!(draw("").is_err());
        assert!(draw(&"x".repeat(MAX_TEXT + 1)).is_err());
    }
}
