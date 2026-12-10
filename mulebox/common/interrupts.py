"""A command killed ends as Ctrl-C ends it (fetch, setup).

SIGTERM, and SIGHUP as a terminal closes, stop only the process they reach; a command that holds
something (a half-made folder, a job in line, a child that waits for one) would leave it behind.
Inside `killed_as`, either raises the exception `make` gives, so the command's own cleanup runs.
Only the main thread can set a handler; elsewhere it changes nothing.
"""

from __future__ import annotations

import signal
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

SIGNALS = (signal.SIGTERM, signal.SIGHUP)


@contextmanager
def killed_as(make: Callable[[int], BaseException]) -> Iterator[None]:
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(signum: int, _frame: object) -> None:
        raise make(signum)
    before = {sig: signal.signal(sig, stop) for sig in SIGNALS}
    try:
        yield
    finally:
        for sig, handler in before.items():
            signal.signal(sig, handler)


def as_ctrl_c(_signum: int) -> BaseException:
    return KeyboardInterrupt()
