"""`mulebox setup`'s step that upgrades the gateway's service on the node with no password
(docs/design.md, Upgrading the gateway with no password; M27.17).

Only where the service is set up and runs another version. The release's signed manifest is
checked here first (`mulebox-link verify-release`, the keys compiled in); then the manifest, its
signature, the gateway and the upgrader go into the node user's `~/.mulebox/upgrade/`, and the
root upgrader is run with `sudo -n`, which checks all of it again and installs. Where the
upgrader is not installed yet, setup prints the one line that installs it, with the SHA-256 the
manifest gives for it, so the owner's one sudo never trusts a file a job could have changed.
Nothing here stops setup: the service then stays at its version, said with why.
"""

from __future__ import annotations

import hashlib
import json
import shlex
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import setup_rust, sshio
from mulebox.common import rust_release, ssh
from mulebox.common.gateway_paths import (RUN_TIMEOUT_S, STAGING, SYSTEM_GATEWAY, SYSTEM_UPGRADER,
                                          UPGRADER, UPGRADER_CONF)
from mulebox.common.rust_release import NoRelease, ReleaseError

SLICES = "mulebox-slices"  # the second program the upgrader keeps (M16.14, slices_script.py)
SLICES_LINK = f"/usr/local/sbin/{SLICES}"

Say = Callable[[str], None]

# Installed is the binary, not its service: with 2FA and no relay (M35.3) there is no service.
_STATE = (f'test -x {SYSTEM_GATEWAY} && echo gateway_installed=yes; '
          f'test -x {SLICES_LINK} && echo slices=yes; '
          f'test -x {SYSTEM_UPGRADER} && test -r {UPGRADER_CONF} '
          f'&& echo upgrader=yes; echo "running=$({SYSTEM_GATEWAY} --version 2>/dev/null)"; '
          f'echo "user=$(id -un)"; echo "home=$HOME"')


def manifest_url(version: str, suffix: str = "") -> str:
    return (f"{rust_release.REPOSITORY}/releases/download/v{version}/"
            f"mulebox-{version}-manifest.json{suffix}")


def node_state(target: str) -> dict[str, str]:
    said = setup_rust.on_node(target, _STATE)
    return dict(line.split("=", 1) for line in said.splitlines() if "=" in line)


def verified(manifest: bytes, sig: bytes, link: Path) -> dict[str, Any]:
    """The manifest, once this dev machine's mulebox-link checked its signature."""
    with tempfile.TemporaryDirectory(prefix="mulebox-release-") as folder:
        paths = Path(folder, "manifest.json"), Path(folder, "manifest.sig")
        paths[0].write_bytes(manifest)
        paths[1].write_bytes(sig)
        done = subprocess.run([str(link), "verify-release", *map(str, paths)],
                              capture_output=True, text=True, timeout=30)
    if done.returncode != 0:
        raise ReleaseError(f"the release's manifest is not signed as it should be: "
                           f"{done.stderr.strip()}")
    return json.loads(done.stdout)


def sha_of(manifest: dict[str, Any], program: str, target: str) -> str:
    found = [f for f in manifest["files"] if f["program"] == program and f["target"] == target]
    if len(found) != 1:
        raise ReleaseError(f"release {manifest['version']} names no {program} for {target}")
    return found[0]["sha256"]


def one_time_line(user: str, home: str, sha256: str) -> str:
    """The owner's one sudo: the upgrader copied into a root-owned file, checked there against
    the signed manifest's SHA-256, installed, then its rule and settings (`--setup`)."""
    staged = shlex.quote(f"{home}/{STAGING}/{UPGRADER}")
    script = (f'set -e; t=$(mktemp); cp {staged} "$t"; '
              f'echo "{sha256}  $t" | sha256sum -c --quiet; '
              f'install -o root -g root -m 755 "$t" {SYSTEM_UPGRADER}; rm -f "$t"; '
              f'{SYSTEM_UPGRADER} --setup {shlex.quote(user)}')
    return f"sudo sh -c {shlex.quote(script)}"


def installed(state: dict[str, str]) -> list[str]:
    """The programs the upgrader keeps on this node: the gateway, mulebox-slices, or both."""
    return [name for name, key in (("mulebox-gateway", "gateway_installed"), (SLICES, "slices"))
            if state.get(key) == "yes"]


def stage(target: str, files: dict[str, bytes], programs: list[str]) -> None:
    """The release into the node user's upgrade folder, with each of `programs` from
    ~/.mulebox/bin/, which setup has just put there (the upgrader checks every byte against the
    manifest anyway)."""
    copy = "; ".join(f'cp "$HOME/{setup_rust.BIN}/{name}" "$HOME/{STAGING}/{name}"'
                     for name in programs)
    setup_rust.on_node(target, f'set -e; mkdir -p -m 700 "$HOME/{STAGING}"'
                               + (f"; {copy}" if copy else ""))
    stage_files(target, files)


def stage_files(target: str, files: dict[str, bytes]) -> None:
    """Each of `files` into the node user's upgrade folder, whole, readable by that user only."""
    setup_rust.on_node(target, f'mkdir -p -m 700 "$HOME/{STAGING}"')
    for name, body in files.items():
        script = (f'set -e; d="$HOME/{STAGING}"; t="$d/.{name}.new"; cat > "$t"; '
                  f'chmod 600 "$t"; mv -f "$t" "$d/{name}"')
        with tempfile.TemporaryDirectory(prefix="mulebox-setup-") as folder:
            file = Path(folder, name)
            file.write_bytes(body)
            sent = sshio.run_with_file(target, ["sh", "-c", script], file,
                                       connect_timeout_s=setup_rust.CONNECT_S)
        sshio.check_exit(target, ["sh"], sent.exit_code, sent.stderr)


def upgrade(target: str) -> tuple[int, str]:
    """Runs the upgrader on the node with `sudo -n`; its exit code and last line."""
    done = ssh.run_remote(target, ["sudo", "-n", SYSTEM_UPGRADER], timeout_s=RUN_TIMEOUT_S,
                          connect_timeout_s=setup_rust.CONNECT_S, check=False)
    lines = (done.stdout + done.stderr).decode("utf-8", "replace").strip().splitlines()
    return done.exit_code, (lines[-1] if lines else f"exit {done.exit_code}")


def run(target: str, say: Say, version: str, link: Path,
        get: rust_release.Download | None = None, **ways: Any) -> str:
    """The gateway's service upgraded to `version` where it is set up; what happened, in a word."""
    get = get or rust_release.download
    state = node_state(target)
    programs = installed(state)
    if not programs:
        return "not set up"
    running = state.get("running") or "an unknown version"
    who = _who(programs)
    if state.get("gateway_installed") != "yes":  # mulebox-slices alone: the version its own binary says
        running = (setup_rust.on_node(target, f"{SLICES_LINK} --version 2>/dev/null || true")
                   or "an unknown version")
    if _newer(running.rsplit(" ", 1)[-1], version):
        say(f"{who} runs {running}, newer than this mulebox {version}: upgrade "
            "mulebox on this dev machine, then run `mulebox setup` again")
        return "newer"
    # No shortcut on the version the binary says: once installed, the upgrader runs every time,
    # as the same version again only finishes what a run stopped half way left (it says already).
    try:
        manifest_bytes, sig = get(manifest_url(version)), get(manifest_url(version, ".sig"))
    except NoRelease:
        say(f"{who} stays at {running}: mulebox {version} has no signed manifest "
            "yet (docs/releasing.md, Signed manifests)")
        return "unsigned"
    built = setup_rust.node_target(target) or ""
    manifest = verified(manifest_bytes, sig, link)
    upgrader = setup_rust.obtain(UPGRADER, built, version, say, get=get, **ways)
    if upgrader is None or hashlib.sha256(upgrader).hexdigest() != sha_of(manifest, UPGRADER, built):
        raise ReleaseError(f"{UPGRADER} for {built} is not the one release {version} names")
    stage(target, {"manifest.json": manifest_bytes, "manifest.sig": sig, UPGRADER: upgrader},
          programs)
    line = one_time_line(state.get("user", ""), state.get("home", ""),
                         sha_of(manifest, UPGRADER, built))
    if state.get("upgrader") != "yes":
        say(f"{who} stays at {running} until its upgrader is installed, once, "
            f"by the owner on {target} (docs/install.md, The gateway upgrades itself):\n  {line}\n"
            "then `mulebox setup` again upgrades it with no password, now and on every release")
        return "needs the one-time line"
    code, last = upgrade(target)
    say(f"{who}: {_plain(last.removeprefix(UPGRADER + ': '), state.get('running'), version)}")
    if code != 0 and "password is required" in last:
        say(f"the upgrader's sudoers rule is missing on {target}; the one-time line puts it "
            f"back:\n  {line}")
    if code != 0:
        return "not upgraded"
    return "current" if ": already:" in last else "upgraded"


def _plain(said: str, running: str | None, version: str) -> str:
    """The upgrader's words, with the gateway's version in place of "before", its name for a
    gateway it did not install itself (the first run after `mulebox 2fa setup`)."""
    if not running:
        return said
    if running == f"mulebox-gateway {version}":  # the same one, now in the upgrader's folder
        said = said.replace(f"upgraded: mulebox-gateway before -> {version}",
                            f"already: {running}")
    return said.replace("mulebox-gateway before ->", f"{running} ->")


def _who(programs: list[str]) -> str:
    """Not "the gateway's service": with 2FA alone there is none."""
    return " and ".join("the gateway" if p == "mulebox-gateway" else p
                        for p in programs)


def _newer(running: str, version: str) -> bool:
    """Whether `running` is a version above `version`; anything unreadable is not."""
    def parts(text: str) -> tuple[int, ...] | None:
        bits = text.strip().split(".")
        return tuple(map(int, bits)) if len(bits) == 3 and all(b.isdigit() for b in bits) else None
    have, want = parts(running), parts(version)
    return have is not None and want is not None and have > want
