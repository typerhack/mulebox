"""An isolated job's container (worker/isolated.py, runspec.py; M23.1)."""

import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from mulebox.common import compose, isolation
from mulebox.common.ids import new_id
from mulebox.worker import isolated, job_image, jobspec, runspec
from mulebox.worker.executor import ExecutorError, RunSpec
from mulebox.worker.ports import PortPool

from .fakes import claim_body


class Docker:
    """Only its presence counts here: the job's unit runs `docker`, not the worker."""


@pytest.fixture
def machine(paths):
    return runspec.Machine("build-1", paths, Docker(), PortPool())


def build(machine, tmp_path, needs=("isolated",), env=None, project="example-app"):
    claim = {**claim_body(["make", "test"]), "needs": list(needs), "env": env or {},
             "project": project}
    job_id = new_id("job")
    spec, notes = runspec.build(machine, job_id, claim, tmp_path, tmp_path / "out.log", [])
    return job_id, spec, notes


def run_part(spec):
    """The `docker create ...` command line in the unit's script, as words."""
    script = spec.argv[2]
    words = shlex.split(script[script.index("docker create"):].replace(' "${mulebox_tools[@]}"', ""))
    return words[:words.index(">/dev/null")]


def test_a_job_that_asks_runs_in_a_confined_container_of_its_own(machine, tmp_path):
    job_id, spec, notes = build(machine, tmp_path, env={"API_TOKEN": "s3cret-value"})
    run = run_part(spec)
    assert run[:4] == ["docker", "create", "--rm", "--init"]
    for flag in (["--cap-drop", "ALL"], ["--security-opt", "no-new-privileges"],
                 ["--read-only"], ["--network", isolated.name(job_id)]):
        assert any(run[i:i + len(flag)] == flag for i in range(len(run)))
    assert f"{compose.LABEL_JOB}={job_id}" in run and f"{compose.LABEL_WORKER}=build-1" in run
    assert f"{tmp_path}:{tmp_path}:rw" in run
    assert run[run.index("--workdir") + 1] == str(tmp_path)
    assert run[-3:-1] == ["bash", "-c"] and "make test" in run[-1]
    assert spec.argv[2].rstrip().endswith(f"docker start --attach {isolated.name(job_id)}")
    assert "isolated: runs in a container" in notes[0]


def test_values_reach_the_container_by_name_only(machine, tmp_path):
    _, spec, _ = build(machine, tmp_path, env={"API_TOKEN": "s3cret-value"})
    carried = isolated.CARRIED + "API_TOKEN"
    assert spec.env[carried] == "s3cret-value"  # the unit's environment holds it, renamed
    assert "API_TOKEN" not in spec.env and "s3cret-value" not in spec.argv[2]
    run = run_part(spec)
    assert run[run.index(carried) - 1] == "--env"
    assert isolated.UNCARRY in run[-1]  # back under its name before the job's lines
    assert f"HOME={isolated.HOME}" in run
    assert not any(arg.startswith("PATH=") and "/opt/homebrew" in arg for arg in run)


def test_nothing_of_the_node_is_mounted_but_what_the_job_needs(machine, paths, tmp_path):
    (paths.cache / "toolchains").mkdir(parents=True, exist_ok=True)
    _, spec, _ = build(machine, tmp_path)
    mounts = [arg for i, arg in enumerate(run_part(spec)) if run_part(spec)[i - 1] == "--volume"]
    assert f"{paths.cache / 'toolchains'}:{paths.cache / 'toolchains'}:ro" in mounts
    assert all(not m.startswith(str(paths.cache.parent.parent / ".ssh")) for m in mounts)
    assert not any("docker.sock" in m for m in mounts)
    assert len(mounts) == 2  # the tree and the toolchains; no repo.git yet, no caches


def test_mulebox_builds_its_image_once_and_a_project_may_name_its_own(machine, tmp_path):
    _, spec, _ = build(machine, tmp_path)
    recipe = job_image.dockerfile(job_image.base_image())
    assert job_image.tag(recipe) in run_part(spec) and shlex.quote(recipe) in spec.argv[2]
    _, own, notes = build(machine, tmp_path, env={isolation.IMAGE_KEY: "ghcr.io/example/ci:1"})
    assert "ghcr.io/example/ci:1" in run_part(own)
    assert isolation.IMAGE_KEY not in own.env
    assert "ghcr.io/example/ci:1" in notes[0]


def test_a_bad_image_name_from_an_older_client_is_refused(machine, tmp_path):
    with pytest.raises(jobspec.JobSpecError, match="image"):
        build(machine, tmp_path, env={isolation.IMAGE_KEY: "--privileged"})


def test_a_job_that_does_not_ask_runs_as_before(machine, tmp_path):
    _, spec, _ = build(machine, tmp_path, needs=())
    assert "docker" not in spec.argv[2]


def test_isolation_needs_docker(paths, tmp_path):
    with pytest.raises(ExecutorError, match="no Docker"):
        build(runspec.Machine("build-1", paths, None, PortPool()), tmp_path)


def test_the_image_is_the_nodes_own_system(tmp_path):
    release = tmp_path / "os-release"
    release.write_text('ID=ubuntu\nVERSION_ID="24.04"\n')
    assert job_image.base_image(release) == "ubuntu:24.04"
    release.write_text('ID=fedora\nVERSION_ID="41"\n')
    assert job_image.base_image(release) == job_image.FALLBACK_BASE
    assert job_image.base_image(tmp_path / "missing") == job_image.FALLBACK_BASE
    release.write_text('ID=debian\nVERSION_ID="12; rm -rf /"\n')
    assert job_image.base_image(release) == job_image.FALLBACK_BASE


def test_wrap_keeps_everything_but_the_command(tmp_path):
    spec = RunSpec("mulebox-job-x", ("bash", "-c", "true"), tmp_path, {"A": "1"}, tmp_path / "l")
    wrapped = isolated.wrap(spec, new_id("job"), "build-1", image="alpine:3", bins=[],
                            read_write=[], read_only=[], uid=1000, gid=1000)
    assert (wrapped.name, wrapped.cwd, wrapped.log_path) == (spec.name, spec.cwd, spec.log_path)
    assert wrapped.env == {isolated.CARRIED + "A": "1"}
    assert "1000:1000" in wrapped.argv[2]


def test_the_units_script_makes_the_container_joins_it_and_starts_it(tmp_path, paths):
    """The script itself, run with a stand-in `docker` that records its calls."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls"
    fake = bin_dir / "docker"
    fake.write_text(f"""#!/bin/bash
echo "$*" >> {calls}
case "$1 $2" in
  "network ls") echo net-a; echo net-b ;;
  "image inspect") exit 1 ;;
esac
""")
    fake.chmod(0o755)
    job_id = new_id("job")
    generated = tmp_path / "compose.json"
    generated.write_text("{}")
    short = Path(tempfile.mkdtemp(prefix="mb", dir="/tmp"))  # a socket path must be short
    door = short / "door.sock"
    access = isolated.ComposeAccess("mulebox-x", generated, door,
                                    ((41000, "db", 5432),))
    spec = RunSpec("unit", ("bash", "-c", "true"), tmp_path, {"A": "1"}, tmp_path / "log")
    wrapped = isolated.wrap(spec, job_id, "build-1", image=None, bins=[], read_write=[],
                            read_only=[], host_lines=["echo compose-up"], access=access)
    script = wrapped.argv[2].replace(
        "-m mulebox.worker.docker_door", "-c 'import socket,sys; s=socket.socket(socket.AF_UNIX);"
        f" s.bind(\"{door}\")' #")
    done = subprocess.run(["bash", "-c", script], env={**os.environ, "PATH": f"{bin_dir}:/usr/bin:/bin"},
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("compose-up\nmulebox: building the image")
    order = [line.split()[0] + " " + line.split()[1] for line in calls.read_text().splitlines()]
    assert order == ["network create", "image inspect", "build --quiet", "create --rm",
                     "network ls", "network connect", "network connect", "start --attach"]
    create = next(ln for ln in calls.read_text().splitlines() if ln.startswith("create"))
    assert f"{door}:{isolated.DOOR}" in create
    shutil.rmtree(short)
    assert f"DOCKER_HOST=unix://{isolated.DOOR}" in create
    assert isolated.inner_lines(access)[1].startswith(f"  python3 {isolated.FORWARDER}")


def test_nothing_a_project_sets_acts_on_the_nodes_shell(machine, tmp_path):
    """LD_PRELOAD is allowed for a job with no compose services; on the node it would load a
    library of the job's into the bash and docker that start the container."""
    _, spec, _ = build(machine, tmp_path, env={"LD_PRELOAD": str(tmp_path / "evil.so")})
    assert set(spec.env) <= {"PATH", "HOME"} | {n for n in spec.env if n.startswith(isolated.CARRIED)}
    assert spec.env[isolated.CARRIED + "LD_PRELOAD"] == str(tmp_path / "evil.so")


def test_the_carried_values_come_back_under_their_names_inside(tmp_path):
    env = {isolated.CARRIED + "MULTI": "a\nb c", isolated.CARRIED + "LD_PRELOAD": "x", "KEEP": "k",
           isolated.CARRIED + "mulebox_v": "PATH"}  # a name a project may set
    done = subprocess.run(["bash", "-c", isolated.UNCARRY + '\nprintf "%s|%s|%s|" "$MULTI" '
                           '"$LD_PRELOAD" "$KEEP"; env | grep -c MULEBOX_CARRIED_ || true'],
                          env={"PATH": "/usr/bin:/bin", **env}, capture_output=True, text=True)
    assert done.stdout == "a\nb c|x|k|0\n", done.stderr  # PATH still there: grep ran


def test_the_repository_reaches_the_container_read_only(machine, paths, tmp_path):
    repo = paths.project_home("example-app") / "repo.git"
    repo.mkdir(parents=True)
    _, spec, _ = build(machine, tmp_path)
    assert f"{repo}:{repo}:ro" in run_part(spec)


def test_mulebox_s_base_and_a_project_s_image_are_pulled_down_the_sources(tmp_path):
    spec = RunSpec("mulebox-job-x", ("bash", "-c", "true"), tmp_path, {}, tmp_path / "l")
    wrapped = isolated.wrap(spec, new_id("job"), "build-1", image="node:20", bins=[],
                            read_write=[], read_only=[], sources=["m.example.com", "docker.io"])
    script = wrapped.argv[2]
    assert "mulebox_image node:20 m.example.com/library/node:20 node:20" in script
    assert script.index("mulebox_image node:20") < script.index("docker create")
    plain = isolated.wrap(spec, new_id("job"), "build-1", image=None, bins=[], read_write=[],
                          read_only=[], sources=["m.example.com"]).argv[2]
    base = isolated.job_image.base_image()
    assert f"  mulebox_image {base} m.example.com/library/{base}" in plain
