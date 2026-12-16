"""The helper a sealed `mulebox-gate` job asks with (M34.4; design.md, Asking from an isolated
runner).

Written into the place's `hooks` folder, which the container mounts read-only, from the node's
own mulebox each time it changes (an upgrade): never a second copy of the code to keep. It holds
mulebox's `client` and `common` packages and PyYAML's pure-Python part (all the question needs,
no compiled module, so it loads under the container's own `python3`), a version record for
`mulebox.version`, and `bin/mulebox`, which knows one command, `passed`
(client/passed_sealed.py). The started hook puts that `bin` on the job's PATH once the node let
the job in as `mulebox-gate`. `python3 -I`: neither the job's environment nor its user's site
folder changes what loads. A python3 older than mulebox's 3.12, or a helper that cannot load,
answers no, saying why, and exits 0.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from pathlib import Path

import yaml

import mulebox
from mulebox.common.gate_files import HELPER, HOOKS_MOUNT
from mulebox.common.safepath import ensure_dir, remove_tree
from mulebox.runners import layout
from mulebox.version import get_version
from mulebox.worker.paths import NodePaths

STAMP = ".stamp"
PACKAGES = ("client", "common")

MULEBOX_SH = f"""#!/bin/sh
# Written by mulebox: `mulebox passed` for CI's mulebox-gate job on an isolated runner.
exec python3 -I {HOOKS_MOUNT}/{HELPER}/ask.py "$@"
"""

ASK_PY = f'''"""mulebox in an isolated runner: only `passed`; any doubt is a no and exit 0."""
import os, sys


def no(why):
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write("passed=false\\n")
    sys.stderr.write("mulebox: passed: no, " + why + "\\n")
    sys.exit(0)


if sys.version_info < (3, 12):
    no("this container's python3 is %d.%d; mulebox needs 3.12 or newer" % sys.version_info[:2])
sys.path.insert(0, "{HOOKS_MOUNT}/{HELPER}")
try:
    from mulebox.client.passed_sealed import main
except Exception as exc:
    no("mulebox's question code did not load (%s)" % exc)
sys.exit(main(sys.argv[1:]))
'''


def sources() -> list[tuple[Path, str]]:
    """(file, its path in the helper), sorted: mulebox's packages and PyYAML's Python files."""
    own = Path(mulebox.__file__).resolve().parent
    found = [(own / name, f"mulebox/{name}") for name in ("__init__.py", "version.py")]
    for package in PACKAGES:
        found += [(path, f"mulebox/{path.relative_to(own).as_posix()}")
                  for path in (own / package).rglob("*.py")]
    pyyaml = Path(yaml.__file__).resolve().parent
    found += [(path, f"yaml/{path.name}") for path in pyyaml.glob("*.py")]
    return sorted(found, key=lambda item: item[1])


def stamp(files: list[tuple[Path, str]]) -> str:
    digest = hashlib.sha256(get_version().encode())
    for path, name in files:
        st = path.stat()
        digest.update(f"{name}\0{st.st_size}\0{st.st_mtime_ns}\n".encode())
    return digest.hexdigest()


def write(paths: NodePaths, hooks: Path) -> Path:
    """The helper in `<hooks>/gate`, built again only when mulebox changed; its folder."""
    target = hooks / HELPER
    files = sources()
    wanted = stamp(files)
    try:
        if (target / STAMP).read_text(encoding="utf-8") == wanted:
            return target
    except OSError:
        pass
    work = ensure_dir(hooks / f".{HELPER}-{secrets.token_hex(4)}", paths.roots)
    try:
        os.chmod(work, 0o755)  # the container's user is not the node's: it reads only
        for path, name in files:
            _put(paths, work, name, path.read_text(encoding="utf-8"), 0o644)
        version = get_version()
        _put(paths, work, f"mulebox-{version}.dist-info/METADATA",
             f"Metadata-Version: 2.1\nName: mulebox\nVersion: {version}\n", 0o644)
        _put(paths, work, "ask.py", ASK_PY, 0o644)
        _put(paths, work, "bin/mulebox", MULEBOX_SH, 0o755)
        _put(paths, work, STAMP, wanted, 0o644)
        remove_tree(target, paths.roots)
        os.rename(work, target)
    except BaseException:
        remove_tree(work, paths.roots)
        raise
    return target


def _put(paths: NodePaths, root: Path, name: str, text: str, mode: int) -> None:
    folder = root
    for part in name.split("/")[:-1]:
        folder = ensure_dir(folder / part, paths.roots)
        os.chmod(folder, 0o755)  # the container's user is not the node's: it reads only
    layout.write_file(paths, folder / name.rsplit("/", 1)[-1], text, mode)
