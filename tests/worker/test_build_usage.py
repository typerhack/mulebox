"""What Docker's builds use counts for the job that has one running (worker/build_usage.py)."""

from mulebox.common.usage import whole
from mulebox.worker.build_usage import BuildUsage
from mulebox.worker.job_meter import JobMeter
from mulebox.worker.unseen_work import BUILD

from .test_unseen_work import Machine

STEP, API = "system.slice:docker:abc", "docker-1f.scope"


class Slice:
    """`system.slice` as files: what each part used, and the total, which keeps the ended."""

    def __init__(self, root):
        self.root, self.top = root, root / "system.slice"
        self.total = 0.0
        self.use("docker.service", 100.0), self.use("ssh.service", 7.0), self.use(API, 50.0)

    def use(self, name, seconds, memory=0):
        group = self.top / name
        group.mkdir(parents=True, exist_ok=True)
        stat = group / "cpu.stat"
        before = int(stat.read_text().split()[1]) if stat.exists() else 0
        stat.write_text(f"usage_usec {before + int(seconds * 1e6)}\n")
        (group / "memory.current").write_text(str(memory))
        if not (group / "cgroup.procs").exists():
            (group / "cgroup.procs").write_text("")
        self.total += seconds
        (self.top / "cpu.stat").write_text(f"usage_usec {int(self.total * 1e6)}\n")

    def end(self, name):
        for file in (self.top / name).iterdir():
            file.unlink()
        (self.top / name).rmdir()


def test_a_build_is_its_steps_and_dockers_own_work_not_the_other_services(tmp_path):
    machine = Slice(tmp_path)
    builds = BuildUsage(tmp_path, tmp_path / "proc")
    assert builds.look(False) and builds.look(True) and builds.cpu_s == 0.0
    machine.use(STEP, 4.0, memory=300), machine.use("containerd.service", 1.0)
    machine.use("ssh.service", 9.0), machine.use(API, 20.0)
    assert builds.look(True) and round(builds.cpu_s, 3) == 5.0 and builds.memory == 300
    machine.use(STEP, 2.0), machine.end(STEP)  # a step that ended still counts
    machine.use("docker.service", 0.5)
    assert builds.look(False) and round(builds.cpu_s, 3) == 7.5 and builds.memory == 0
    machine.use("docker.service", 30.0)  # after the build: not the job's
    assert builds.look(False) and builds.look(True) and round(builds.cpu_s, 3) == 7.5


def test_a_builder_in_a_container_is_a_build(tmp_path):
    machine = Slice(tmp_path)
    (tmp_path / "proc" / "8").mkdir(parents=True)
    (tmp_path / "proc" / "8" / "comm").write_text("buildkitd\n")
    machine.use("docker-9b.scope", 1.0)
    (tmp_path / "system.slice" / "docker-9b.scope" / "cgroup.procs").write_text("8\n")
    builds = BuildUsage(tmp_path, tmp_path / "proc")
    builds.look(True)
    machine.use("docker-9b.scope", 3.0)
    builds.look(True)
    assert round(builds.cpu_s, 3) == 3.0


def test_a_builder_whose_program_starts_after_its_container_is_found(tmp_path):
    machine = Slice(tmp_path)
    builds = BuildUsage(tmp_path, tmp_path / "proc")
    machine.use("docker-9b.scope", 1.0)
    builds.look(True)
    (tmp_path / "proc" / "8").mkdir(parents=True)
    (tmp_path / "proc" / "8" / "comm").write_text("buildkitd\n")
    (tmp_path / "system.slice" / "docker-9b.scope" / "cgroup.procs").write_text("7\n8\n")
    builds.look(True)
    machine.use("docker-9b.scope", 3.0)
    builds.look(True)
    assert builds.cpu_s >= 3.0


def test_a_service_unread_for_a_moment_takes_nothing_off(tmp_path):
    machine = Slice(tmp_path)
    builds = BuildUsage(tmp_path, tmp_path / "proc")
    stat = tmp_path / "system.slice" / "ssh.service" / "cpu.stat"
    said = stat.read_text()
    stat.unlink()
    builds.look(True)
    stat.write_text(said)
    machine.use(STEP, 4.0)
    builds.look(True)
    assert round(builds.cpu_s, 3) == 4.0


def test_with_the_cgroupfs_driver_it_cannot_be_told(tmp_path):
    Slice(tmp_path)
    (tmp_path / "docker").mkdir()
    assert BuildUsage(tmp_path, tmp_path / "proc").look(True) is False


def test_compose_up_builds_only_while_its_buildx_runs(tmp_path):
    slices, machine = Slice(tmp_path), Machine(tmp_path)
    watch = machine.watch(BuildUsage(tmp_path, machine.proc))
    machine.run(2, "docker compose up --build")
    machine.run(3, "/usr/libexec/docker/cli-plugins/docker-buildx bake")
    watch.look()
    slices.use(STEP, 4.0)
    machine.end(3)
    assert watch.look() == set() and round(watch.builds.cpu_s, 3) == 4.0
    slices.use("docker.service", 9.0)  # its containers run on: no build of the job
    watch.look()
    assert round(watch.builds.cpu_s, 3) == 4.0


def test_without_dockers_service_it_cannot_be_told(tmp_path):
    builds = BuildUsage(tmp_path, tmp_path / "proc")
    assert builds.look(False) is True and builds.look(True) is False and builds.cpu_s == 0.0


def test_a_job_with_a_measured_build_is_whole_and_busy(tmp_path):
    slices, machine = Slice(tmp_path), Machine(tmp_path)
    meter = JobMeter(lambda: {"unit": 1.0, "memory": 5.0},
                     watch=machine.watch(BuildUsage(tmp_path, machine.proc)))
    meter.update(0.0)
    machine.run(2, "docker build .")
    meter.update(0.5)
    slices.use(STEP, 20.0, memory=700)
    meter.update(10.0)
    found = meter.peaks.as_dict()
    assert whole(found) and found["cpu_s"] == 20.0 and found["peak_cores"] == 2.0
    assert found["peak_memory"] == 705 and meter.busy_at == 10.0
    assert meter.moved["service"] == "docker build"


def test_a_build_compose_starts_is_the_systems_dockers(tmp_path):
    slices, machine = Slice(tmp_path), Machine(tmp_path)
    watch = machine.watch(BuildUsage(tmp_path, machine.proc))
    machine.run(2, "/usr/libexec/docker/cli-plugins/docker-buildx bake --file - --progress rawjson")
    (machine.proc / "2" / "environ").write_bytes(
        b"DOCKER_CONTEXT=default\0DOCKER_HOST=unix:///var/run/docker.sock\0")
    watch.look()
    slices.use(STEP, 4.0)
    assert watch.look() == set() and round(watch.builds.cpu_s, 3) == 4.0


def test_a_build_sent_to_another_docker_stays_unseen(tmp_path):
    Slice(tmp_path)
    for pid, line, said in ((2, "docker --context far build .", ""),
                            (3, "docker build .", "DOCKER_HOST=unix:///run/user/1000/docker.sock")):
        place = tmp_path / str(pid)
        place.mkdir()
        machine = Machine(place)
        watch = machine.watch(BuildUsage(tmp_path, machine.proc))
        machine.run(pid, line)
        (machine.proc / str(pid) / "environ").write_bytes(said.encode() + b"\0")
        assert watch.look() == {BUILD}
