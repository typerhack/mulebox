"""A job that runs only the tests a change touches (M34.2, design.md, Testing only what changed).

    jobs:
      check: pnpm check
      related:
        narrows: check
        run: pnpm -s exec vitest related --run {files}
        full_when: [vitest.config.*, tests/setup/**, migrations/**]

`narrows` names the full job it stands in for while an agent codes; `run` selects the tests
itself, with `{files}` where the changed paths go (mulebox never reads an import graph);
`full_when` lists paths whose change runs the full job instead (gitignore-style patterns, as
`exclude:`). The client decides (client/related.py); this module reads and checks the form.
"""

from __future__ import annotations

from typing import Any

FILES = "{files}"
SCOPE = "related"  # a job's `scope` on the wire and in the store
FEATURE = "related-runs"  # what a coordinator that keeps `scope` announces in its submit reply


def from_config(entry: Any) -> tuple[str | None, tuple[str, ...]]:
    """(`narrows`, `full_when`) of a job's mapping; (None, ()) for an ordinary job."""
    narrows = entry.text("narrows", None)
    full_when = entry.strings("full_when") if "full_when" in entry.data else ()
    if narrows is None and full_when:
        entry.fail("full_when", "is only for a job that `narrows` another")
    if narrows is not None and FILES not in (entry.data.get("run") or ""):
        entry.fail("run", f"must hold {FILES}, where the changed files go, in a job that "
                          "`narrows` another")
    return narrows, full_when


def check_all(reader: Any, commands: dict[str, str], options: dict[str, Any]) -> None:
    """Every `narrows` names an ordinary job of the file."""
    for name, option in options.items():
        target = option.narrows
        if target is None:
            continue
        if target == name or target not in commands:
            reader.fail(f"jobs.{name}.narrows", f"must name another job of this file, got "
                                                f"{target!r}")
        if options.get(target) is not None and options[target].narrows is not None:
            reader.fail(f"jobs.{name}.narrows", f"{target!r} narrows a job itself; name the "
                                                "full job")
