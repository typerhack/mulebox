"""Building mulebox's Rust binaries with cargo, for a version with no release yet: a checkout ahead
of the last tag. `mulebox setup` falls back to it when the release has no such binary
(client/setup_rust.py); a released mulebox, from PyPI, has no Rust sources and never builds.

It builds only from the checkout this mulebox runs from, with its Cargo.lock (`--locked`), and
only for a target this machine's Rust can build for: its own, or one `rustup target add` added
(which may still need a linker for it, said when the build fails).
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from mulebox.common.rust_release import ReleaseError

CHECKOUT = Path(__file__).resolve().parents[2]
BUILD_TIMEOUT_S = 1800
ASK_TIMEOUT_S = 30
Run = Callable[..., subprocess.CompletedProcess]


def checkout(root: Path = CHECKOUT) -> Path | None:
    """The checkout with mulebox's Rust sources this mulebox runs from, if it runs from one."""
    return root if (root / "Cargo.toml").is_file() and (root / "crates").is_dir() else None


def _ask(run: Run, argv: Sequence[str]) -> str:
    try:
        done = run(list(argv), capture_output=True, text=True, timeout=ASK_TIMEOUT_S,
                   check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""


def host_target(run: Run = subprocess.run) -> str | None:
    """The target this machine's Rust builds for by default (`rustc -vV`)."""
    for line in _ask(run, ["rustc", "-vV"]).splitlines():
        if line.startswith("host: "):
            return line.removeprefix("host: ").strip()
    return None


def why_not(target: str, root: Path = CHECKOUT, run: Run = subprocess.run,
            which: Callable[[str], str | None] = shutil.which) -> str | None:
    """None when cargo can build for `target` here; else what is missing, in words."""
    if checkout(root) is None:
        return "this mulebox is not a checkout with the Rust sources"
    if which("cargo") is None:
        return "cargo is not installed here (https://rustup.rs)"
    host = host_target(run)
    if target == host:
        return None
    if target in _ask(run, ["rustup", "target", "list", "--installed"]).split():
        return None
    return (f"this machine's Rust builds for {host or 'an unknown target'}, not {target} "
            f"(`rustup target add {target}` and a linker for it would)")


def build(name: str, target: str, root: Path = CHECKOUT,
          run: Run = subprocess.run) -> Path:
    """Builds the program `name` for `target` in the checkout; its path."""
    argv = ["cargo", "build", "--release", "--locked", "-p", name, "--target", target]
    try:
        done = run(argv, cwd=root, capture_output=True, text=True, timeout=BUILD_TIMEOUT_S,
                   check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReleaseError(f"cargo did not run: {exc}") from exc
    built = root / "target" / target / "release" / name
    if done.returncode != 0 or not built.is_file():
        tail = "\n".join((done.stderr or "").strip().splitlines()[-5:])
        raise ReleaseError(f"`{' '.join(argv)}` failed:\n{tail}")
    return built
