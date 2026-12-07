//! The target this build is for, so the upgrader takes only its own target's entry of a manifest.

fn main() {
    let target = std::env::var("TARGET").expect("cargo sets TARGET");
    println!("cargo::rustc-env=MULEBOX_TARGET={target}");
}
