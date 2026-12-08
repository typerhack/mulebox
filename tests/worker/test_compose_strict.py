"""An isolated compose job's files read nothing of the node outside the job
(worker/compose_strict.py, door_rules.start_problem)."""

import json
import os
from pathlib import Path

import pytest

from mulebox.common.compose import ComposeError
from mulebox.worker import compose_strict, door_rules


@pytest.fixture
def checkout(tmp_path):
    folder = tmp_path / "tree"
    (folder / "storage").mkdir(parents=True)
    return folder


@pytest.fixture
def outside(tmp_path):
    secret = tmp_path / "home" / ".ssh"
    secret.mkdir(parents=True)
    (secret / "id_ed25519").write_text("key")
    return secret


def service(**spec):
    return {"services": {"app": {"image": "alpine:3", **spec}}}


def bind(source, read_only=True):
    return {"type": "bind", "source": str(source), "target": "/x", "read_only": read_only}


def refused(model, checkout, shared=()):
    with pytest.raises(ComposeError, match="outside the project") as caught:
        compose_strict.check(model, checkout, shared)
    return str(caught.value)


def test_a_read_only_mount_of_the_nodes_keys_is_refused(checkout, outside):
    assert "app mounts" in refused(service(volumes=[bind(outside)]), checkout)


def test_the_project_its_caches_and_the_time_zone_may_be_mounted(checkout, tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    compose_strict.check(service(volumes=[
        bind(checkout, False), bind(checkout / "storage", False), bind(cache, False),
        {"type": "volume", "source": "data", "target": "/data"},
        *([bind("/etc/localtime")] if os.path.exists("/etc/localtime") else [])]),
        checkout, [cache])


def test_the_time_zone_file_only_read_only(checkout):
    refused(service(volumes=[bind("/etc/localtime", read_only=False)]), checkout)


def test_a_link_in_the_project_that_leads_out_counts_as_out(checkout, outside):
    (checkout / "keys").symlink_to(outside)
    refused(service(volumes=[bind(checkout / "keys")]), checkout)


def test_secrets_configs_and_env_files_outside_are_refused(checkout, outside):
    key = outside / "id_ed25519"
    refused({"services": {}, "secrets": {"k": {"file": str(key)}}}, checkout)
    refused({"services": {}, "configs": {"k": {"file": str(key)}}}, checkout)
    refused(service(env_file=[{"path": str(key), "required": True}]), checkout)
    refused(service(env_file=str(key)), checkout)
    (checkout / ".env").write_text("A=1")
    compose_strict.check(service(env_file=[str(checkout / ".env")]), checkout)


def test_a_build_reads_only_the_project(checkout, outside):
    refused(service(build={"context": str(outside)}), checkout)
    refused(service(build={"context": str(checkout), "dockerfile": str(outside / "id_ed25519")}),
            checkout)
    refused(service(build={"context": str(checkout), "dockerfile": "../home/.ssh/id_ed25519"}),
            checkout)
    refused(service(build={"context": str(checkout),
                           "additional_contexts": {"keys": str(outside)}}), checkout)
    refused(service(build={"context": str(checkout),
                           "additional_contexts": [f"keys={outside}"]}), checkout)
    compose_strict.check(service(build={
        "context": str(checkout), "dockerfile": "Dockerfile",
        "additional_contexts": {"base": "docker-image://alpine:3", "app": "service:app"}}),
        checkout)
    compose_strict.check(service(build={"context": "https://github.com/example/app.git"}),
                         checkout)


def inspect(*sources):
    return json.dumps({"Mounts": [{"Type": "bind", "Source": str(s)} for s in sources]
                      + [{"Type": "volume", "Source": "/var/lib/docker/volumes/x"}]}).encode()


def test_a_service_mounting_a_folder_the_job_could_swap_is_not_restarted_from_inside(checkout):
    assert door_rules.start_problem(inspect(checkout / "storage"), [checkout]) is not None
    assert door_rules.start_problem(inspect(checkout, "/etc/localtime"), [checkout]) is None
    assert door_rules.start_problem(b"not json", [checkout]) is not None


def test_start_and_restart_are_marked_for_that_look():
    for verb in ("start", "restart"):
        assert door_rules.decide("POST", f"/v1.45/containers/abc/{verb}", "l=1", set()).starts
    assert not door_rules.decide("POST", "/v1.45/containers/abc/stop", "l=1", set()).starts
