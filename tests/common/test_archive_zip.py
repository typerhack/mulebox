"""common/archive.py extract_zip: a toolchain's zip, with the checks a tar gets."""

import stat
import zipfile

import pytest

from mulebox.common.archive import ArchiveError, extract_zip
from mulebox.common.safepath import Roots
from mulebox.common.unpack_limits import MAX_MEMBERS


def make_zip(path, entries):
    """entries: name -> bytes, or (bytes, unix mode)."""
    with zipfile.ZipFile(path, "w") as zipped:
        for name, value in entries.items():
            data, mode = value if isinstance(value, tuple) else (value, 0o644)
            info = zipfile.ZipInfo(name)
            info.external_attr = (stat.S_IFREG | mode) << 16 if not name.endswith("/") else \
                (stat.S_IFDIR | 0o755) << 16
            zipped.writestr(info, data)
    return path


@pytest.fixture
def roots(tmp_path):
    (tmp_path / "root").mkdir()
    return Roots((tmp_path / "root",))


def test_files_land_under_the_prefix_with_their_execute_bit(tmp_path, roots):
    archive = make_zip(tmp_path / "bun.zip", {"bun-linux-x64/": b"",
                                              "bun-linux-x64/bun": (b"#!/bin/sh\n", 0o755),
                                              "bun-linux-x64/LICENSE": b"MIT\n"})
    dest = extract_zip(archive, tmp_path / "root" / "out", roots, strip_prefix="bun-linux-x64")
    assert (dest / "bun").read_bytes() == b"#!/bin/sh\n"
    assert (dest / "bun").stat().st_mode & 0o111 and not (dest / "LICENSE").stat().st_mode & 0o111


@pytest.mark.parametrize("name", ["../escape", "/etc/passwd", "a/../../escape", "a\\b"])
def test_a_name_that_leaves_the_folder_is_refused(tmp_path, roots, name):
    archive = make_zip(tmp_path / "bad.zip", {name: b"x"})
    with pytest.raises(ArchiveError):
        extract_zip(archive, tmp_path / "root" / "out", roots)
    assert not (tmp_path / "escape").exists()


def test_a_link_an_entry_outside_the_prefix_and_too_many_entries_are_refused(tmp_path, roots,
                                                                              monkeypatch):
    archive = make_zip(tmp_path / "link.zip", {"bun-x/bun": (b"/etc/passwd", stat.S_IFLNK | 0o777)})
    with pytest.raises(ArchiveError, match="link"):
        extract_zip(archive, tmp_path / "root" / "a", roots, strip_prefix="bun-x")
    archive = make_zip(tmp_path / "other.zip", {"elsewhere/bun": b"x"})
    with pytest.raises(ArchiveError, match="not under"):
        extract_zip(archive, tmp_path / "root" / "b", roots, strip_prefix="bun-x")
    from mulebox.common import unpack_limits
    monkeypatch.setattr(unpack_limits, "MAX_MEMBERS", 2)
    archive = make_zip(tmp_path / "many.zip", {f"f{i}": b"x" for i in range(3)})
    with pytest.raises(ArchiveError, match="more than 2 entries"):
        extract_zip(archive, tmp_path / "root" / "c", roots)
    assert MAX_MEMBERS > 2


def test_a_broken_zip_says_so(tmp_path, roots):
    (tmp_path / "broken.zip").write_bytes(b"not a zip")
    with pytest.raises(ArchiveError, match="cannot extract"):
        extract_zip(tmp_path / "broken.zip", tmp_path / "root" / "out", roots)
