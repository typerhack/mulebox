"""One round of the internet check (worker/internet.py): a TLS handshake with each host, all at
once, each within one deadline for the whole probe (name lookup, every address, the handshake).

The name lookup has no timeout of its own (getaddrinfo), so every probe runs on a daemon thread
and the round waits for none past the deadline: a probe still going then counts as no answer, its
thread is left to end by itself, and nothing ever holds up the worker's loop or its shutdown.
"""

from __future__ import annotations

import socket
import ssl
import threading
import time
from collections.abc import Callable

TIMEOUT_S = 5.0
SPARE_S = 0.5  # what the round allows past a probe's deadline before it stops waiting
HTTPS_PORT = 443
NO_ANSWER = (False, None, "no answer")

Answer = tuple[bool, "float | None", "str | None"]  # answered, milliseconds, why not


def _left(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("deadline")
    return left


def reach(host: str, timeout_s: float = TIMEOUT_S) -> Answer:
    """A TLS handshake with `host` (`name[:port]`) within `timeout_s` in all: whether it
    answered, how fast, why not."""
    name, _, port = host.partition(":")
    start = time.monotonic()
    deadline = start + timeout_s
    try:
        found = socket.getaddrinfo(name, int(port or HTTPS_PORT), type=socket.SOCK_STREAM)
        refused = False
        for family, kind, proto, _, address in found:
            raw = socket.socket(family, kind, proto)
            try:
                raw.settimeout(_left(deadline))
                raw.connect(address)
            except ConnectionRefusedError:
                raw.close()
                refused = True
                continue
            except TimeoutError:
                raw.close()
                raise
            except OSError:
                raw.close()
                continue
            with raw, ssl.create_default_context().wrap_socket(
                    raw, server_hostname=name, do_handshake_on_connect=False) as tls:
                tls.settimeout(_left(deadline))
                tls.do_handshake()
                return True, round((time.monotonic() - start) * 1000, 1), None
        return False, None, "refused" if refused else "unreachable"
    except socket.gaierror:
        return False, None, "name not found"
    except TimeoutError:
        return NO_ANSWER
    except ssl.SSLCertVerificationError:
        return False, None, "certificate refused"
    except (OSError, ValueError, ssl.SSLError):
        return False, None, "unreachable"


def probe_all(names: list[str], probe: Callable[[str], Answer],
              timeout_s: float = TIMEOUT_S) -> list[tuple[str, Answer]]:
    """Each host's answer, in order; one not in by the deadline is no answer."""
    found: dict[str, Answer] = {}

    def one(name: str) -> None:
        try:
            found[name] = probe(name)
        except Exception:  # a probe that fails in a way of its own: not reached, never a crash
            found[name] = (False, None, "unreachable")

    threads = [threading.Thread(target=one, args=(name,), name="mulebox-internet", daemon=True)
               for name in names]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + timeout_s + SPARE_S
    for thread in threads:
        thread.join(max(0.0, deadline - time.monotonic()))
    return [(name, found.get(name, NO_ANSWER)) for name in names]
