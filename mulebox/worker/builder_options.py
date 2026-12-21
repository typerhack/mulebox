"""How a walled builder is started (design.md, Compose from away, stage 3; M27.8).

BuildKit's rootless image runs each RUN line in a sandbox of its own (user, mount and pid
namespaces), which a container does not get by default. What it needs, and nothing more:

- mulebox's own seccomp profile (builder_seccomp.json) in place of Docker's, which refuses the
  namespace calls: everything allowed but the calls a build never needs and that hold most of
  the kernel's known holes; the keyring calls answer "not supported", as runc expects;
- `systempaths=unconfined`: the sandbox mounts a `/proc` of its own, which the kernel refuses
  over Docker's masked paths;
- on a kernel that restricts unprivileged user namespaces (Ubuntu 23.10 and later), the AppArmor
  profile `mulebox-builder` (apparmor_rule.py), which allows them and nothing else;
- SETUID and SETGID kept in the container's bounding set, all else dropped: the image maps its
  users with `newuidmap`, a setuid program, which is also why `no-new-privileges` is not set.

It runs as the image's own user (1000), on the job's walled network only, in its slot's slice
with mulebox's memory and process limits, its state in an anonymous volume removed with it, and
nothing of the node mounted but its config.
"""

from __future__ import annotations

import platform
from collections.abc import Sequence
from pathlib import Path

from mulebox.common import apparmor_rule, confined

VERSION = "v0.35.2"
IMAGE = ("moby/buildkit:v0.35.2-rootless@sha256:"
         "0d706fe3ed5604c894881c3c2b15a15f786f90520c3e40d3954b93c03db52585")
SECCOMP = Path(__file__).with_name("builder_seccomp.json")
CONFIG = "/home/user/.config/buildkit/buildkitd.toml"
KEPT_CAPABILITIES = ("SETUID", "SETGID")
_ARCH = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}


def native_platform() -> str:
    """The node's own platform, as Compose names it."""
    machine = platform.machine().lower()
    return f"linux/{_ARCH.get(machine, machine)}"


def security_args(restricted: bool | None = None) -> list[str]:
    """The sandbox's options; `restricted`: whether the kernel restricts user namespaces (read
    from the node by default)."""
    needs_rule = apparmor_rule.restricted() if restricted is None else restricted
    return [*(["--security-opt", f"apparmor={apparmor_rule.PROFILE}"] if needs_rule else []),
            "--security-opt", f"seccomp={SECCOMP}",
            "--security-opt", "systempaths=unconfined"]


def _confined(parent: str | None) -> list[str]:
    """confined.run_args, but with the two capabilities and no `no-new-privileges`."""
    found = confined.run_args(None, parent)
    out: list[str] = []
    skip = False
    for index, arg in enumerate(found):
        if skip:
            skip = False
            continue
        if arg == "--security-opt" and found[index + 1] == "no-new-privileges":
            skip = True
            continue
        out.append(arg)
    for name in KEPT_CAPABILITIES:
        out += ["--cap-add", name]
    return out


def run_args(name: str, network: str, labels: Sequence[str], config: Path,
             parent: str | None = None, restricted: bool | None = None) -> list[str]:
    """`docker run` of the builder, up to its image: the environment comes after."""
    return ["docker", "run", "--detach", "--name", name,
            *(arg for label in labels for arg in ("--label", label)),
            *_confined(parent), *security_args(restricted),
            "--network", network, "--volume", f"{config}:{CONFIG}:ro"]
