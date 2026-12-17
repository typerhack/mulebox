"""`mulebox setup <host> --slices` (M16.14): the root service mulebox-slices installed on a Linux
node from the dev machine, as far as an agent can take it (docs/design.md, A boost that reaches
every part of a job, Installed once, opt-in).

It looks at every step: the node can hold slices (systemd, cgroup v2), its user has this
version's binary (`mulebox setup` puts it in `~/.mulebox/bin/`), the service is installed and
runs. What needs root goes into one script for the owner, run with one sudo line at the node's
terminal (slices_script.py), the release's binary and upgrader checked against its signed
manifest. Run again after that line, it finds what is done and turns `slices` on in the node's
settings. Every step comes back with what it found and what is left, for `--json`.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from mulebox.client import gateway_upgrade, remote_setup_script, setup_rust, slices_script
from mulebox.client.remote_setup import Report, Say, Step
from mulebox.common import node_settings as ns
from mulebox.common import rust_release
from mulebox.common.rust_release import NoRelease

_NODE_TOML = "$HOME/.config/mulebox/node.toml"
_STATE = (
    'test -d /run/systemd/system && echo systemd=yes; '
    'test -e /sys/fs/cgroup/cgroup.controllers && echo cgroup2=yes; '
    f'echo "installed=$({slices_script.LINK} --version 2>/dev/null)"; '
    f'test -r {slices_script.CONFIG} && echo config=yes; '
    f'test -e {slices_script.UNIT} && echo unit=yes; '
    f'test -e {slices_script.SLICE} && echo slice=yes; '
    f'test -S {slices_script.SOCKET} && echo socket=yes; '
    # systemctl needs D-Bus for a user that is not root; systemd's own run-time folder says the
    # same without it, while the unit runs (as remote_setup.py reads the gateway's)
    'echo "active=$(systemctl is-active mulebox-slices 2>/dev/null || { test -L '
    '/run/systemd/units/invocation:mulebox-slices.service && echo active; })"; '
    f'echo "staged=$("$HOME/{setup_rust.BIN}/{slices_script.PROGRAM}" --version 2>/dev/null)"; '
    f'sed -n \'s/^name *= *"\\([^"]*\\)".*/node=\\1/p; s/^slice_weight *= *\\([0-9]*\\).*/weight=\\1/p\' '
    f'"{_NODE_TOML}" 2>/dev/null')


def node_state(target: str) -> dict[str, str]:
    said = setup_rust.on_node(target, _STATE)
    found = dict(line.split("=", 1) for line in said.splitlines() if "=" in line)
    return {**gateway_upgrade.node_state(target), **found}


def place_step(state: dict[str, str]) -> Step:
    missing = [what for key, what in (("systemd", "systemd"), ("cgroup2", "cgroup v2"))
               if state.get(key) != "yes"]
    if missing:
        return Step("node", False, f"this node has no {' and no '.join(missing)}",
                    "slices need a Linux node with both; jobs keep today's layout", "owner",
                    "slices.unsupported")
    return Step("node", True, "systemd and cgroup v2")


def owner_steps(state: dict[str, str], version: str) -> list[Step]:
    """The steps that need root, as the node shows them to its own user."""
    have = lambda key: state.get(key) == "yes"  # noqa: E731
    installed = state.get("installed") or ""
    running = state.get("active") == "active" and have("socket")
    newer = installed and installed != f"{slices_script.PROGRAM} {version}"
    return [
        Step("service_binary", bool(installed),
             f"{slices_script.LINK}: {installed or 'not installed'}"
             + (" (`mulebox setup` upgrades it with no password)" if newer else "")),
        Step("config", have("config"), f"{slices_script.CONFIG}: the owner's uid and gid"),
        Step("units", have("unit") and have("slice"), "mulebox-slices.service and mulebox.slice"),
        Step("service", running, f"the service: {state.get('active') or 'not installed'}"
             + ("" if have("socket") or not installed else ", no socket")),
    ]


def weight(state: dict[str, str]) -> int:
    try:
        return ns.check_slice_weight(int(state.get("weight") or ns.DEFAULT_SLICE_WEIGHT))
    except ValueError:
        return ns.DEFAULT_SLICE_WEIGHT


def stage(target: str, state: dict[str, str], version: str, link: Path,
          get: rust_release.Download | None = None, **ways: Any) -> str:
    """The release's files and the owner's script on the node; the one line that runs it."""
    get = get or rust_release.download
    manifest_bytes = get(gateway_upgrade.manifest_url(version))
    sig = get(gateway_upgrade.manifest_url(version, ".sig"))
    manifest = gateway_upgrade.verified(manifest_bytes, sig, link)
    built = setup_rust.node_target(target) or ""
    files: dict[str, bytes] = {}
    shas: dict[str, str] = {}
    for name in (slices_script.PROGRAM, gateway_upgrade.UPGRADER):
        body = setup_rust.obtain(name, built, version, lambda _: None, get=get, **ways)
        shas[name] = gateway_upgrade.sha_of(manifest, name, built)
        if body is None or hashlib.sha256(body).hexdigest() != shas[name]:
            raise rust_release.ReleaseError(f"{name} for {built} is not the one release "
                                            f"{version} names")
        files[name] = body
    body = slices_script.script(state.get("user", ""), state.get("home", ""), version,
                                shas[slices_script.PROGRAM], shas[gateway_upgrade.UPGRADER],
                                weight(state))
    gateway_upgrade.stage_files(target, {"manifest.json": manifest_bytes, "manifest.sig": sig,
                                         **files, slices_script.NAME: body.encode()})
    return remote_setup_script.owner_line(state.get("home", ""), body, slices_script.NAME)


def run(target: str, say: Say, *, version: str, link: Path, get: Any = None,
        **ways: Any) -> Report:
    """Every step, in order, stopping at the first that waits for someone else."""
    state = node_state(target)
    steps = [place_step(state)]
    if not steps[0].done:
        return Report(steps)
    staged = state.get("staged") or "none"
    programs = Step("programs", staged == f"{slices_script.PROGRAM} {version}",
                    f"{target}'s ~/{setup_rust.BIN}/{slices_script.PROGRAM}: {staged}")
    if not programs.done:
        programs.left, programs.who = f"`mulebox setup {target}` puts version {version} there", "agent"
        programs.code = "slices.setup_programs"
        return Report([*steps, programs])
    steps.append(programs)
    owners = owner_steps(state, version)
    steps += owners
    if all(s.done for s in owners):
        return Report(steps)
    try:
        line = stage(target, state, version, link, get=get, **ways)
    except NoRelease:
        steps.append(Step("release", False, f"mulebox {version} has no signed release",
                          "run it from a released mulebox (docs/releasing.md)", "agent",
                          "slices.setup_unsigned"))
        return Report(steps)
    for step in owners:
        if not step.done:
            step.left = "the owner's one sudo line at the node's terminal (printed below)"
            step.who, step.code = "owner", "slices.setup_owner_step"
    say("the service needs root once: the owner runs the line below at the node's terminal, "
        "then `mulebox setup " + target + " --slices` again turns slices on")
    return Report(steps, line)


def node_name(state: dict[str, str]) -> str | None:
    """The node's name as its node.toml has it: the machine name the settings use."""
    return state.get("node") or None
