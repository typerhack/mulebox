"""Shared paths and a helper that calls one function from mulebox/machine/install.sh."""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALL_DIR = REPO_ROOT / "mulebox" / "machine"
INSTALL_SH = INSTALL_DIR / "install.sh"
VENV_SH = INSTALL_DIR / "venv.sh"  # sourced by install.sh
UNIT_DIR = INSTALL_DIR / "systemd"


def call_install_function(name: str, *args: str, env: dict | None = None) -> str:
    """Source install.sh (main does not run when sourced) and call one function."""
    script = f'source "$1"; shift; {name} "$@"'
    done = subprocess.run(
        ["bash", "-c", script, "install-test", str(INSTALL_SH), *args],
        capture_output=True, text=True, check=True, env=env,
    )
    return done.stdout


LIGHT_PYTHON = """#!/bin/sh
if [ "$1 $2" = "-m venv" ]; then
  "{python}" -m venv --without-pip "$3" || exit 1
  for site in "$3"/lib/python*/site-packages; do echo 'print("pip 0")' > "$site/pip.py"; done
  exit 0
fi
exec "{python}" "$@"
"""


def light_env(home: Path) -> dict:
    """What a script needs to build venvs fast: Python's own venv with a pip that only says it is
    there (putting the real one in takes 5 s of a processor), and a `sync` that does not wait for
    every write of the machine. For tests that install nothing."""
    tools = home / "tools"
    if not tools.exists():
        tools.mkdir()
        for name, text in (("python", LIGHT_PYTHON.format(python=sys.executable)), ("sync", "#!/bin/sh\n")):
            (tools / name).write_text(text)
            (tools / name).chmod(0o755)
    return {**os.environ, "HOME": str(home), "MULEBOX_PYTHON": str(tools / "python"),
            "PATH": f"{tools}:{os.environ['PATH']}"}
