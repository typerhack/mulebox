"""A job sent from away: isolated, on a network with no way out but the egress proxy
(worker/walled.py, isolated.py, runspec.py; M27.8)."""

import os
import shlex
import subprocess

import pytest

from mulebox.common import compose, isolation
from mulebox.common.ids import new_id
from mulebox.worker import isolated, job_image, runspec, walled
from mulebox.worker.executor import RunSpec
from mulebox.worker.ports import PortPool

from .fakes import claim_body


class Docker:
    """Only its presence counts here: the job's unit runs `docker`, not the worker."""


@pytest.fixture
def machine(paths):
    return runspec.Machine("build-1", paths, Docker(), PortPool())


def build(machine, tmp_path, needs=(isolation.WALLED,), env=None):
    claim = {**claim_body(["make", "test"]), "needs": list(needs), "env": env or {},
             "project": "example-app"}
    job_id = new_id("job")
    spec, notes = runspec.build(machine, job_id, claim, tmp_path, tmp_path / "out.log", [])
    return job_id, spec, notes


def job_create(spec):
    """The job container's `docker create` line, as words (the proxy's comes first)."""
    script = spec.argv[2]
    words = shlex.split(script[script.rindex("docker create"):])
    return words[:words.index(">/dev/null")]


def test_walled_alone_runs_isolated_on_an_internal_network(machine, tmp_path):
    job_id, spec, notes = build(machine, tmp_path)
    script = spec.argv[2]
    net = isolated.name(job_id)
    assert ("docker network create --internal --opt com.docker.network.bridge.inhibit_ipv4=true"
            " --label") in script  # no route out, and no address of the node on the bridge
    assert script.index("--internal") < script.index(walled.out_name(net))
    run = job_create(spec)
    assert run[run.index("--network") + 1] == net
    assert "sent from away: no home network" in notes[0]


def test_the_job_is_pointed_at_the_proxy_and_its_own_proxy_is_not_passed(machine, tmp_path):
    _, spec, _ = build(machine, tmp_path, env={"HTTPS_PROXY": "http://192.168.1.50:8080"})
    run = job_create(spec)
    url = f"http://{walled.ALIAS}:{walled.PORT}"
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY"):
        assert f"{name}={url}" in run
    assert f"NO_PROXY={walled.NO_PROXY}" in run
    assert "HTTPS_PROXY" not in run  # by name, which would pass the job's own value
    assert "192.168.1.50" not in spec.argv[2]


def test_the_proxy_runs_confined_from_muleboxs_image_even_with_a_projects_own(machine, tmp_path):
    job_id, spec, _ = build(machine, tmp_path,
                            env={isolation.IMAGE_KEY: "ghcr.io/example/ci:1"})
    script = spec.argv[2]
    own = job_image.tag(job_image.dockerfile(job_image.base_image()))
    proxy = shlex.split(next(ln for ln in script.splitlines() if "egress_proxy" in ln))
    assert own in proxy and "--cap-drop" in proxy and "--read-only" in proxy
    assert proxy[proxy.index("--network") + 1] == walled.out_name(isolated.name(job_id))
    assert f"{compose.LABEL_JOB}={job_id}" in proxy
    assert "ghcr.io/example/ci:1" in job_create(spec)
    assert "docker build --quiet" in script  # mulebox's image, for the proxy


def test_a_walled_compose_job_makes_its_proxy_before_its_services_come_up(tmp_path):
    job_id = new_id("job")
    access = isolated.ComposeAccess("mulebox-p", tmp_path / "compose.json", tmp_path / "door",
                                    services=("api", "db"))
    spec = RunSpec("unit", ("bash", "-c", "true"), tmp_path,
                   {"A": "1", "HTTPS_PROXY": "http://192.168.1.50:3128"}, tmp_path / "log")
    wrapped = isolated.wrap(spec, job_id, "build-1", image=None, bins=[], read_write=[],
                            read_only=[], host_lines=["docker compose up --no-start"],
                            access=access, walled=True)
    script = wrapped.argv[2]
    proxy = walled.proxy_name(isolated.name(job_id))
    assert script.index(f"docker start {proxy}") < script.index("docker compose up --no-start")
    create = job_create(wrapped)
    assert f"NO_PROXY={walled.NO_PROXY},api,db" in create
    assert "HTTPS_PROXY" not in create, "the project's own proxy is not passed by name"
    assert "192.168.1.50:3128" not in script


def test_the_compose_lines_join_the_proxy_to_every_network_of_the_job():
    lines = "\n".join(walled.compose_lines("label=com.docker.compose.project=p", "mbx-job"))
    assert "docker network ls --quiet --filter label=com.docker.compose.project=p" in lines
    assert f'docker network connect --alias {walled.ALIAS} "$net" mbx-job-egress' in lines


def test_an_isolated_job_from_home_is_not_walled(machine, tmp_path):
    _, spec, notes = build(machine, tmp_path, needs=(isolation.CAPABILITY,))
    assert "--internal" not in spec.argv[2] and "egress" not in spec.argv[2]
    assert "HTTPS_PROXY" not in spec.argv[2] and "from away" not in notes[0]


def test_the_units_script_starts_the_proxy_first_and_tells_what_it_refused(tmp_path):
    """The script itself, with a stand-in `docker` that records its calls; the job fails, and
    its exit code is the script's, after the refused destinations."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls"
    fake = bin_dir / "docker"
    fake.write_text(f"""#!/bin/bash
echo "$*" >> {calls}
case "$1 $2" in
  "image inspect") exit 0 ;;
  "start --attach") echo job-output; exit 7 ;;
esac
if [ "$1" = logs ]; then
  echo "mulebox: egress proxy listening on 0.0.0.0:3128"
  echo "mulebox: allowed pypi.org:443"
  echo "mulebox: refused 192.168.1.50:22: 192.168.1.50 is 192.168.1.50, not public"
fi
""")
    fake.chmod(0o755)
    job_id = new_id("job")
    spec = RunSpec("unit", ("bash", "-c", "true"), tmp_path, {"A": "1"}, tmp_path / "log")
    wrapped = isolated.wrap(spec, job_id, "build-1", image=None, bins=[], read_write=[],
                            read_only=[], walled=True)
    done = subprocess.run(["bash", "-c", wrapped.argv[2]],
                          env={**os.environ, "PATH": f"{bin_dir}:/usr/bin:/bin"},
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 7, done.stderr
    assert "job-output" in done.stdout and "refused 192.168.1.50:22" in done.stdout
    assert "allowed pypi.org" not in done.stdout
    order = [" ".join(line.split()[:2]) for line in calls.read_text().splitlines()]
    proxy = walled.proxy_name(isolated.name(job_id))
    assert order[:6] == ["network create", "image inspect", "network create", "create --rm",
                         "network connect", f"start {proxy}"]
    assert order[-3:] == ["create --rm", "start --attach", f"logs {proxy}"]
    first = calls.read_text().splitlines()[0]
    assert first.startswith("network create --internal")
