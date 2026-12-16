"""Files mulebox keeps in a runner folder `<runners>/<name>/` (docs/interfaces-m3.md).

- `mulebox-hooks/started.sh` and `completed.sh`: the job hooks GitHub's runner calls; each
  runs `~/.mulebox/bin/mulebox runner-hook <started|completed>`; the started one, once let in,
  adds `~/.mulebox/bin` to the job's PATH (`$GITHUB_PATH`).
- `.env`: the runner's own environment file (written by its `config.sh`); mulebox sets
  `ACTIONS_RUNNER_HOOK_JOB_STARTED` and `ACTIONS_RUNNER_HOOK_JOB_COMPLETED` in it, and the cache
  settings of `runner caches` (runner_caches.py), and keeps every other line.
- `.mulebox-runner.json`: what `runner add` registered (repo, labels, version), for
  `runner list` and `runner remove --repo`.
- `.mulebox-reservation`: written by the hooks while a job holds a build slot (busy).

Every file is written to a temporary name in the same folder and renamed into place.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from mulebox.common import safefile
from mulebox.common.errors import MuleboxError
from mulebox.common.safepath import ensure_dir
from mulebox.runners.names import check_name
from mulebox.worker.paths import NodePaths

HOOKS_DIR = "mulebox-hooks"
HOOKS = {"started": "ACTIONS_RUNNER_HOOK_JOB_STARTED",
         "completed": "ACTIONS_RUNNER_HOOK_JOB_COMPLETED"}
ENV_FILE = ".env"
META_FILE = ".mulebox-runner.json"
RESERVATION_FILE = ".mulebox-reservation"
JIT_INFO = ".mulebox-jit.json"  # jit_files.INFO: a just-in-time runner's folder (M16.12)
HOOK_SCRIPT = """#!/bin/sh
# Installed by `mulebox runner add`: GitHub job-{kind} hook (reserves the build slot).
exec "$HOME/.mulebox/bin/mulebox" runner-hook {kind}
"""
# The started hook's exit code when GitHub cancelled its job (hooks.started): the runner is
# ending the job already, so the hook's script lets it end rather than kill it. Killed, the job
# never reports its end, and GitHub gives the runner no other job until its own cancel timeout,
# 5 minutes, has passed.
CANCELLED_EXIT = 3
# The started hook fails closed: a failed hook alone lets the job's `if: always()` steps run.
# The guard (guard.py) kills the job's runner process itself when it refuses; this covers mulebox
# failing in any other way, even failing to start: the job's runner process, this script's
# parent, is killed. A parent it cannot tell is the runner's is waited out instead: the job
# stays in the hook until GitHub ends it, and the script ends with it. One failure is let through:
# GitHub cancelled the job (CANCELLED_EXIT), so the runner is ending it already, and a kill
# would keep the runner from its next job for GitHub's 5 minutes. The runner runs this under
# `bash -e`, so the code is taken with `||`.
STARTED_SCRIPT = """#!/bin/sh
# Installed by `mulebox runner add`: GitHub job-started hook (the guard, then the build slot).
code=0
"$HOME/.mulebox/bin/mulebox" runner-hook started || code=$?
if [ "$code" = 0 ]; then
  # mulebox on the job's PATH, for `mulebox passed` in a workflow (M34.4): the runner's own PATH
  # is the one it was configured with, often without ~/.mulebox/bin.
  [ -z "$GITHUB_PATH" ] || echo "$HOME/.mulebox/bin" >> "$GITHUB_PATH" || true
  exit 0
fi
[ "$code" = {cancelled} ] && exit 1
parent=$(tr '\\000' ' ' 2>/dev/null < "/proc/$PPID/cmdline" || ps -o command= -p "$PPID" 2>/dev/null)
case "$parent" in
  *Runner.Worker*) kill -9 "$PPID"; exit 1 ;;
esac
while kill -0 "$PPID" 2>/dev/null; do sleep 2; done
exit 1
""".replace("{cancelled}", str(CANCELLED_EXIT))


def runner_dir(paths: NodePaths, name: str) -> Path:
    return paths.runners / check_name(name)


def write_file(paths: NodePaths, path: Path, text: str, mode: int = 0o640) -> None:
    """Write text atomically next to path (the folder must exist inside the roots)."""
    safefile.write_text(path, text, paths.roots, mode)


def write_hooks(paths: NodePaths, folder: Path) -> dict[str, Path]:
    """Write both hook scripts; return {env variable: script path}."""
    hooks = ensure_dir(folder / HOOKS_DIR, paths.roots)
    scripts = {}
    for kind, variable in HOOKS.items():
        script = hooks / f"{kind}.sh"
        write_file(paths, script, hook_text(kind), 0o750)
        scripts[variable] = script
    return scripts


def hook_text(kind: str) -> str:
    return STARTED_SCRIPT if kind == "started" else HOOK_SCRIPT.format(kind=kind)


def refresh_hooks(paths: NodePaths,
                  failed: Callable[[str, BaseException], None] = lambda name, exc: None
                  ) -> list[str]:
    """Rewrite the hook scripts of every runner whose scripts differ from this version's, so an
    upgrade reaches the next job (only `runner add` writes them otherwise); return the runners
    rewritten. Each is replaced whole, so a hook running now keeps the file it started with. A
    runner that cannot be read or written is told to `failed` and the others still done."""
    done = []
    for folder in runner_folders(paths):
        hooks = folder / HOOKS_DIR
        try:
            if hooks.is_symlink() or not (hooks / "started.sh").is_file():
                continue  # an isolated runner (place_hook.py writes its own) or one not set up
            changed = False
            for kind in HOOKS:
                script = hooks / f"{kind}.sh"
                text = hook_text(kind)
                if script.is_symlink() or not script.is_file() or script.read_text(
                        encoding="utf-8", errors="replace") != text:
                    write_file(paths, script, text, 0o750)
                    changed = True
        except (MuleboxError, OSError) as exc:
            failed(folder.name, exc)
            continue
        if changed:
            done.append(folder.name)
    return done


def set_env_hooks(paths: NodePaths, folder: Path, scripts: dict[str, Path]) -> None:
    """Set the hook variables in the runner's .env; other lines are kept."""
    set_env(paths, folder, {name: str(script) for name, script in scripts.items()})


def set_env(paths: NodePaths, folder: Path, values: dict[str, str],
            drop: frozenset[str] = frozenset()) -> None:
    """Set `values` in the runner's .env, removing the names in `drop` first; other lines kept."""
    env = folder / ENV_FILE
    try:
        lines = env.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    gone = drop | values.keys()
    kept = [ln for ln in lines if ln.split("=", 1)[0].strip() not in gone]
    kept += [f"{name}={value}" for name, value in values.items()]
    write_file(paths, env, "\n".join(kept) + "\n")


def write_meta(paths: NodePaths, folder: Path, info: dict[str, Any]) -> None:
    write_file(paths, folder / META_FILE, json.dumps(info, indent=2, sort_keys=True) + "\n")


def read_meta(folder: Path) -> dict[str, Any]:
    """The runner's metadata, or {} when missing or unreadable."""
    try:
        data = json.loads((folder / META_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def runner_folders(paths: NodePaths) -> list[Path]:
    """Runner folders (hidden temporary folders, the checkout copies' `_mirrors` and
    just-in-time runners' skipped), by name. A runner's name never starts with `.` or `_`."""
    if not paths.runners.is_dir():
        return []
    return sorted(p for p in paths.runners.iterdir()
                  if p.is_dir() and not p.is_symlink() and not p.name.startswith((".", "_"))
                  and not (p / JIT_INFO).exists())


def is_busy(folder: Path) -> bool:
    return (folder / RESERVATION_FILE).exists()
