"""The relay in Docker (`mulebox relay install --docker`; docs/relay.md, In Docker; design.md,
The relay as a Docker image): the image binaries.yml publishes with each release, run read-only
as its own user (65532), with no capabilities and no new privileges, its homes in one named
volume. Its systemd service stays (a thin one around `docker run`), so `on`, `off`, `status` and
`mulebox away` switch it as they switch the relay installed as a program, and it stays off after
the VPS restarts until switched on.

The container shares the VPS's network (`--network host`), as the relay listens on the
loopback only and refuses any other address (crates/mulebox-relay, config.rs): the web server
reaches it at 127.0.0.1:<port> as before, no port is published, and Docker adds no rule to the
firewall. Every other run (the homes, away mode's end) has no network at all.

The image is pinned by digest: the release names it in `mulebox-relay-<version>-image.txt`,
checked against its SHA-256 file like the binaries, and Docker pulls exactly that. Install names
it locally as LOCAL too, so the sudo rule for `mulebox away` can name one fixed command line."""

from __future__ import annotations

import hashlib
import re

from mulebox.common import rust_release
from mulebox.common.rust_release import NoRelease, ReleaseError
from mulebox.relay import paths
from mulebox.relay.errors import RelayError
from mulebox.relay.system import System

REPOSITORY = "ghcr.io/typerhack/mulebox-relay"
PINNED = re.compile(re.escape(REPOSITORY) + r"@sha256:[0-9a-f]{64}")
GIVEN = re.compile(r"[a-z0-9][a-z0-9._/:@-]{0,254}")  # an image `--image` may name
CONTAINER = "mulebox-relay"
VOLUME = "mulebox-relay"
LOCAL = "mulebox-relay:installed"
UID = 65532
PROGRAM = "/mulebox-relay"  # in the image
DOCKERS = ("/usr/bin/docker", "/usr/local/bin/docker", "/snap/bin/docker")
UNKNOWN = "unknown"  # Docker answers root only (or is not running)
FIX = ("for the owner: install Docker (docs.docker.com/engine/install), start it, then plan "
       "again; or install the relay as a program (leave out `--docker`)")


def image_file(version: str) -> str:
    return f"mulebox-relay-{version}-image.txt"


def released(version: str, get=None) -> str:
    """The image the release of `version` names, its file checked against its SHA-256."""
    get = get or rust_release.download
    file = image_file(version)
    url = f"{rust_release.REPOSITORY}/releases/download/v{version}/{file}"
    try:
        body = get(url)
        wanted = rust_release.expected_sha256(get(f"{url}.sha256").decode("utf-8", "replace"),
                                              file)
    except NoRelease:
        raise RelayError(f"mulebox {version} has no relay image on its GitHub release",
                         error_code="relay.docker",
                         fix="install a released mulebox (`uv tool install mulebox`), or give "
                         "an image you built with `--image <name>`") from None
    except ReleaseError as exc:
        raise RelayError(f"the relay's image could not be found: {exc}",
                         error_code="relay.docker", fix="run it again") from None
    if hashlib.sha256(body).hexdigest() != wanted:
        raise RelayError(f"{file} does not match its SHA-256: not used", error_code="relay.docker",
                         fix="run it again; if it repeats, `mulebox feedback guide`")
    ref = body.decode("ascii", "replace").strip()
    if not PINNED.fullmatch(ref):
        raise RelayError(f"{file} names no image of {REPOSITORY} by its digest",
                         error_code="relay.docker", fix="`mulebox feedback guide`")
    return ref


def choose(version: str, given: str | None, get=None) -> str:
    """`--image`, else the release's own."""
    if given is None:
        return released(version, get)
    if not GIVEN.fullmatch(given) or given == LOCAL:
        raise RelayError(f"{given!r} is not an image name", error_code="usage.invalid",
                         fix="such as `mulebox-relay:try`, an image built on this VPS")
    return given


def path(system: System) -> str | None:
    """Where the docker program is, as sudo and systemd need it whole."""
    for place in DOCKERS:
        if system.layout.at(place).exists():
            return place
    return system.which("docker")


def sandbox() -> list[str]:
    """What every run of the image has: removed when it ends, never pulled by a run, read-only,
    no capabilities, no new privileges, the homes' volume."""
    return ["--rm", "--pull", "never", "--read-only", "--cap-drop", "ALL", "--security-opt",
            "no-new-privileges", "--user", f"{UID}:{UID}", "-v", f"{VOLUME}:{paths.STATE}"]


def serve_argv(docker: str, image: str) -> list[str]:
    return [docker, "run", "--name", CONTAINER, *sandbox(), "--network", "host",
            "--ulimit", "nofile=4096:4096", "-v", f"{paths.SETTINGS}:{paths.SETTINGS}:ro",
            "-v", "/run/mulebox-relay:/run/mulebox-relay", image, "serve", "--config",
            paths.SETTINGS]


def tool_argv(docker: str, image: str, *args: str) -> list[str]:
    """The relay's own program on the homes' volume, with no network: `home ...` and `until`."""
    return [docker, "run", "-i", *sandbox(), "--network", "none", image, "--state", paths.STATE,
            *args]


def until_argv(docker: str) -> list[str]:
    """Away mode's end, the time on stdin: the line the owner's sudo rule allows."""
    return tool_argv(docker, LOCAL, "until")


def unit(docker: str, image: str) -> str:
    stop = f"{docker} stop -t 10 {CONTAINER}"
    return f"""# mulebox relay: {paths.HEADER}.
# The relay in Docker. Off unless switched on: `mulebox relay on` starts it, `mulebox relay off`
# stops it. Docker keeps no container of it while it is off (`--rm`).
[Unit]
Description=mulebox relay for remote access, in Docker (behind the web server, on the loopback)
After=network-online.target docker.service
Wants=network-online.target docker.service

[Service]
Type=exec
RuntimeDirectory=mulebox-relay
RuntimeDirectoryMode=0755
ExecStartPre=/bin/chown {UID}:{UID} /run/mulebox-relay
ExecStartPre=-{docker} rm --force {CONTAINER}
ExecStart={' '.join(serve_argv(docker, image))}
ExecStop=-{stop}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
"""


def image_id(system: System, docker: str, ref: str) -> str | None:
    """The image's id here, None for none, UNKNOWN when Docker does not answer this user."""
    done = system.run([docker, "image", "inspect", "--format", "{{.Id}}", ref], changes=False)
    if done.code == 0:
        return done.out.strip()
    return None if "no such image" in done.err.lower() else UNKNOWN


def has_volume(system: System, docker: str) -> bool | str:
    done = system.run([docker, "volume", "inspect", VOLUME], changes=False)
    if done.code == 0:
        return True
    return False if "no such volume" in done.err.lower() else UNKNOWN


def answers(system: System, docker: str) -> bool:
    """Whether Docker runs and answers this user."""
    return system.run([docker, "version", "--format", "{{.Server.Version}}"],
                      changes=False).code == 0


def volume_folder(system: System, docker: str) -> str | None:
    """Where the volume's files are on the VPS, for root."""
    done = system.run([docker, "volume", "inspect", "--format", "{{.Mountpoint}}", VOLUME],
                      changes=False)
    return (done.out.strip() or None) if done.code == 0 else None
