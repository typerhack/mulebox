"""common/image_sources.py: where images are pulled from, in order (M16.17)."""

import pytest

from mulebox.common import image_sources as s
from mulebox.common.image_sources import SourceError


@pytest.mark.parametrize("given, kept", [
    ("docker.io", "docker.io"), ("Docker Hub", "docker.io"), ("hub", "docker.io"),
    ("index.docker.io", "docker.io"), ("https://Mirror.Example.com/", "mirror.example.com"),
    ("mirror.example.com:5000/hub", "mirror.example.com:5000/hub"),
    ("localhost:5000", "localhost:5000"),
])
def test_a_source_is_kept_in_one_spelling(given, kept):
    assert s.normalize(given) == kept


@pytest.mark.parametrize("given", ["", "mirror", "http://mirror.example.com", "a..b",
                                   "mirror.example.com:99999", "mirror.example.com/a//b",
                                   "mirror .example.com", "x" * 201,
                                   "mirror.example.com:\u0665\u0660\u0660\u0660"])  # Arabic-Indic digits
def test_what_is_not_a_registry_address_is_refused(given):
    with pytest.raises(SourceError):
        s.normalize(given)


def test_a_list_has_each_source_once_and_never_none():
    assert s.clean(["hub", "m.example.com", "docker.io"]) == ["docker.io", "m.example.com"]
    with pytest.raises(SourceError):
        s.clean([])
    with pytest.raises(SourceError):
        s.clean([f"m{i}.example.com" for i in range(s.MAX_SOURCES + 1)])


def test_a_project_s_list_goes_first_then_the_node_s_others():
    assert s.resolve(["p.example.com"], ["docker.io", "n.example.com"]) == [
        "p.example.com", "docker.io", "n.example.com"]
    assert s.resolve(["docker.io", "p.example.com"], None) == ["docker.io", "p.example.com"]
    assert s.resolve(None, None) == ["docker.io"]


@pytest.mark.parametrize("image, names", [
    ("postgres", ["postgres", "m.example.com/library/postgres:latest"]),
    ("postgres:16", ["postgres:16", "m.example.com/library/postgres:16"]),
    ("bitnami/redis:7", ["bitnami/redis:7", "m.example.com/bitnami/redis:7"]),
    ("docker.io/library/node:20", ["docker.io/library/node:20",
                                   "m.example.com/library/node:20"]),
    ("registry:2", ["registry:2", "m.example.com/library/registry:2"]),
    ("ghcr.io/alice/app:1", ["ghcr.io/alice/app:1"]),
    ("localhost:5000/app", ["localhost:5000/app"]),
    ("alpine@sha256:" + "a" * 64, ["alpine@sha256:" + "a" * 64]),
])
def test_mirrors_serve_docker_hub_s_images_only(image, names):
    assert s.candidates(image, ["docker.io", "m.example.com"]) == names


def test_the_order_is_the_list_s():
    assert s.candidates("node:20", ["m.example.com/hub", "docker.io"]) == [
        "m.example.com/hub/library/node:20", "node:20"]
    assert s.candidates("node:20", ["m.example.com"]) == ["m.example.com/library/node:20"]
