"""`mulebox off <node>` and `mulebox on <node>`: the same command there, over the owner's own ssh login,
its lines shown as they come. Only at home: nothing that turns a node off goes through the relay.

The far side ends its wait when its stdin closes (`--told`, commands.py), so Ctrl-C here, or a
connection that drops, stops the waiting there too and leaves the node on."""

from __future__ import annotations

import json
import subprocess
import threading
from collections.abc import Callable
from typing import Any

from mulebox.client import route
from mulebox.common import ssh
from mulebox.common.config import DEFAULT_REMOTE_BIN
from mulebox.common.errors import MuleboxError

CONNECT_S = 10
PROGRAM = DEFAULT_REMOTE_BIN.removeprefix("~/")  # ssh starts in the home folder


def run(node: str, words: list[str], said: dict[str, Any], out: Callable[[str], None],
        err: Callable[[str], None], popen: Callable[..., Any] = subprocess.Popen) -> int:
    """`mulebox <words>` on `node`; its exit code, 130 after Ctrl-C."""
    argv = [PROGRAM, *words, "--told", json.dumps(said)]
    command = ssh.ssh_command(node, argv, CONNECT_S)
    try:  # a session of its own: Ctrl-C must close its stdin, not kill the ssh that carries it
        proc = popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     start_new_session=True)
    except OSError as exc:
        raise ssh.cannot_start(exc) from exc
    kept, stopped = bytearray(), False
    reader = threading.Thread(target=ssh.drain_stream, args=(proc.stderr, kept), daemon=True)
    reader.start()
    try:
        while True:
            try:
                for raw in iter(proc.stdout.readline, b""):
                    out(raw.decode("utf-8", errors="replace").rstrip("\n"))
                code = proc.wait()
                break
            except KeyboardInterrupt:
                if stopped:
                    raise
                stopped = True
                proc.stdin.close()
    finally:
        ssh.reap(proc, [reader])
    text = bytes(kept).decode("utf-8", errors="replace").strip()
    if code == 255:
        try:
            ssh.raise_for_exit(node, argv, code, bytes(kept))
        except ssh.SSHUnavailable as exc:
            raise route.home_only(exc, node) from exc
    if f"invalid choice: '{words[0]}'" in text or f"there is no command '{words[0]}'" in text:
        raise MuleboxError(f"mulebox on {node} is too old for `mulebox {words[0]}`",
                           error_code="node.too_old")
    if text:
        err(text)
    return 130 if stopped else code
