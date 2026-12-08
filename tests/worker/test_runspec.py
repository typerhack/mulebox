"""What a job's capabilities add to its environment."""

import pytest

from mulebox.common import compose, fresh_paths
from mulebox.common.ids import new_id
from mulebox.worker import jobspec, runspec
from mulebox.worker.executor import ExecutorError
from mulebox.worker.ports import HIGH, LOW, PortPool

from .fakes import claim_body


@pytest.fixture
def machine(paths):
    return runspec.Machine("build-1", paths, None, PortPool())


def build(machine, tmp_path, needs=(), env=None):
    claim = {**claim_body(["true"]), "needs": list(needs), "env": env or {}}
    return runspec.build(machine, new_id("job"), claim, tmp_path, tmp_path / "out.log", [])


def test_playwright_jobs_share_a_folder_in_the_cache_root(machine, paths, tmp_path):
    spec, _ = build(machine, tmp_path, needs=["playwright"])
    assert spec.env["PLAYWRIGHT_SKIP_BROWSER_GC"] == "1"
    assert spec.env["PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT"] == "120000"
    assert spec.env["PLAYWRIGHT_BROWSERS_PATH"] == str(paths.cache / "playwright")
    assert (paths.cache / "playwright").is_dir()


def test_other_jobs_keep_playwrights_default(machine, paths, tmp_path):
    spec, _ = build(machine, tmp_path, needs=["node"])
    assert "PLAYWRIGHT_BROWSERS_PATH" not in spec.env
    assert "PLAYWRIGHT_SKIP_BROWSER_GC" not in spec.env
    assert not (paths.cache / "playwright").exists()


def test_env_cannot_move_the_browser_folder(machine, paths, tmp_path):
    spec, _ = build(machine, tmp_path, needs=["playwright"],
                    env={"PLAYWRIGHT_BROWSERS_PATH": "/somewhere/else"})
    assert spec.env["PLAYWRIGHT_BROWSERS_PATH"] == str(paths.cache / "playwright")


def test_compose_without_docker_is_refused(machine, tmp_path):
    with pytest.raises(ExecutorError, match="no Docker"):
        build(machine, tmp_path, env={"MULEBOX_COMPOSE_FILES": "a.yml"})


def with_job_env(paths):
    return runspec.Machine("build-1", paths, None, PortPool(), {"NODE_OPTIONS": "--slow-net"})


def test_the_machines_job_env_reaches_every_job(paths, tmp_path):
    spec, _ = build(with_job_env(paths), tmp_path)
    assert spec.env["NODE_OPTIONS"] == "--slow-net"


def test_a_project_overrides_the_machine(paths, tmp_path):
    spec, _ = build(with_job_env(paths), tmp_path, env={"NODE_OPTIONS": "--max-old-space-size=2048"})
    assert spec.env["NODE_OPTIONS"] == "--max-old-space-size=2048"


def test_a_project_can_add_to_the_machine(paths, tmp_path):
    env = {"NODE_OPTIONS": "${NODE_OPTIONS} --max-old-space-size=2048"}
    spec, _ = build(with_job_env(paths), tmp_path, env=env)
    assert spec.env["NODE_OPTIONS"] == "--slow-net --max-old-space-size=2048"


def test_the_machine_cannot_change_what_mulebox_sets(paths, tmp_path):
    machine = runspec.Machine("build-1", paths, None, PortPool(), {"MULEBOX": "0"})
    spec, _ = build(machine, tmp_path)
    assert spec.env["MULEBOX"] == "1"


@pytest.mark.parametrize("name", ["BASH_ENV", "PATH", "BASH_FUNC_docker%%"])
def test_the_worker_refuses_what_an_older_client_let_through(machine, tmp_path, name):
    with pytest.raises(jobspec.JobSpecError, match="env "):
        build(machine, tmp_path, env={name: "./prelude.sh"})


def test_a_compose_name_is_fine_without_compose(machine, tmp_path):
    spec, _ = build(machine, tmp_path, env={"COMPOSE_PROFILES": "ci"})
    assert spec.env["COMPOSE_PROFILES"] == "ci"


def test_the_worker_refuses_compose_names_for_a_compose_job(machine, tmp_path):
    env = {compose.COMPOSE_FILES_KEY: "a.yml", "DOCKER_HOST": "tcp://192.168.1.50:2375"}
    with pytest.raises(jobspec.JobSpecError, match="DOCKER_HOST"):
        build(machine, tmp_path, env=env)


def test_no_runtime_limit_when_the_coordinator_runs_the_limits():
    assert runspec._runtime_limit({"limits": "coordinator", "timeout_min": 1}) is None


def test_an_older_coordinator_keeps_the_hard_limit():
    assert runspec._runtime_limit({"timeout_min": 2}) == 120.0


def test_a_jobs_own_port_is_free_held_and_in_its_env(machine, tmp_path):
    job_id = new_id("job")
    claim = {**claim_body(["true"]), "env": {
        "MULEBOX_HOST_PORTS": "vite,my-api", "URL": "http://127.0.0.1:${MULEBOX_PORT_VITE}"}}
    spec, notes = runspec.build(machine, job_id, claim, tmp_path, tmp_path / "out.log", [])
    port = int(spec.env["MULEBOX_PORT_VITE"])
    assert spec.env["URL"] == f"http://127.0.0.1:{port}" and "MULEBOX_HOST_PORTS" not in spec.env
    assert LOW <= port <= HIGH and spec.env["MULEBOX_PORT_MY_API"] != str(port)
    assert f"port {port} is $MULEBOX_PORT_VITE" in notes
    assert port in machine.ports._held[job_id]
    machine.ports.release(job_id)
    assert job_id not in machine.ports._held


def test_a_port_name_the_client_should_have_refused_is_refused_here(machine, tmp_path):
    with pytest.raises(jobspec.JobSpecError, match="port api_8000"):
        build(machine, tmp_path, env={"MULEBOX_HOST_PORTS": "api_8000"})


def _pnpm(machine, tmp_path, **claim):
    body = {**claim_body(["true"]), "needs": ["cache-pnpm"], "env": {}, **claim}
    spec, _ = runspec.build(machine, new_id("job"), body, tmp_path, tmp_path / "out.log", [])
    return spec.env


def test_settled_packages_turn_off_pnpm_s_check(machine, tmp_path):
    env = _pnpm(machine, tmp_path, deps_settled=True)
    assert all(env[name] == "false" for name in runspec.PNPM_NO_CHECK)


def test_with_nothing_to_settle_them_pnpm_keeps_its_check(machine, tmp_path):
    assert not set(runspec.PNPM_NO_CHECK) & set(_pnpm(machine, tmp_path))


def test_a_project_without_pnpm_gets_nothing(machine, tmp_path):
    env = _pnpm(machine, tmp_path, deps_settled=True, needs=[])
    assert not set(runspec.PNPM_NO_CHECK) & set(env)


def test_the_fresh_list_is_the_workers_and_never_reaches_the_job(machine, tmp_path):
    spec, _ = build(machine, tmp_path, env={fresh_paths.KEY: ".next/types"})
    assert fresh_paths.KEY not in spec.env


def test_the_machines_job_path_comes_after_toolchains_and_before_the_services(paths, tmp_path,
                                                                              monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    home = runspec.Machine("build-1", paths, None, PortPool(), job_path=("/home/alice/.cargo/bin",))
    claim = {**claim_body(["true"]), "needs": [], "env": {}}
    spec, _ = runspec.build(home, new_id("job"), claim, tmp_path, tmp_path / "out.log",
                            [tmp_path / "node" / "bin"])
    assert spec.env["PATH"] == f"{tmp_path}/node/bin:/home/alice/.cargo/bin:/usr/bin:/bin"


def test_with_no_job_path_a_job_has_the_services_path(machine, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    spec, _ = build(machine, tmp_path)
    assert spec.env["PATH"] == "/usr/bin:/bin"
