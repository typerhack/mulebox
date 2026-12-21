"""The AppArmor rule a walled builder needs on a kernel that restricts unprivileged user
namespaces (Ubuntu 23.10 and later; design.md, Compose from away, stage 3; M27.8).

A profile by name only, attached to nothing but a container started with `--security-opt
apparmor=mulebox-builder`: it allows user namespaces and confines nothing else, the shape Ubuntu
ships for buildah, podman and rootlesskit. Installed once with root: by the script of `mulebox
remote setup`, or with the line `mulebox setup` prints for a node set up before. The line holds
the profile's text itself, so it never installs a file on the node that a job could change.
"""

from __future__ import annotations

import shlex
from pathlib import Path

PROFILE = "mulebox-builder"
PATH = Path("/etc/apparmor.d") / PROFILE
SYSCTL = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
TEXT = (f"abi <abi/4.0>,\ninclude <tunables/global>\n\n"
        f"profile {PROFILE} flags=(unconfined) {{\n  userns,\n}}\n")


def restricted(sysctl: Path = SYSCTL) -> bool:
    """Whether the kernel refuses unprivileged user namespaces unless AppArmor allows them."""
    try:
        return sysctl.read_text(encoding="utf-8").strip() == "1"
    except OSError:
        return False


def installed(path: Path = PATH) -> bool:
    """Whether the rule's file is in place with mulebox's text (loading it is apparmor's,
    at boot and by the line; the builder's probe proves it works)."""
    try:
        return path.read_text(encoding="utf-8") == TEXT
    except OSError:
        return False


def needed(sysctl: Path = SYSCTL, path: Path = PATH) -> bool:
    """Whether the rule must still be installed for walled builds."""
    return restricted(sysctl) and not installed(path)


def shell() -> str:
    """The commands, run as root, that install and load the rule."""
    return (f"printf %s {shlex.quote(TEXT)} > {PATH} && apparmor_parser -r {PATH} "
            f"&& echo 'mulebox: the builder rule is loaded'")


def sudo_line() -> str:
    """The one line for the owner, on the node."""
    return f"sudo sh -c {shlex.quote(shell())}"
