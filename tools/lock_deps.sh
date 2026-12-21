#!/usr/bin/env bash
# Writes mulebox/machine/requirements.lock: every Python dependency of mulebox, pinned, with the
# SHA-256 of each of its files on PyPI, for every system and Python a node may have (--universal).
# A node's installer takes no other file (venv.sh, install_wheel), and the signed manifest names
# the lock's digest (docs/releasing.md). Run after any change to pyproject.toml's dependencies;
# tests/install/test_requirements_lock.py fails until it is run.
set -euo pipefail
cd "$(dirname "$0")/.."
uv pip compile pyproject.toml --universal --generate-hashes --python-version 3.12 --quiet \
    --custom-compile-command "tools/lock_deps.sh" -o mulebox/machine/requirements.lock
