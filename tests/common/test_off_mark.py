"""The mark of `mulebox off` (common/off_mark.py): it survives a power cut, written or removed."""

import os

from mulebox.common import off_mark


def test_the_folder_is_forced_to_disk_after_the_mark_is_there_and_after_it_is_gone(monkeypatch, tmp_path):
    folder, synced = tmp_path / ".mulebox", []

    def sync(fd):
        if os.path.sameopenfile(fd, here):
            synced.append(off_mark.path(tmp_path).exists())
    folder.mkdir()
    here = os.open(folder, os.O_RDONLY)
    monkeypatch.setattr(os, "fsync", sync)
    off_mark.write({"state": off_mark.OFF}, tmp_path)
    off_mark.remove(tmp_path)
    os.close(here)
    assert synced == [True, False]
