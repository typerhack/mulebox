"""A dev machine's key of mulebox's own, and what it may do here (design.md, A key of mulebox's own).

`mulebox device add` on the dev machine makes `~/.mulebox/keys/device` and hands its public half
to `mulebox authorize-device <name>` here, over the owner's own ssh. That writes one line into
~/.ssh/authorized_keys:

    command="<home>/.mulebox/bin/mulebox ssh-gate --device <name>",restrict,port-forwarding,
    permitopen="127.0.0.1:<port>",permitopen="localhost:<port>",permitlisten="127.0.0.1:1"
    ssh-ed25519 AAAA... mulebox-device:<name>

(one line). `restrict` turns off a terminal, agent and X11 forwarding; `port-forwarding` turns
forwarding back on, and `permitopen` lets it reach only the dashboard's port, for `mulebox
dashboard open`. `permitlisten` names a port no user may bind, so no port can be opened here
from the device's side (`-R`); authorized_keys has no word for none. `command=` means the key
never gets a shell: whatever it asks for, ssh runs `mulebox ssh-gate --device <name>`, which
reads SSH_ORIGINAL_COMMAND and allows only what `GATE` lists, as the `lan-device` principal
(principal.py), with the fingerprint of the key on its line (`fingerprint_of`, M16.13): the jobs
a key sends are stamped with it, so a new key given the same name does not steer the old one's.
Taking the line off cuts the device off at its next connection.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from pathlib import Path

from mulebox.common.errors import MuleboxError
from mulebox.common.ids import is_valid_id
from mulebox.coordinator import authorized_keys as keys

MARKER = "mulebox-device:"
NO_PORT = "127.0.0.1:1"  # below 1024: no user binds it, so `-R` gets nowhere
_SHA256 = re.compile(r"[0-9a-f]{64}")
_LINE = re.compile(r'command="[^"]* ssh-gate --device (?P<name>[^"\s]+)",(?P<options>\S+) '
                   r"(?P<type>\S+) (?P<key>\S+) " + MARKER + r"(?P<marker>\S+)")
_PORT = re.compile(r'permitopen="127\.0\.0\.1:(\d+)"')
# The commands a device key may run, by their words after the program; `job` and `sha` are
# checked as a job id and a sha256.
GATE = {
    ("rpc",): "rpc",
    ("rpc-upload", "job", "sha"): "rpc-upload",
    ("rpc-upload-plan", "job"): "rpc-upload-plan",
    ("rpc-upload-delta", "job", "sha", "sha"): "rpc-upload-delta",
    ("rpc-download-files", "job"): "rpc-download-files",
    ("version",): "version",
    ("project-home", "list", "--json"): "project-list",  # `mulebox projects`: sizes, read only
}


class DeviceRefused(MuleboxError):
    """A device key asked for something it may not do."""

    error_code = "device.key_refused"


@dataclass(frozen=True)
class Device:
    name: str
    key_type: str
    fingerprint: str
    port: int | None  # the dashboard port it may reach


def gate_command(original: str | None) -> tuple[str, list[str]]:
    """SSH_ORIGINAL_COMMAND -> (command, its arguments), as GATE allows; else DeviceRefused."""
    try:
        words = shlex.split(original or "")
    except ValueError as exc:
        raise DeviceRefused(f"cannot read the command: {exc}") from exc
    if words and Path(words[0]).name == "mulebox":
        for shape, command in GATE.items():
            if _fits(words[1:], shape):
                return command, [w for w, s in zip(words[1:], shape) if s in ("job", "sha")]
    raise DeviceRefused("a device key runs only mulebox's own requests (`mulebox rpc`, uploads "
                        "of its jobs, `mulebox version`), never a shell or another command")


def _fits(words: list[str], shape: tuple[str, ...]) -> bool:
    if len(words) != len(shape):
        return False
    for word, part in zip(words, shape):
        if part == "job":
            if not is_valid_id(word, "job"):
                return False
        elif part == "sha":
            if not _SHA256.fullmatch(word):
                return False
        elif word != part:
            return False
    return True


def checked_name(name: str) -> str:
    if not keys.NAME.fullmatch(name):
        raise DeviceRefused(f"bad device name {name!r}", error_code="device.key_invalid")
    return name


def key_line(name: str, public_key: str, gate: str, port: int) -> str:
    checked_name(name)
    parts = keys.public_key(public_key)
    if parts is None:
        raise DeviceRefused("not one ssh public key line (ssh-ed25519 AAAA...)",
                            error_code="device.key_invalid")
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise DeviceRefused(f"bad dashboard port {port!r}", error_code="device.key_invalid")
    options = ",".join(("restrict", "port-forwarding", f'permitopen="127.0.0.1:{port}"',
                        f'permitopen="localhost:{port}"', f'permitlisten="{NO_PORT}"'))
    return (f'command="{gate} ssh-gate --device {name}",{options} {parts[0]} {parts[1]} '
            f"{MARKER}{name}")


def fingerprint_of(name: str, home: Path) -> str | None:
    """The fingerprint of the key on `name`'s line: the key that just came in with `ssh-gate
    --device <name>`, as that command is on that line alone (M16.13). Read from the line, so the
    line stays as an older mulebox writes and reads it (an upgrade that goes back still works).
    None when the line is not there or not alone, or its key does not read: the caller's jobs
    are then the user's."""
    try:
        found = [device for device in listing(home) if device.name == name]
    except OSError:
        return None
    if len(found) != 1 or not found[0].fingerprint.startswith("SHA256:"):
        return None
    return found[0].fingerprint


def authorize(name: str, public_key: str, home: Path, port: int) -> Path:
    """Add the device's key, replacing its earlier line (a new key, or a new dashboard port)."""
    line = key_line(name, public_key, str(home / ".mulebox" / "bin" / "mulebox"), port)
    return keys.put(home, f"{MARKER}{name}", line)


def deauthorize(name: str, home: Path) -> bool:
    """Take the device's key off; False if it had none here."""
    return keys.take_off(home, f"{MARKER}{checked_name(name)}")


def listing(home: Path) -> list[Device]:
    """Every device key line here, in file order."""
    found = []
    for line in keys.lines(keys.path_in(home)):
        match = _LINE.fullmatch(line)
        if match is None or match["name"] != match["marker"]:
            continue
        port = _PORT.search(match["options"])
        try:
            print_ = keys.fingerprint(match["key"])
        except ValueError:
            print_ = "unreadable"
        found.append(Device(match["name"], match["type"], print_,
                            int(port.group(1)) if port else None))
    return found
