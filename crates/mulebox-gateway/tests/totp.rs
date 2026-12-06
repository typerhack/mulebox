//! Codes as RFC 6238 gives them, and the window around now.

use mulebox_gateway::totp::{self, Match};

const RFC_SECRET: &[u8] = b"12345678901234567890";

#[test]
fn codes_match_rfc_6238s_sha1_vectors() {
    // RFC 6238, Appendix B: the last six of each eight-digit code.
    for (time, code) in [
        (59, "287082"),
        (1_111_111_109, "081804"),
        (1_111_111_111, "050471"),
        (1_234_567_890, "005924"),
        (2_000_000_000, "279037"),
    ] {
        assert_eq!(
            totp::code_at(RFC_SECRET, totp::step_of(time)),
            code,
            "{time}"
        );
    }
}

#[test]
fn base32_is_rfc_4648s_and_reads_back() {
    assert_eq!(totp::base32(RFC_SECRET), "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ");
    assert_eq!(totp::base32(b"f"), "MY");
    assert_eq!(totp::from_base32("MY").unwrap(), b"f");
    let secret = totp::new_secret().unwrap();
    assert_eq!(secret.len(), totp::SECRET_BYTES);
    assert_eq!(totp::from_base32(&totp::base32(&secret)).unwrap(), secret);
    assert!(totp::from_base32("not base32!").is_none());
}

#[test]
fn a_code_counts_one_step_either_side_of_now() {
    let now = 1_234_567_890;
    let step = totp::step_of(now);
    for s in [step - 1, step, step + 1] {
        let code = totp::code_at(RFC_SECRET, s);
        assert_eq!(totp::check(RFC_SECRET, &code, now, None), Match::Fresh(s));
    }
    for s in [step - 2, step + 2] {
        let code = totp::code_at(RFC_SECRET, s);
        assert_eq!(
            totp::check(RFC_SECRET, &code, now, None),
            Match::Wrong,
            "{s}"
        );
    }
}

#[test]
fn a_code_works_once() {
    let now = 1_234_567_890;
    let step = totp::step_of(now);
    let code = totp::code_at(RFC_SECRET, step);
    assert_eq!(totp::check(RFC_SECRET, &code, now, Some(step)), Match::Used);
    let earlier = totp::code_at(RFC_SECRET, step - 1);
    assert_eq!(
        totp::check(RFC_SECRET, &earlier, now, Some(step)),
        Match::Used
    );
    let next = totp::code_at(RFC_SECRET, step + 1);
    assert_eq!(
        totp::check(RFC_SECRET, &next, now, Some(step)),
        Match::Fresh(step + 1)
    );
}

#[test]
fn only_six_digits_are_a_code() {
    let now = 59;
    for code in ["", "28708", "2870822", "28708a", "abcdef"] {
        assert_eq!(
            totp::check(RFC_SECRET, code, now, None),
            Match::Wrong,
            "{code}"
        );
    }
    assert_eq!(
        totp::check(RFC_SECRET, " 287082 ", now, None),
        Match::Fresh(1)
    );
}

#[test]
fn the_address_names_mulebox_and_the_settings() {
    let uri = totp::uri(RFC_SECRET, "build 1");
    assert_eq!(
        uri,
        "otpauth://totp/mulebox:build%201?secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ&issuer=mulebox&algorithm=SHA1&digits=6&period=30"
    );
}
