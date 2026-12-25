"""A checkout's files told the git way, as a snapshot of it would tell them (M34.4; the rules:
client/git_tree.py). GitHub CI's question job computes this on its own checkout and asks the
node whether exactly these files passed (coordinator/passed.py).

The same walk as a snapshot (tree.py: the files git lists minus the excludes, links never
followed, links pointing outside left out) and the same `tree`, with no archive written. The
commit comparison is made too: `left_out` and whether the checkout is exactly its commit.
"""

from __future__ import annotations

from pathlib import Path

from mulebox.client import git_tree, gitinfo
from mulebox.client.excludes import Excludes, Patterns
from mulebox.client.tree import link_stays_inside, selected_paths, walk


def files_of(root: Path, exclude: tuple[str, ...] = (),
             ignore_changes: tuple[str, ...] = ()) -> git_tree.GitFiles:
    root = Path(root).resolve()
    commit = gitinfo.base_commit(root)
    return collect(root, exclude, ignore_changes).against(root, commit, Excludes(exclude))


def collect(root: Path, exclude: tuple[str, ...] = (),
            ignore_changes: tuple[str, ...] = ()) -> git_tree.GitTree:
    """Every file a snapshot of the checkout would send, with its git mode and object id."""
    root = Path(root).resolve()
    algorithm = git_tree.algorithm(root)
    found = git_tree.GitTree(Patterns(ignore_changes))
    for entry in walk(root, selected_paths(root, Excludes(exclude))):
        if entry.link is not None:
            if not link_stays_inside(entry.path, entry.link):
                found.skipped.add(entry.path)
                continue
            found.add(entry.path, entry.st.st_mode, git_tree.link_blob(entry.link, algorithm))
            continue
        blob = git_tree.BlobHash(entry.st.st_size, algorithm)
        assert entry.file is not None
        for chunk in iter(lambda: entry.file.read(1024 * 1024), b""):  # type: ignore[union-attr]
            blob.update(chunk)
        found.add(entry.path, entry.st.st_mode, blob.hexdigest())
    return found
