"""`mulebox setup`'s step for mulebox's Rust programs (docs/phases.md, M28.2): `mulebox-gateway`,
`mulebox-link` (since 1.158.0, so every node checks a signed release with its own verifier, M27.20)
and on Linux `mulebox-slices` (M16.14) into the node's `~/.mulebox/bin/`, built for the node's
system and chip, and `mulebox-link` into this dev machine's, built for its own. Nobody copies a binary by hand.

Each comes from the GitHub release of this mulebox's exact version, checked against its SHA-256
before it is written (common/rust_release.py). A version with no release yet (a checkout ahead of
the last tag) is built with cargo where it can be (client/rust_build.py). A program already there
at this version is left as it is. Anything missing is said, with how to get it, and setup goes on:
only remote access needs these programs.
"""

from __future__ import annotations

import os
import platform
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from mulebox.client import rust_build, sshio
from mulebox.common import rust_release, ssh
from mulebox.common.errors import MuleboxError
from mulebox.common.rust_release import Asset, NoRelease, ReleaseError
from mulebox.version import get_version

NODE_PROGRAMS = ("mulebox-gateway", "mulebox-link", "mulebox-slices")
LINUX_ONLY = ("mulebox-slices",)  # the root service of job slices (M16.14): systemd and cgroup v2
DEV_PROGRAMS = ("mulebox-link",)
BIN = ".mulebox/bin"
CONNECT_S = 10
TIMEOUT_S = 120
Say = Callable[[str], None]


def obtain(name: str, target: str, version: str, say: Say,
           get: rust_release.Download | None = None, builder=None,
           needs: str = "Remote access", again: str = "mulebox setup") -> bytes | None:
    """The program `name` for `target`, from the release or built; None, said why, if neither.
    `get` downloads (rust_release.download) and `builder` builds (client/rust_build.py). `needs`:
    what does not work without it; `again`: the command that brings it."""
    builder = builder or rust_build
    try:
        return rust_release.fetch(Asset(name, version, target), get or rust_release.download)
    except NoRelease:
        pass
    except ReleaseError as exc:
        say(f"{name} was not installed: {exc}. Run `{again}` again; if it repeats, "
            "`mulebox feedback guide`")
        return None
    why = builder.why_not(target)
    if why:
        say(f"{name} for {target} is missing: mulebox {version} has no release on GitHub yet, "
            f"and {why}. {needs} needs it; the rest works without. `{again}` from "
            "a released mulebox (`uv tool install mulebox`) brings it, or build it in a checkout "
            "of this version "
            f"with `cargo build --release --locked -p {name}` on that machine and put it in "
            f"~/{BIN}/")
        return None
    say(f"{name}: mulebox {version} has no release yet; building it with cargo for {target} "
        "(minutes, the first time)")
    try:
        return builder.build(name, target).read_bytes()
    except (ReleaseError, OSError) as exc:
        say(f"{name} was not built: {exc}")
        return None


def _version_line(name: str, version: str) -> str:
    return f"{name} {version}"


def has_here(path: Path, name: str, version: str) -> bool:
    """Whether the program at `path` is this version (one setup wrote, or a person put there)."""
    if not os.access(path, os.X_OK):
        return False
    try:
        done = subprocess.run([str(path), "--version"], capture_output=True, text=True,
                              timeout=10, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.stdout.strip() == _version_line(name, version)


def put_here(folder: Path, name: str, body: bytes) -> Path:
    """Writes the program into `folder` whole: a new file, then one rename over the old."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    fd, temp = tempfile.mkstemp(prefix=f".{name}.", dir=folder)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(body)
        os.chmod(temp, 0o755)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return path


def on_node(target: str, script: str) -> str:
    """`script` run by sh on the node over ssh; its stdout."""
    return ssh.run_remote(target, ["sh", "-c", script], timeout_s=TIMEOUT_S,
                          connect_timeout_s=CONNECT_S).stdout.decode("utf-8", "replace").strip()


def node_target(target: str) -> str | None:
    """The build the node takes, from its `uname -s` and `uname -m`."""
    system, _, machine = on_node(target, "uname -s; uname -m").partition("\n")
    return rust_release.target_of(system, machine)


def node_has(target: str, name: str, version: str) -> bool:
    found = on_node(target, f'"$HOME/{BIN}/{name}" --version 2>/dev/null || true')
    return found == _version_line(name, version)


def send(target: str, name: str, body: bytes, version: str) -> None:
    """Puts the program into the node's ~/.mulebox/bin whole, and checks it runs there."""
    script = (f'set -e; d="$HOME/{BIN}"; mkdir -p "$d"; t="$d/.{name}.new"; '
              f'cat > "$t"; chmod 755 "$t"; mv -f "$t" "$d/{name}"; "$d/{name}" --version')
    with tempfile.TemporaryDirectory(prefix="mulebox-setup-") as folder:
        file = Path(folder, name)
        file.write_bytes(body)
        sent = sshio.run_with_file(target, ["sh", "-c", script], file,
                                   connect_timeout_s=CONNECT_S)
    sshio.check_exit(target, ["sh"], sent.exit_code, sent.stderr)
    said = sent.stdout.decode("utf-8", "replace").strip()
    if said != _version_line(name, version):
        raise ReleaseError(f"{name} on {target} says {said!r}, not version {version}")


def for_node(target: str, say: Say, version: str, names: tuple[str, ...] = NODE_PROGRAMS,
             **ways) -> list[str]:
    """The node's programs (`names`); those now in place."""
    built = node_target(target)
    if built is None:
        say(f"{target} is a system or chip mulebox builds no {', '.join(names)} for: "
            "remote access is not available there")
        return []
    done = []
    for name in names:
        if name in LINUX_ONLY and "linux" not in built:
            continue
        if node_has(target, name, version):
            done.append(name)
            continue
        body = obtain(name, built, version, say, **ways)
        if body is not None:
            send(target, name, body, version)
            say(f"{name} {version} is in ~/{BIN}/ on {target}")
            done.append(name)
    return done


def for_here(say: Say, version: str, home: Path | None = None, **ways) -> list[str]:
    """This dev machine's programs; the names now in place."""
    built = rust_release.target_of(platform.system(), platform.machine())
    folder = (home or Path.home()) / BIN
    if built is None:
        say("this dev machine is a system or chip mulebox builds no mulebox-link for")
        return []
    done = []
    for name in DEV_PROGRAMS:
        if has_here(folder / name, name, version):
            done.append(name)
            continue
        body = obtain(name, built, version, say, **ways)
        if body is not None:
            put_here(folder, name, body)
            say(f"{name} {version} is in ~/{BIN}/ here")
            done.append(name)
    return done


def run(target: str, say: Say, version: str | None = None, **ways) -> list[str]:
    """Both sides; never raises for what is missing, as only remote access needs them."""
    version = version or get_version()
    done: list[str] = []
    from mulebox.client import (  # they build on this module
        builder_rule, gateway_upgrade, node_icon, tray)

    link = Path.home() / BIN / "mulebox-link"
    for side in (lambda: for_node(target, say, version, **ways),
                 lambda: for_here(say, version, **ways),
                 lambda: gateway_upgrade.run(target, say, version, link, **ways) and [],
                 lambda: builder_rule.check(target, say, on_node) and [],
                 lambda: node_icon.bring(target, say, version, **ways),
                 lambda: ["the icon in the desktop's bar"] if tray.refresh() else []):
        try:
            done += side()
        except (MuleboxError, OSError, ValueError, subprocess.SubprocessError) as exc:
            say(f"mulebox's Rust programs: {exc}; `mulebox setup` again tries once more")
    return done

