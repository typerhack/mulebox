"""The agent skill: the copy in this package and the copies in Claude config folders.

The skill ships inside the package, so a skill and the mulebox that wrote it have one version.
`SKILL.md` says which contract schema it was written for and `mulebox contract` prints the
current one. A schema number only moves when the contract does, so the text is compared too:
`mulebox contract`, the first thing every copy of the skill tells an agent to run, says on
stderr when a copy differs from this mulebox's (`stale_notice`), and the agent then runs
`mulebox skill update`, and reads the skill again if it uses it. An old copy written before this rule still
says to run the contract first, so it is reached too.

Several Claude config folders can exist on one machine: `~/.claude`, `~/.claude-work`, and
whatever `CLAUDE_CONFIG_DIR` names. A copy is in `<folder>/skills/mulebox/SKILL.md`. A copy
written by mulebox ends with a line naming the mulebox that wrote it (`installed by mulebox
1.55.3`), left out when copies are compared, so `mulebox skill status` can say which version
each copy is. Only that
file is ever written, by rename, and a skill folder that is a link is left alone: writing
through it would change what it points to, such as a checkout.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from mulebox import version as mulebox_version
from mulebox.common import upgrade

SKILL_NAME = "mulebox"
SKILL_FILE = "SKILL.md"
ENV_FOLDER = "CLAUDE_CONFIG_DIR"
HOME_FOLDERS = (".claude", ".claude-work")
_STAMP = re.compile(r"written for contract schema (\d+)")
_WRITTEN_BY = re.compile(r"\n*<!-- installed by mulebox (\S+) -->\n*\Z")

MISSING = "not installed"
CURRENT = "current"
BEHIND = "behind"  # written for an older contract schema, or for none
DIFFERS = "differs"  # the same schema, other text: an older build's, or edited by hand
AHEAD = "ahead"  # written for a newer contract schema than this mulebox knows
LINKED = "linked"


@dataclass(frozen=True)
class Copy:
    folder: Path
    state: str
    schema: int | None = None
    version: str | None = None  # the mulebox that wrote it; None for one written before 1.55.3

    @property
    def path(self) -> Path:
        return skill_path(self.folder)


def packaged_text() -> str:
    """SKILL.md as shipped in this package."""
    return (resources.files("mulebox.client") / "skill" / SKILL_FILE).read_text(encoding="utf-8")


def schema_of(text: str) -> int | None:
    """The contract schema a SKILL.md says it was written for."""
    found = _STAMP.search(text)
    return int(found[1]) if found else None


def written_by(text: str) -> str | None:
    """The mulebox version a copy's last line names, if it has one."""
    found = _WRITTEN_BY.search(text)
    return found[1] if found else None


def body(text: str) -> str:
    """A copy without the line naming the mulebox that wrote it: what is compared."""
    found = _WRITTEN_BY.search(text)
    return text[:found.start()] + "\n" if found else text


def stamped(packaged: str) -> str:
    return packaged.rstrip("\n") + f"\n\n<!-- installed by mulebox {mulebox_version.get_version()} -->\n"


def skill_path(folder: Path) -> Path:
    return folder / "skills" / SKILL_NAME / SKILL_FILE


def config_folders(env: Mapping[str, str], home: Path) -> list[Path]:
    """The Claude config folders that exist here, each once, `CLAUDE_CONFIG_DIR` first."""
    named = env.get(ENV_FOLDER)
    candidates = ([Path(named).expanduser()] if named else [])
    candidates += [home / name for name in HOME_FOLDERS]
    found: dict[Path, Path] = {}
    for folder in candidates:
        if folder.is_dir():
            found.setdefault(folder.resolve(), folder)
    return list(found.values())


def inspect(folder: Path, packaged: str) -> Copy:
    """How the copy in `folder` stands against the packaged skill."""
    path = skill_path(folder)
    if path.parent.is_symlink() or path.is_symlink():
        return Copy(folder, LINKED)
    if not path.is_file():
        return Copy(folder, MISSING)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return Copy(folder, DIFFERS)
    schema, current, wrote = schema_of(text), schema_of(packaged), written_by(text)
    if body(text) == packaged.rstrip("\n") + "\n":
        return Copy(folder, CURRENT, schema, mulebox_version.get_version())
    if schema is None or (current is not None and schema < current):
        return Copy(folder, BEHIND, schema, wrote)
    if current is not None and schema > current:
        return Copy(folder, AHEAD, schema, wrote)
    return Copy(folder, DIFFERS, schema, wrote)


def inspect_all(folders: Iterable[Path], packaged: str) -> list[Copy]:
    return [inspect(folder, packaged) for folder in folders]


def stale_notice(copies: Iterable[Copy]) -> str | None:
    """What `mulebox contract` says when a copy is out of date; None when none is."""
    old = [copy for copy in copies if copy.state in (BEHIND, DIFFERS)]
    if not old:
        return None
    where = ", ".join(str(copy.path) for copy in old)
    return (f"the mulebox skill is out of date ({where}). Run `mulebox skill update`. Only if "
            "this session loaded the skill: read that SKILL.md again, as it has the old text.")


def stale_here() -> str | None:
    """`stale_notice` for the Claude config folders of this user."""
    folders = config_folders(os.environ, Path.home())
    return stale_notice(inspect_all(folders, packaged_text())) if folders else None


def state_here() -> str:
    """This user's skill, as a submit reports it (coordinator/clients.py): `current`,
    `out_of_date` (a copy differs from this mulebox's), or `none` (no copy, only links)."""
    try:
        copies = inspect_all(config_folders(os.environ, Path.home()), packaged_text())
    except OSError:
        return "none"
    if any(copy.state in (BEHIND, DIFFERS) for copy in copies):
        return "out_of_date"
    return "current" if any(copy.state == CURRENT for copy in copies) else "none"


def refresh_here(install: bool = True) -> list[str]:
    """`mulebox setup`: put this mulebox's skill into this user's Claude config folders, so the
    skill moves with mulebox: out-of-date copies are updated and, unless `install` is off
    (`--no-skill`), a folder with none gets one. One line per copy written or refused; current
    and linked copies are left as they are."""
    packaged, lines = packaged_text(), []
    for copy in inspect_all(config_folders(os.environ, Path.home()), packaged):
        if copy.state in (BEHIND, DIFFERS) or (install and copy.state == MISSING):
            done = "installed in" if copy.state == MISSING else "updated to this mulebox's in"
            try:
                write(copy.folder, packaged)
                lines.append(f"the mulebox skill is {done} {copy.folder}")
            except OSError as exc:
                lines.append(f"could not write the mulebox skill in {copy.folder}: {exc}")
    return lines


def write(folder: Path, packaged: str) -> None:
    """Put the packaged skill into `folder`; whoever reads it sees the old text or the new."""
    path = skill_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{SKILL_FILE}.{os.getpid()}.tmp")
    try:
        temp.write_text(stamped(packaged), encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def install(copy: Copy, packaged: str) -> str:
    """Add the skill where it is missing; what `mulebox skill install` says about `copy`."""
    if copy.state == MISSING:
        write(copy.folder, packaged)
        return "installed"
    if copy.state in (CURRENT, LINKED):
        return f"already there ({copy.state})"
    return f"already there ({copy.state}); `mulebox skill update` replaces it"


def update(copy: Copy, packaged: str) -> str:
    """Replace an out-of-date copy; what `mulebox skill update` says about `copy`."""
    if copy.state in (BEHIND, DIFFERS):
        write(copy.folder, packaged)
        return "updated"
    if copy.state == AHEAD:
        return f"left alone: it is newer than this mulebox; upgrade mulebox: {upgrade.command()}"
    if copy.state == LINKED:
        return "left alone: it is a link; update what it points to"
    if copy.state == MISSING:
        return "not installed here; `mulebox skill install` adds it"
    return "already current"
