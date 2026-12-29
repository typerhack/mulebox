//! The owner's secret: wrong codes counted per asker, and a lock-out of 15 minutes after 5.

use mulebox_gateway::totp;
use mulebox_gateway::two_factor::{Outcome, TwoFactor};

mod common;
use common::{T0, settings};

fn code(factor: &TwoFactor, now: i64) -> String {
    let secret = totp::from_base32(factor.secret_text()).unwrap();
    totp::code_at(&secret, totp::step_of(now))
}

fn wrong(factor: &TwoFactor, now: i64) -> String {
    let right: u32 = code(factor, now).parse().unwrap();
    format!("{:06}", (right + 500_000) % 1_000_000)
}

#[test]
fn five_wrong_codes_lock_the_asker_out_for_fifteen_minutes() {
    let s = settings();
    let mut factor = TwoFactor::new(T0).unwrap();
    for left in (1..5).rev() {
        let bad = wrong(&factor, T0);
        assert_eq!(
            factor.check("home", &bad, T0, &s),
            Outcome::Wrong {
                used: false,
                left,
                lock_s: 15 * 60
            }
        );
    }
    let bad = wrong(&factor, T0);
    let until = T0 + 15 * 60;
    assert_eq!(
        factor.check("home", &bad, T0, &s),
        Outcome::NowLocked { until }
    );
    // Locked: even the right code is not looked at.
    let right = code(&factor, T0 + 60);
    assert_eq!(
        factor.check("home", &right, T0 + 60, &s),
        Outcome::Locked { until, first: true }
    );
    let late = until - 1;
    assert_eq!(
        factor.check("home", &code(&factor, late), late, &s),
        Outcome::Locked {
            until,
            first: false
        }
    );
    // Once it ends, a right code works and the count starts again.
    assert_eq!(
        factor.check("home", &code(&factor, until), until, &s),
        Outcome::Right
    );
}

#[test]
fn each_asker_has_its_own_count() {
    let s = settings();
    let mut factor = TwoFactor::new(T0).unwrap();
    for _ in 0..5 {
        let bad = wrong(&factor, T0);
        let _ = factor.check("sha256:aa", &bad, T0, &s);
    }
    assert_eq!(
        factor.check("home", &code(&factor, T0), T0, &s),
        Outcome::Right
    );
}

#[test]
fn a_right_code_clears_the_count_and_cannot_be_used_again() {
    let s = settings();
    let mut factor = TwoFactor::new(T0).unwrap();
    let bad = wrong(&factor, T0);
    let _ = factor.check("home", &bad, T0, &s);
    let right = code(&factor, T0);
    assert_eq!(factor.check("home", &right, T0, &s), Outcome::Right);
    assert_eq!(
        factor.check("home", &right, T0 + 5, &s),
        Outcome::Wrong {
            used: true,
            left: 4,
            lock_s: 15 * 60
        }
    );
    let next = T0 + 30;
    assert_eq!(
        factor.check("home", &code(&factor, next), next, &s),
        Outcome::Right
    );
}

#[test]
fn the_address_carries_the_secret() {
    let factor = TwoFactor::new(T0).unwrap();
    let uri = factor.uri("build-1");
    assert!(
        uri.starts_with("otpauth://totp/mulebox:build-1?secret="),
        "{uri}"
    );
    assert!(uri.contains(factor.secret_text()));
}
