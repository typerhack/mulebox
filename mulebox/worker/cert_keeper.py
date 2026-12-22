"""A node in another place keeps its certificate by itself (the gateway's renewal.rs; M27.11): once a
day, beside the worker's loop, it asks with when the one it holds ends, and writes the new one the
gateway gives when little of it is left. One that cannot be kept, or asked for, is asked for again
an hour later: 30 days are left for it. `pairing.json` has the date (`certificate_ends`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from mulebox.common import private_file
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.worker import background

LOG = get_logger("worker.certificate")
EVERY_S = 86_400.0
RETRY_S = 3_600.0
CERT, PAIRING = "device.crt", "pairing.json"


class Renewing(Protocol):
    creds: Path

    def renew(self, held_until: int) -> dict[str, Any]: ...


class CertKeeper:
    def __init__(self, link: Renewing) -> None:
        self.link = link
        self._task: background.Task | None = None
        self._next = 0.0

    def tick(self, now: float) -> None:
        if self._task is not None:
            if not self._task.done:
                return
            if self._task.error is not None:
                LOG.warning("this node's certificate could not be checked (asked again in an "
                            "hour): %s", self._task.error)
                self._next = now + RETRY_S
            self._task = None
        if now >= self._next:
            self._next = now + EVERY_S
            self._task = background.start_thread(self.check)

    def check(self) -> None:
        path = self.link.creds / PAIRING
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
            held = int(kept["certificate_ends"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise MuleboxError(f"{path} does not say when the certificate ends: {exc}") from exc
        reply = self.link.renew(held)
        made = reply.get("certificate")
        if not made:
            return
        # The certificate first: with the date alone kept, the node would think it has one.
        private_file.write(self.link.creds / CERT, str(made))
        private_file.write(path, json.dumps({**kept, "certificate_ends": int(reply["until"])},
                                            indent=2) + "\n")
        LOG.info("this node's certificate was renewed")
