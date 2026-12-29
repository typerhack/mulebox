"""A walled job's network: no home network for a job sent from away (design.md, Remote jobs).

An isolated job's container (isolated.py) is on a network of the job's own. For a `walled` job
(common/isolation.py) that network is made `--internal`, so the container has no route out at
all, and the one way out is the egress proxy (egress_proxy.py), in a container of its own
joined to that network and to a second one of the job's, the only one with a route out. The
job is told to use it through the usual variables (`HTTPS_PROXY`, `HTTP_PROXY`, their lower-case
forms and `ALL_PROXY`), which git, curl, pip, npm, cargo, uv and Go read; `localhost` stays
direct, for the job's own ports.

What the proxy refuses is what is not on the public internet, IPv4 only, and the node's own
addresses (`hostname -I` on the node, passed to it). Its decisions are its container's log; at
the job's end the refused ones go into the job's log, so a failure that comes from the wall
says so. Proxy and networks carry the job's labels, so the teardown that removes the job's
container removes them too, on every outcome.
"""

from __future__ import annotations

import shlex
from collections.abc import Sequence
from pathlib import Path

from mulebox.common import confined
from mulebox.common.compose import ComposeError

PORT = 3128
ALIAS = "mulebox-egress"  # the proxy's name on the job's network
SCRIPT = "/run/mulebox/egress_proxy.py"
MEMORY_MB = 256
SHOWN = 20  # refused destinations told in the job's log, at most
_VARIABLES = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy")
PROXY_VARIABLES = _VARIABLES  # the names a walled build is given too (walled_build.py)
NO_PROXY = "localhost,127.0.0.1,::1"
PROXY_NAMES = frozenset((*_VARIABLES, "NO_PROXY", "no_proxy"))  # a job's own are not passed


# What to do about a refusal of the walls: no setting turns them off.
FIX = ("a job sent from away is walled off from the home network, and nothing turns that off: send it "
       "at home, or change what the message names, such as in a compose file of its own for "
       "mulebox; `mulebox doctor`, run away from home, checks this before a job is sent")


def refused(why: str, code: str = "compose.refused") -> ComposeError:
    """What a compose job sent from away may not have; `code` with a fix of its own keeps it."""
    return ComposeError(f"sent from away, walled: {why}", error_code=code,
                        fix=FIX if code == "compose.refused" else None)


def proxy_name(network: str) -> str:
    return f"{network}-egress"


def out_name(network: str) -> str:
    """The second network, the proxy's way out."""
    return f"{network}-out"


def proxy_env(no_proxy: str = NO_PROXY) -> dict[str, str]:
    """The variables that point a job, or a walled compose service, at the proxy; `no_proxy`:
    what stays direct (a compose job's services too, compose_walled.py)."""
    url = f"http://{ALIAS}:{PORT}"
    return {**dict.fromkeys(_VARIABLES, url), "NO_PROXY": no_proxy, "no_proxy": no_proxy}


def env_args(no_proxy: str = NO_PROXY) -> list[str]:
    """`docker create` options that point the job at the proxy."""
    return [arg for name, value in proxy_env(no_proxy).items()
            for arg in ("--env", f"{name}={value}")]


def compose_lines(project_filter: str, network: str) -> list[str]:
    """After `docker compose up --no-start` made a walled compose job's networks: the proxy
    joined to each, as `mulebox-egress`, so its services reach it before they start."""
    proxy = shlex.quote(proxy_name(network))
    return [f"for net in $(docker network ls --quiet --filter {project_filter}); do",
            f'  docker network connect --alias {ALIAS} "$net" {proxy}',
            "done"]


def network_flags() -> list[str]:
    """`docker network create` options of the job's own network when it is walled: no route
    out, and no address of the node on its bridge, which an internal network still has and
    through which a job would reach every service the node listens with on all addresses."""
    return ["--internal", "--opt", "com.docker.network.bridge.inhibit_ipv4=true"]


def setup_lines(network: str, labels: Sequence[str], image: str, user: str,
                parent: str | None = None) -> list[str]:
    """Lines on the node, after the job's network exists: the way out, the proxy on it and on
    the job's network, started and listening before the job's container starts; `parent`: the
    job slot's slice, where the proxy goes too."""
    label_args = " ".join(f"--label {shlex.quote(label)}" for label in labels)
    proxy, out = shlex.quote(proxy_name(network)), shlex.quote(out_name(network))
    script = Path(__file__).with_name("egress_proxy.py")
    create = ["docker", "create", "--rm", "--init", "--name", proxy_name(network),
              *(arg for label in labels for arg in ("--label", label)),
              *confined.run_args(MEMORY_MB, parent), "--user", user, "--read-only",
              "--network", out_name(network), "--volume", f"{script}:{SCRIPT}:ro",
              image, "python3", SCRIPT, "--listen", f"0.0.0.0:{PORT}"]
    return [f"docker network create {label_args} {out} >/dev/null",
            'mulebox_own=$(hostname -I 2>/dev/null || true)',
            f"{shlex.join(create)} --refuse $mulebox_own >/dev/null",
            f"docker network connect --alias {ALIAS} {shlex.quote(network)} {proxy}",
            f"docker start {proxy} >/dev/null",
            "for _ in $(seq 100); do",
            f"  docker logs {proxy} 2>&1 | grep -q 'egress proxy listening' && break",
            "  sleep 0.1",
            "done"]


def run_lines(start: str, network: str) -> list[str]:
    """`start` (the job container's attached start), then the destinations the proxy refused,
    and the job's own exit code."""
    proxy = shlex.quote(proxy_name(network))
    return ["mulebox_code=0",
            f"{start} || mulebox_code=$?",
            f"mulebox_refused=$(docker logs {proxy} 2>&1 | grep '^mulebox: refused' "
            f"| sort -u | head -{SHOWN} || true)",
            'if [ -n "$mulebox_refused" ]; then',
            "  echo 'mulebox: this job was sent from away, so it reaches only public addresses; "
            "the proxy refused:'",
            '  printf "%s\\n" "$mulebox_refused"',
            "fi",
            'exit "$mulebox_code"']


def note() -> str:
    return ("sent from away: no home network; it reaches public addresses only, through "
            "mulebox's proxy (HTTPS_PROXY), and git over ssh does not get out")
