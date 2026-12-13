"""The commits the snapshots sent in this process were exactly (client/git_tree.py, M34.1).

`run_job` and a sharded run note each snapshot as it is made; `github_status.around` asks
afterwards, so a status goes only to the commit whose files ran, never to one read before a
change or a commit made while the files were read.
"""

from __future__ import annotations

_sent: list[str] = []


def clear() -> None:
    _sent.clear()


def note(commit: str) -> None:
    _sent.append(commit)


def all_exactly(commit: str) -> bool:
    """True when snapshots were sent and every one was exactly `commit`."""
    return bool(_sent) and all(sent == commit for sent in _sent)


def sent() -> list[str]:
    return list(_sent)
