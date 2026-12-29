"""A `mulebox` command on the coordinator's node over the user's own ssh login, never the device
key: setup's kind of request, which a device key may not send (device keys, remote pairing)."""

from __future__ import annotations

from dataclasses import dataclass

from mulebox.client import route
from mulebox.client.remote import remote_program
from mulebox.common import ssh
from mulebox.common.config import ClientConfig

TIMEOUT_S = 60


@dataclass(frozen=True)
class Answer:
    exit_code: int
    stdout: str
    stderr: str

    def too_old_for(self, command: str) -> bool:
        """The node's mulebox has no `command` (argparse's own words for it)."""
        return f"invalid choice: '{command}'" in self.stderr


def run(config: ClientConfig, args: list[str], stdin: bytes | None = None,
        timeout_s: float = TIMEOUT_S) -> Answer:
    """`mulebox <args>` on the node; its exit code and output, whatever the exit code."""
    try:
        result = ssh.run_remote(config.coordinator, [remote_program(config.remote_bin), *args],
                                stdin=stdin, timeout_s=timeout_s,
                                connect_timeout_s=config.connect_timeout_s, check=False)
    except ssh.SSHUnavailable as exc:
        raise route.home_only(exc, config.coordinator) from exc
    return Answer(result.exit_code, result.stdout.decode("utf-8", errors="replace"),
                  result.stderr.decode("utf-8", errors="replace"))
