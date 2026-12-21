"""mulebox/machine/requirements.lock (tools/lock_deps.sh): every dependency pinned with its hashes,
the direct ones at pyproject.toml's versions, and the installer holding pip to it (venv.sh)."""

import os
import re
import subprocess
import sys
import tomllib

from .helpers import INSTALL_DIR, INSTALL_SH, REPO_ROOT

LOCK = INSTALL_DIR / "requirements.lock"


def _entries() -> dict[str, tuple[str, list[str]]]:
    """{name: (version, hashes)} of the lock, its continuation lines joined."""
    text = LOCK.read_text(encoding="utf-8").replace("\\\n", " ")
    found = {}
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        match = re.match(r"([A-Za-z0-9_.-]+)==([^\s;]+)", line)
        assert match, f"not pinned: {line[:80]}"
        found[match[1].lower().replace("_", "-")] = (match[2], re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
    return found


def test_every_dependency_is_pinned_with_hashes():
    entries = _entries()
    assert entries
    for name, (_, hashes) in entries.items():
        assert hashes, f"{name} has no hash"


def test_the_direct_dependencies_are_pyproject_s():
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    entries = _entries()
    for requirement in project["dependencies"]:
        name, version = re.match(r"([A-Za-z0-9_.-]+)==(\S+)", requirement).groups()
        assert entries[name.lower()][0] == version, \
            f"{name}: pyproject pins {version}, the lock {entries[name.lower()][0]}; run tools/lock_deps.sh"


def test_a_lock_without_hashes_is_refused_before_anything_downloads(tmp_path):
    lock = tmp_path / "requirements.lock"
    lock.write_text("pyyaml==6.0.3\n")
    script = 'source "$1"; new_venv; install_wheel /nowhere/mulebox-9.9.9-py3-none-any.whl "$2"'
    env = {**os.environ, "HOME": str(tmp_path), "MULEBOX_PYTHON": sys.executable}
    done = subprocess.run(["bash", "-c", script, "t", str(INSTALL_SH), str(lock)],
                          capture_output=True, text=True, env=env, check=False)
    assert done.returncode != 0
    assert "Hashes are required" in done.stderr
