"""A compose job sent from away that builds, prepared against a fake Docker
(worker/compose_job.py, walled_build.py; M27.8)."""

import json

import pytest

from mulebox.common.compose import ComposeError
from mulebox.common.ids import new_id
from mulebox.worker import builder_probe, compose_job, jobspec
from mulebox.worker.docker import Docker
from mulebox.worker.ports import PortPool

from .fake_docker import FakeDocker, ok

MODEL = {"name": "ignored",
         "services": {"api": {"image": "example-app:ci", "build": {"context": "set below"}},
                      "db": {"image": "postgres:17"}}}


def prepare(tmp_path, monkeypatch, builds_here):
    monkeypatch.setattr(builder_probe, "works", lambda: builds_here)
    monkeypatch.setattr("mulebox.worker.compose_walled.check_registries", lambda model: None)
    job_id, src = new_id("job"), tmp_path / "job" / "src"
    src.mkdir(parents=True)
    model = json.loads(json.dumps(MODEL))
    model["services"]["api"]["build"]["context"] = str(src)  # Compose gives it absolute
    fake = FakeDocker()
    fake.responses[("compose", "config")] = ok(json.dumps(model))
    (src / "Dockerfile").write_text("FROM alpine\nRUN apk add curl\n")
    pool = PortPool(free=lambda port, protocol: True, pick=lambda low, high: 24000)

    def build(extra):
        return jobspec.build_env(job_id, [], base_path="/bin", project_env={}, extra=extra)

    return compose_job.prepare(Docker(fake), pool, job_id, "build-1", "docker-compose.yml",
                               src, {}, build, strict=True, walled_net=f"mulebox-{job_id}"), src


def test_a_build_from_away_is_made_in_the_walled_builder_before_compose(tmp_path, monkeypatch):
    prepared, src = prepare(tmp_path, monkeypatch, builds_here=True)
    script = "\n".join(prepared.script)
    assert script.index("starting the walled builder") < script.index("docker compose up")
    assert "build_archive" in script and "docker load" in script
    model = json.loads((src.parent / compose_job.GENERATED_FILE).read_text())
    api = model["services"]["api"]
    assert "build" not in api and api["pull_policy"] == "never"
    assert api["image"] not in prepared.images  # made here, never pulled
    assert (src.parent / compose_job.BUILDS_FOLDER / "context-0.tar").is_file()
    assert any("walled builder" in note for note in prepared.notes)


def test_a_node_whose_probe_failed_refuses_the_build(tmp_path, monkeypatch):
    with pytest.raises(ComposeError) as refused:
        prepare(tmp_path, monkeypatch, builds_here=False)
    assert refused.value.error_code == "remote.compose_build"
