"""The image a walled builder gives back, checked before `docker load`
(worker/build_archive.py; M27.8)."""

import hashlib
import io
import json
import tarfile

import pytest

from mulebox.worker import build_archive
from mulebox.worker.build_archive import ArchiveRefused

TAG = "mulebox-job-01x-1-api"


def _blob(data: bytes) -> tuple[str, bytes]:
    return hashlib.sha256(data).hexdigest(), data


def archive(tmp_path, *, tags=None, name=None, extra=(), drop=(), manifests=1, index_more=None,
            members_extra=()):
    """What BuildKit writes for `--output type=docker,name=TAG`, changed as asked."""
    layer = _blob(b"layer bytes")
    config = _blob(b'{"architecture":"amd64"}')
    manifest = _blob(json.dumps({
        "schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
        "config": {"digest": f"sha256:{config[0]}", "size": len(config[1])},
        "layers": [{"digest": f"sha256:{layer[0]}", "size": len(layer[1])}]}).encode())
    entry = {"mediaType": "application/vnd.oci.image.manifest.v1+json",
             "digest": f"sha256:{manifest[0]}", "size": len(manifest[1]),
             "annotations": {"io.containerd.image.name": name or f"docker.io/library/{TAG}:latest",
                             "org.opencontainers.image.ref.name": "latest"}}
    index = {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json",
             "manifests": [entry] * manifests, **(index_more or {})}
    listed = [{"Config": f"blobs/sha256/{config[0]}", "RepoTags": tags or [f"{TAG}:latest"],
               "Layers": [f"blobs/sha256/{layer[0]}"]}]
    files = {f"blobs/sha256/{h}": d for h, d in (layer, config, manifest) if h not in drop}
    files.update({"index.json": json.dumps(index).encode(),
                  "manifest.json": json.dumps(listed).encode(),
                  "oci-layout": b'{"imageLayoutVersion":"1.0.0"}', **dict(extra)})
    path = tmp_path / "image.tar"
    with tarfile.open(path, "w") as tar:
        for folder in ("blobs", "blobs/sha256"):
            info = tarfile.TarInfo(folder)
            info.type = tarfile.DIRTYPE
            tar.addfile(info)
        for member_name, data in files.items():
            info = tarfile.TarInfo(member_name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for info in members_extra:
            tar.addfile(info)
    return path


def test_what_buildkit_writes_is_accepted(tmp_path):
    build_archive.check(archive(tmp_path), TAG)
    assert build_archive.main([str(archive(tmp_path)), TAG]) == 0


@pytest.mark.parametrize("changes, said", [
    ({"tags": ["postgres:17"]}, "manifest.json names"),
    ({"tags": [f"{TAG}:latest", "postgres:17"]}, "manifest.json names"),
    ({"name": "docker.io/library/postgres:17"}, "index.json names"),
    ({"manifests": 2}, "exactly one image"),
    ({"index_more": {"annotations": {"x": "y"}}}, "more than an image list"),
    ({"extra": {"repositories": b'{"postgres":{"17":"abc"}}'}}, "repositories"),
    ({"extra": {"blobs/sha256/" + "0" * 64: b"stray"}}, "does not use"),
    ({"extra": {"blobs/sha256/" + hashlib.sha256(b"layer bytes").hexdigest(): b"changed!!!!"}},
     "does not match its digest"),
])
def test_an_archive_that_names_anything_else_is_refused(tmp_path, changes, said):
    with pytest.raises(ArchiveRefused, match=said):
        build_archive.check(archive(tmp_path, **changes), TAG)


def test_a_link_or_a_path_out_is_refused(tmp_path):
    link = tarfile.TarInfo("blobs/sha256/" + "a" * 64)
    link.type, link.linkname = tarfile.SYMTYPE, "/etc/shadow"
    with pytest.raises(ArchiveRefused, match="not a plain file"):
        build_archive.check(archive(tmp_path, members_extra=[link]), TAG)
    out = tarfile.TarInfo("../index.json")
    with pytest.raises(ArchiveRefused, match="path"):
        build_archive.check(archive(tmp_path, members_extra=[out]), TAG)


def test_a_missing_blob_or_a_name_twice_is_refused(tmp_path):
    layer = hashlib.sha256(b"layer bytes").hexdigest()
    with pytest.raises(ArchiveRefused, match="lacks the blob"):
        build_archive.check(archive(tmp_path, drop={layer}), TAG)
    again = tarfile.TarInfo("oci-layout")
    with pytest.raises(ArchiveRefused, match="twice"):
        build_archive.check(archive(tmp_path, members_extra=[again]), TAG)


def test_the_command_says_why_and_exits_1(tmp_path, capsys):
    assert build_archive.main([str(archive(tmp_path, tags=["x:1"])), TAG]) == 1
    assert "refused, not loaded" in capsys.readouterr().err
