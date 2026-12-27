"""mulebox without its forced writes to disk, for tests alone.

What a test writes is thrown away, and none cuts the power. On a node whose disk other jobs share
each sync took about 70 ms, so a test of 0.2 s took 13 and the suite three times as long as its work
(2026-12-27). tests/conftest.py turns them off for the suite; a test that starts the `mulebox` command
runs this file in its place:

    python tests/unsynced.py queue --json

What ships is held by tests/coordinator/test_store_durability.py.
"""

import os
import sys
from pathlib import Path


def turn_off(set_value=setattr) -> None:
    from mulebox.coordinator import store
    set_value(os, "fsync", lambda fd: None)
    set_value(store, "SYNCHRONOUS", "OFF")


if __name__ == "__main__":
    sys.path[0] = str(Path(__file__).resolve().parent.parent)  # as `-m` from the checkout has it
    from mulebox import cli
    turn_off()
    sys.exit(cli.main(sys.argv[1:]))
