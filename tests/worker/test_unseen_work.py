"""Work Docker does for a job elsewhere: a build on every core read as a job that sleeps."""

import os
from pathlib import Path

import pytest

from mulebox.common.usage import Peaks, clean, whole
from mulebox.worker.build_usage import BuildUsage
from mulebox.worker.run_usage import RunUsage
from mulebox.worker.job_meter import JobMeter
from mulebox.worker.unseen_work import BUILD, RUN, Watch, unseen

TREE = Path("/data/projects/example-app/trees/main-1")
PLUGINS = "/usr/libexec/docker/cli-plugins"


@pytest.mark.parametrize("line", [
    "docker build -t app .", "docker --context home build .", "docker image build .",
    "docker buildx build --push .", "docker buildx --builder big bake",
    f"{PLUGINS}/docker-buildx buildx build -q .", f"{PLUGINS}/docker-buildx bake --file -",
    "docker compose -f a.yml build api", f"{PLUGINS}/docker-compose compose build -q",
    "docker compose up -d --build", "docker-compose build"])
def test_a_build_is_seen(line):
    assert unseen(line.split()) == BUILD


@pytest.mark.parametrize("line", [
    "", "bash build", "docker", "docker ps", "docker pull redis", "docker compose up -d",
    "docker compose exec -T api php artisan test --parallel", "docker compose run api build",
    "docker exec api build", f"{PLUGINS}/docker-buildx docker-cli-plugin-metadata",
    "docker run --label mulebox.job=01ABC node:22 true"])
def test_what_is_counted_or_is_no_work_is_not(line):
    assert unseen(line.split()) is None


def test_a_run_counts_only_when_it_mounts_the_jobs_folder():
    def kind(line):
        return unseen(line.split(), TREE / "api", TREE)

    assert kind("docker run --rm redis:7") == RUN
    assert kind("docker run -v cache:/cache redis:7") == RUN
    assert kind("docker run -v /srv/other:/app node:22") == RUN
    assert kind("docker run -v ../../main-10:/app node:22") == RUN
    assert kind(f"docker run -v {TREE}:/app node:22") is None
    assert kind("docker run -v .:/app node:22") is None
    assert kind("docker run --volume=..:/app node:22") is None
    assert kind(f"docker run --mount type=bind,src={TREE}/api,dst=/app node:22") is None


def test_what_follows_the_image_is_the_containers_own_command():
    def kind(line):
        return unseen(line.split(), TREE, TREE)

    assert kind("docker run --rm -e A=1 alpine echo -v .:/app") == RUN
    assert kind("docker run alpine sh mulebox.job=1 --label mulebox.job=1") == RUN
    assert kind("docker run -it --name x --network host -v .:/app node:22 npm test") is None
    assert kind("docker run -dit -v.:/app node:22") is None
    assert kind("docker run --rm -l mulebox.job=01A node:22") is None


class Machine:
    """A control group and the processes in it, as files."""

    def __init__(self, root):
        self.group, self.proc = root / "group", root / "proc"
        self.group.mkdir()
        self.running = {}

    def run(self, pid, line, group=None):
        folder = self.proc / str(pid)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "cmdline").write_bytes(b"".join(w.encode() + b"\0" for w in line.split()))
        if not (folder / "cwd").is_symlink():
            os.symlink("/", folder / "cwd")
        place = group or self.group
        place.mkdir(parents=True, exist_ok=True)
        self.running.setdefault(place, set()).add(str(pid))
        self._list()

    def end(self, pid):
        for pids in self.running.values():
            pids.discard(str(pid))
        self._list()

    def _list(self):
        for place, pids in self.running.items():
            (place / "cgroup.procs").write_text("\n".join(sorted(pids)))

    def watch(self, builds=None):
        """With no Docker service whose groups could be read, unless `builds` says otherwise."""
        return Watch(lambda: [self.group], proc=self.proc,
                     builds=builds or BuildUsage(self.proc / "none", self.proc),
                     runs=RunUsage(lambda: [], root=self.proc / "none"))


def test_what_was_seen_is_kept_after_it_ended(tmp_path):
    machine = Machine(tmp_path)
    watch = machine.watch()
    machine.run(1, "bash check.sh")
    assert watch.look() == set()
    machine.run(2, "docker build .")
    assert watch.look() == {BUILD}
    machine.end(2)
    assert watch.look() == {BUILD}


def test_a_new_process_that_becomes_docker_is_seen_and_a_known_one_is_left(tmp_path):
    machine = Machine(tmp_path)
    watch = machine.watch()
    machine.run(1, "bash check.sh")
    watch.look()
    machine.run(1, "docker build .")
    assert watch.look() == {BUILD}
    machine.run(2, "sleep 60")
    watch.look(), watch.look()
    machine.run(2, "docker run redis:7")
    assert watch.look() == {BUILD}  # not read every round
    for _ in range(8):
        watch.look()
    assert watch.kinds == {BUILD, RUN}  # a shell that ran `exec docker run` late


def test_the_groups_under_a_slot_are_looked_at_too(tmp_path):
    machine = Machine(tmp_path)
    machine.run(7, "docker run redis:7", group=machine.group / "a.slice" / "runner.service")
    assert machine.watch().look() == {RUN}


def test_a_group_that_is_not_there_is_nothing_seen(tmp_path):
    assert Watch(lambda: [None, tmp_path / "gone"], proc=tmp_path).look() == set()


def test_the_meter_looks_between_its_samples(tmp_path):
    machine = Machine(tmp_path)
    meter = JobMeter(lambda: {"unit": 1.0, "memory": 5.0}, watch=machine.watch())
    meter.update(0.0)
    assert meter.peaks.as_dict()["unseen"] == []
    machine.run(2, "docker build .")
    meter.update(0.5)
    machine.end(2)
    meter.update(10.0)
    assert meter.peaks.as_dict()["unseen"] == [BUILD]


def test_only_a_watched_run_with_nothing_seen_is_whole():
    peaks = Peaks()
    peaks.add(0.2, 5, "command", 2.0)
    assert "unseen" not in peaks.as_dict() and not whole(clean(peaks.as_dict()))
    peaks.unseen = set()
    assert whole(clean(peaks.as_dict()))
    peaks.unseen = {BUILD}
    assert clean(peaks.as_dict())["unseen"] == [BUILD] and not whole(peaks.as_dict())
    assert "unseen" not in clean({"samples": 1, "unseen": "all"})
    assert not whole(None) and not whole({})
