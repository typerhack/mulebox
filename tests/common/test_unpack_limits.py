"""What an archive or list from elsewhere may unpack to (M27.2): refused before it is read."""

import gzip
import io
import json
import tarfile

import pytest

from mulebox.common import manifest, unpack_limits
from mulebox.common.unpack_limits import Budget, UnpackLimit, gunzip, read_capped


def entry(name: str, size: int = 0) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size = size
    return info


def test_a_budget_counts_bytes_of_files():
    budget = Budget("the snapshot", max_bytes=10, max_members=100)
    budget.take(entry("a", 6))
    budget.take(entry("b", 4))
    with pytest.raises(UnpackLimit, match="unpacks to more than"):
        budget.take(entry("c", 1))


def test_a_budget_counts_entries():
    budget = Budget("the snapshot", max_bytes=10, max_members=2)
    budget.take(entry("a"))
    budget.take(entry("b"))
    with pytest.raises(UnpackLimit, match="more than 2 entries") as caught:
        budget.take(entry("c"))
    assert caught.value.error_code == "request.too_large" and caught.value.fix


def test_a_link_has_no_bytes():
    link = entry("current", 1 << 40)
    link.type = tarfile.SYMTYPE
    Budget("the snapshot", max_bytes=10).take(link)


def test_a_gzip_bomb_list_stops_at_its_limit():
    bomb = gzip.compress(b"0" * (4 << 20))  # 4 MiB of zeros packs to a few KiB
    assert len(bomb) < 64 << 10
    with pytest.raises(UnpackLimit, match="the file list"):
        gunzip(bomb, "the file list", max_bytes=1 << 20)
    assert gunzip(gzip.compress(b"[]"), "the file list") == b"[]"


# mtime=0 and ids: the gzip header holds the time, and test workers must collect the same names.
@pytest.mark.parametrize("data", [b"not gzip", gzip.compress(b"[1, 2]", mtime=0)[:-12]],
                         ids=["not-gzip", "cut-short"])
def test_broken_gzip_is_a_value_error(data):
    with pytest.raises(ValueError):
        gunzip(data, "the file list")


def test_a_bomb_manifest_is_refused(monkeypatch):
    monkeypatch.setattr(unpack_limits, "MAX_LIST_BYTES", 1 << 20)
    huge = {f"f{i:07d}": "0" * 24 for i in range(60_000)}  # about 2.5 MiB of JSON
    with pytest.raises(UnpackLimit):
        manifest.decode(gzip.compress(json.dumps(huge).encode()))


def test_manifest_read_stops_before_hashing_past_the_budget(monkeypatch):
    monkeypatch.setattr(unpack_limits, "MAX_MEMBERS", 3)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for name in "abcd":
            tar.addfile(entry(name), io.BytesIO(b""))
    raw.seek(0)
    with pytest.raises(UnpackLimit):
        manifest.read(raw)


def test_read_capped():
    assert read_capped(io.BytesIO(b"1234"), "the list", 4) == b"1234"
    with pytest.raises(UnpackLimit, match="larger than"):
        read_capped(io.BytesIO(b"12345"), "the list", 4)
