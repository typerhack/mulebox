"""A new store for a test, copied instead of built.

A new store goes through every schema there ever was, about 60 ms on a node, and more than a thousand
tests open one. The first is built the real way, by `Store.open`; the others get a copy of it, which
`open` still checks and brings up to date as any store it finds. Tests about how a store is made
(REAL) build theirs each time.
"""

import shutil
from pathlib import Path

from mulebox.coordinator import store

REAL = ("test_migration", "test_store_durability")


def use(monkeypatch, folder: Path) -> None:
    """`Store.open` starts from the copy kept in `folder` where it would make a file."""
    real, model = store.Store.open, folder / "ready-store.db"

    def open_ready(self):
        if self.readonly or self.path.exists() or not self.path.parent.is_dir():
            return real(self)
        if not model.exists():
            part = folder / "ready-store.part"
            made = store.Store(part)
            real(made)
            made.close()
            part.replace(model)
        shutil.copyfile(model, self.path)
        return real(self)

    monkeypatch.setattr(store.Store, "open", open_ready)
