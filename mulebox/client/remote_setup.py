"""`mulebox remote setup` (M27.15): remote access set up from the dev machine, at home, as far as
an agent can take it. It looks at every step (docs/install.md, Remote access, in order), does those
that need no root itself, and writes the rest into one script for the owner, run with one sudo
line at the node's terminal (remote_setup_script.py), where the owner types the relay's home token
once and scans the 2FA code; the agent never sees a password, the token or the secret. Run it
again after that line: it finds what is done, restarts the coordinator so it opens its remote
entry, and pairs this dev machine with one code from the owner's app (`--code`).

Every step comes back with what it found and what is left, for `--json`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from mulebox.client import gateway_upgrade, remote_setup_script, remote_state, route, setup_rust
from mulebox.common import rust_release
from mulebox.common.config import ClientConfig
from mulebox.relay import check as relay_check

Say = Callable[[str], None]

_STATE = (f'id -u mulebox-gateway >/dev/null 2>&1 && echo gateway_user=yes; '
          f'test -d {remote_setup_script.STORE} && echo store=yes; '
          f'test -e {remote_setup_script.RULE} && echo rule=yes; '
          f'test -e {remote_setup_script.ENTRY_DIR} && echo entry_dir=yes; '
          f'test -S {remote_setup_script.ENTRY_DIR}/entry.sock && echo entry=yes; '
          # systemctl needs D-Bus for a user that is not root; systemd's own run-time folder
          # says the same without it, while the unit runs
          f'echo "active=$(systemctl is-active mulebox-gateway 2>/dev/null || {{ test -L '
          f'/run/systemd/units/invocation:mulebox-gateway.service && echo active; }})"; '
          f'echo "gateway=$("$HOME/{setup_rust.BIN}/mulebox-gateway" --version 2>/dev/null)"')


@dataclass
class Step:
    step: str
    done: bool
    found: str
    left: str = ""
    who: str = ""     # who does what is left: "agent" (any command), "owner" (root or a code)
    code: str = ""    # the error code an agent acts on, while it is left

    def line(self) -> str:
        return f"{'done' if self.done else 'left'}  {self.step}: {self.found}" + (
            f"\n      {self.left}" if self.left else "")


@dataclass
class Report:
    steps: list[Step]
    owner_line: str | None = None

    @property
    def ready(self) -> bool:
        return all(s.done for s in self.steps)

    def first_left(self) -> Step | None:
        return next((s for s in self.steps if not s.done), None)

    def as_json(self) -> dict[str, Any]:
        return {"ready": self.ready, "owner_line": self.owner_line,
                "steps": [asdict(s) for s in self.steps]}


def node_state(target: str) -> dict[str, str]:
    said = setup_rust.on_node(target, _STATE)
    found = dict(line.split("=", 1) for line in said.splitlines() if "=" in line)
    return {**gateway_upgrade.node_state(target), **found}


def known_relay(listing: dict[str, Any] | None) -> str | None:
    """The relay's name as the node's gateway or this dev machine's pairing has it."""
    url = (listing or {}).get("relay") or (remote_state.read() or {}).get("relay")
    if not isinstance(url, str) or "://" not in url:
        return None
    host = url.split("://", 1)[1].split("/", 1)[0].rsplit(":", 1)[0]  # no port, no path
    return host or None


def relay_step(name: str, probe: Any = None) -> Step:
    results = relay_check.outside(name, probe)
    failed = [r for r in results if r.ok is False]
    if not failed:
        return Step("relay", True, f"{name} answers as a relay does")
    return Step("relay", False, f"{name}: {failed[0].check}: {failed[0].said}",
                f"`mulebox relay check {name} --vps <vps>` says what is wrong (docs/relay.md)",
                "agent", "relay.check")


def owner_steps(state: dict[str, str], listing: dict[str, Any] | None) -> list[Step]:
    """The steps that need root, as the node shows them to its own user."""
    have = lambda key: state.get(key) == "yes"  # noqa: E731
    two_factor = (listing or {}).get("two_factor")
    protected = bool((listing or {}).get("protected"))
    return [
        Step("gateway_user", have("gateway_user") and have("store") and have("rule") and protected,
             "the gateway's own user, store and sudo rule" if protected else
             "the gateway's keys would be under the node's own user"),
        Step("upgrader", have("upgrader"), "the gateway's upgrader (upgrades with no password)"),
        Step("entry_folder", have("entry_dir"), "the coordinator's remote entry folder"),
        Step("relay_address", bool((listing or {}).get("relay")),
             f"the gateway's relay: {(listing or {}).get('relay') or 'not set'}"),
        Step("service", state.get("active") == "active",
             f"the gateway's service: {state.get('active') or 'not installed'}"),
        Step("two_factor", two_factor == "set", f"2FA: {two_factor or 'not set up'}"),
    ]


def stage(target: str, state: dict[str, str], version: str, link: Path, relay: str,
          get: rust_release.Download | None = None, **ways: Any) -> str:
    """The release's files and the owner's script on the node; the one line that runs it."""
    return stage_script(target, state, version, link, remote_setup_script.NAME,
                        lambda *given: remote_setup_script.script(*given, f"wss://{relay}"),
                        get, **ways)


def stage_script(target: str, state: dict[str, str], version: str, link: Path, name: str,
                 write: Callable[[str, str, str, str], str],
                 get: rust_release.Download | None = None, **ways: Any) -> str:
    """The release's files and the script `write` makes (from the node's user, its home and the
    signed SHA-256 of the gateway and its upgrader), staged as `name`; the line that runs it."""
    get = get or rust_release.download
    manifest_bytes = get(gateway_upgrade.manifest_url(version))
    sig = get(gateway_upgrade.manifest_url(version, ".sig"))
    manifest = gateway_upgrade.verified(manifest_bytes, sig, link)
    built = setup_rust.node_target(target) or ""
    upgrader = setup_rust.obtain(gateway_upgrade.UPGRADER, built, version, lambda _: None,
                                 get=get, **ways)
    upgrader_sha = gateway_upgrade.sha_of(manifest, gateway_upgrade.UPGRADER, built)
    if upgrader is None or hashlib.sha256(upgrader).hexdigest() != upgrader_sha:
        raise rust_release.ReleaseError(f"the upgrader for {built} is not the one release "
                                        f"{version} names")
    body = write(state.get("user", ""), state.get("home", ""),
                 gateway_upgrade.sha_of(manifest, "mulebox-gateway", built), upgrader_sha)
    gateway_upgrade.stage(target, {"manifest.json": manifest_bytes, "manifest.sig": sig,
                                   gateway_upgrade.UPGRADER: upgrader,
                                   name: body.encode()}, ["mulebox-gateway"])
    return remote_setup_script.owner_line(state.get("home", ""), body, name)


def restart_coordinator(target: str) -> None:
    """The coordinator's service, restarted so it opens its entry in the folder now there."""
    setup_rust.on_node(target, f'"$HOME/{setup_rust.BIN}/mulebox" service restart coordinator '
                               '>/dev/null')


def paired_here(target: str) -> bool:
    """Whether this dev machine is paired with `target`, with the relay's address and token."""
    return route.paired_with(target)
