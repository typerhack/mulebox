"""Pick the tests a change reaches, for mulebox's own `related` job (.mulebox.yml, M34.2).

    .venv/bin/python tools/related_tests.py {files}

`mulebox check related` passes the changed paths; this runs pytest on the tests they reach, by
name and by what the tests read, never an import graph:

- a test file runs itself; a helper beside tests runs the tests that import it, else its folder;
- `mulebox/<pkg>/<mod>.py` runs `tests/<pkg>/test_<mod>*.py` and every test that imports
  `mulebox.<pkg>.<mod>`; `tools/<name>.py` runs the tests that name `<name>.py`;
- any other file runs the tests that name it (`errors.md`, `SKILL.md`), and a `.md` also runs
  tests/test_docs.py; VERSION, bumped by every commit, reaches none;
- a file outside the package and tests that none names (the dashboard's sources, a mockup, a
  crate) runs the tests that read one of its folders, quoted (`"web"`, `"web/src"`), as a test
  that walks a folder names the folder, not the file; none reading them, it reaches no test, as
  vitest and cargo test those files, not pytest;
- a Python file no test reaches, or a file of the package or at the top none names, runs the
  whole suite, said so; so do more than MAX_FILES picked test files, where a related run saves
  little.

A change that reaches no test (a `.md` no test reads) runs nothing and says so. A related run is
never the gate: the full `mulebox check` still runs before a commit.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
PYTEST = (sys.executable, "-m", "pytest", "-n", "auto")
MAX_FILES = 80
DOC_TESTS = ("tests/test_docs.py",)
# Bumped by every commit (AGENTS.md); its value reaches no test, what reads it is code.
NO_TESTS = frozenset({"VERSION"})


class _Tests:
    """Every test file of the suite and its text, read once."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.texts = {path.relative_to(root).as_posix(): path.read_text(errors="replace")
                      for path in sorted((root / "tests").rglob("test_*.py"))}

    def naming(self, needle: str) -> set[str]:
        return {path for path, text in self.texts.items() if needle in text}

    def reading_folders(self, path: PurePosixPath) -> set[str]:
        """Tests that name one of the path's folders as a quoted path or path part."""
        found: set[str] = set()
        for folder in [p.as_posix() for p in path.parents if p.as_posix() != "."]:
            for quote in ('"', "'"):
                found |= self.naming(f"{quote}{folder}{quote}") | self.naming(f"{quote}{folder}/")
        return found

    def importing(self, module: str) -> set[str]:
        """Tests that import `module` (dotted), as `import a.b.c`, `a.b.c.x` or `from a.b import c`."""
        package, _, name = module.rpartition(".")
        whole = re.compile(rf"\b{re.escape(module)}\b")
        from_import = re.compile(rf"from\s+{re.escape(package)}\s+import\s+(\([^)]*\)|[^\n]*)")
        word = re.compile(rf"\b{re.escape(name)}\b")
        return {path for path, text in self.texts.items()
                if whole.search(text)
                or any(word.search(found) for found in from_import.findall(text))}


def _python(path: PurePosixPath, tests: _Tests) -> set[str]:
    parts = path.parts
    if parts[0] == "tests":
        if path.name.startswith("test_"):
            return {str(path)} & set(tests.texts)
        module = ".".join(path.with_suffix("").parts)
        folder = f"{path.parent}/"
        return tests.importing(module) or {p for p in tests.texts if p.startswith(folder)}
    if parts[0] == "tools":
        return tests.naming(path.name)
    if parts[0] != "mulebox" or path.name == "__init__.py":
        return set()
    module = ".".join(path.with_suffix("").parts)
    own = PurePosixPath("tests", *parts[1:-1])
    by_name = {p for p in tests.texts
               if PurePosixPath(p).parent == own and PurePosixPath(p).name.startswith(f"test_{path.stem}")}
    return by_name | tests.importing(module)


def pick(paths: list[str], root: Path | None = None) -> tuple[list[str] | None, str]:
    """(the test files to run, or None for the whole suite; what was decided, in a line)."""
    tests = _Tests(root or ROOT)
    chosen: set[str] = set()
    for raw in paths:
        path = PurePosixPath(raw)
        if raw in NO_TESTS:
            continue
        if path.suffix == ".py":
            found = _python(path, tests)
            if not found:
                return None, f"{raw} is reached by no test of its own, so the whole suite runs"
        else:
            found = tests.naming(path.name)
            if path.suffix == ".md":
                found |= set(DOC_TESTS)
            elif not found and len(path.parts) > 1 and path.parts[0] not in ("mulebox", "tests"):
                found = tests.reading_folders(path)
            elif not found:
                return None, f"{raw} is named by no test, so the whole suite runs"
        chosen |= found
    if len(chosen) > MAX_FILES:
        return None, f"the change reaches {len(chosen)} test files, so the whole suite runs"
    if not chosen:
        return [], "no test reaches the changed files, so none ran"
    return sorted(chosen), f"{len(chosen)} test file(s) reached by {len(paths)} changed file(s)"


def main(argv: list[str]) -> int:
    chosen, why = pick(argv)
    print(f"related: {why}", flush=True)
    if chosen == []:
        return 0
    os.chdir(ROOT)
    command = [*PYTEST, *(chosen or ())]
    os.execv(command[0], command)
    return 1  # not reached: execv replaces this process


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
