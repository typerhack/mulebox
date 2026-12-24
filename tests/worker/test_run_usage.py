"""What a job's plain `docker run` containers use counts for it (worker/run_usage.py)."""

import pytest

from mulebox.common.usage import whole
from mulebox.worker.build_usage import BuildUsage
from mulebox.worker.job_meter import JobMeter
from mulebox.worker.own_containers import Seen
from mulebox.worker.run_usage import BRIEF, LOOKS, MISSES, RunUsage, same_image
from mulebox.worker.unseen_work import RUN, Watch, run_image

from .test_build_usage import Slice
from .test_unseen_work import Machine

MINE, OTHER = "docker-aa.scope", "docker-bb.scope"


class Node:
    def __init__(self, root, folder=None):
        self.slice, self.said = Slice(root), []
        self.runs = RunUsage(lambda: self.said, lambda: folder, root)
        self.runs.look({})

    def start(self, id, image, seconds=0.0, memory=0, **labels):
        self.slice.use(f"docker-{id}.scope", seconds, memory)
        self.said.append(Seen(id, image=image, **labels))


@pytest.fixture
def node(tmp_path):
    return Node(tmp_path)


def test_a_detached_container_counts_from_its_start_to_its_end(node):
    assert node.runs.look({"1": "redis:7"})
    node.start("aa", "redis:7", 2.0, memory=300)
    assert node.runs.look({}) and node.runs.cpu_s == 2.0 and node.runs.memory == 300
    node.slice.use(MINE, 5.0, 300)
    assert node.runs.look({}) and node.runs.cpu_s == 7.0
    node.slice.end(MINE)
    assert node.runs.look({}) and node.runs.cpu_s == 7.0 and node.runs.memory == 0


def test_one_that_came_up_before_its_client_was_first_seen_counts(node):
    node.start("aa", "redis:7", 1.0)
    assert node.runs.look({"1": "redis"}) is True and node.runs.cpu_s == 0.0  # redis:latest
    node = Node(node.slice.root / "again")
    node.start("aa", "redis:7", 1.0)
    assert node.runs.look({"1": "redis:7"}) and node.runs.cpu_s == 1.0


def test_others_containers_are_not_the_jobs(node):
    node.runs.look({"1": "redis:7"})
    node.start("bb", "node:22", 9.0), node.start("cc", "redis:7", 9.0, job="01A")
    node.start("dd", "redis:7", 9.0, project="shop", composed=True), node.start("aa", "redis:7", 1.0)
    assert node.runs.look({}) and node.runs.cpu_s == 1.0
    node.start("ee", "redis:7", 9.0)  # after the client: someone else's
    assert node.runs.look({}) and node.runs.cpu_s == 1.0


def test_one_mounting_the_jobs_folder_is_counted_by_its_mount(tmp_path):
    node = Node(tmp_path, tmp_path / "tree")
    node.runs.look({"1": "redis:7"})
    node.start("bb", "redis:7", 9.0, sources=(str(tmp_path / "tree" / "api"),))
    node.start("aa", "redis:7", 1.0)
    assert node.runs.look({}) and node.runs.cpu_s == 1.0


def test_an_image_compose_built_gives_a_plain_run_its_project_and_it_still_counts(node):
    node.runs.look({"1": "example-app:latest"})
    node.start("aa", "example-app:latest", 3.0, project="shop", service="api")
    assert node.runs.look({}) and node.runs.cpu_s == 3.0


def test_it_waits_for_dockers_answer_and_counts_one_gone_before_it(node):
    node.runs.look({"1": "redis:7"})
    node.slice.use(MINE, 3.0), node.slice.use(OTHER, 4.0)
    assert node.runs.look({}) and node.runs.cpu_s == 0.0
    node.said = [Seen("bb", image="redis:7")]
    node.slice.end(MINE)
    assert node.runs.look({}) and node.runs.cpu_s == 7.0  # its last reading before it ended


def test_a_restarted_container_counts_anew(node):
    node.runs.look({"1": "redis:7"})
    node.start("aa", "redis:7", 5.0)
    node.runs.look({})
    node.slice.end(MINE), node.slice.use(MINE, 2.0)
    assert node.runs.look({}) and node.runs.cpu_s == 7.0


def test_a_client_whose_container_is_not_among_the_new_ones_is_said(node):
    node.runs.look({"1": "redis:7"})
    node.start("bb", "node:22", 9.0)
    assert node.runs.look({}) is False


def test_a_few_containers_too_short_to_see_are_let_go(node):
    for pid in range(MISSES):
        node.runs.look({str(pid): "alpine:3"})
        assert node.runs.look({}) is True
    node.runs.look({"99": "alpine:3"})
    assert node.runs.look({}) is False


def test_a_long_client_with_no_container_seen_is_said(node):
    for _ in range(BRIEF + 1):
        assert node.runs.look({"1": "alpine:3"})
    assert node.runs.look({}) is False


def test_one_found_long_after_it_became_docker_counts(node):
    node.start("aa", "redis:7", 1.0)
    for _ in range(LOOKS - 1):
        node.runs.look({})
    assert node.runs.look({"1": "redis:7"}) and node.runs.cpu_s == 1.0


def test_one_whose_cpu_cannot_be_read_is_said(node):
    node.runs.look({"1": "redis:7"})
    node.start("aa", "redis:7", 1.0)
    assert node.runs.look({}) is True
    (node.slice.top / MINE / "cpu.stat").unlink()
    assert node.runs.look({}) is False


def test_a_jobs_very_first_command_is_measured(tmp_path):
    machine, said = Slice(tmp_path), [Seen("aa", image="redis:7")]
    runs = RunUsage(lambda: said, root=tmp_path, fresh=True)  # made before the job starts
    machine.use(MINE, 2.0)
    assert runs.look({"1": "redis:7"}) and runs.cpu_s == 2.0


def test_a_containers_own_host_option_is_not_dockers(tmp_path):
    node, machine = Node(tmp_path), Machine(tmp_path)
    watch = Watch(lambda: [machine.group], proc=machine.proc, runs=node.runs,
                  builds=BuildUsage(tmp_path, machine.proc))
    machine.run(2, "docker run redis:7 serve --host 0.0.0.0")
    assert watch.look() == set()
    machine.run(3, "docker --host tcp://far run redis:7")
    assert watch.look() == {RUN}


def test_where_docker_cannot_be_read_or_the_start_was_missed_it_is_said(tmp_path):
    runs = RunUsage(lambda: [], root=tmp_path)
    assert runs.look({}) is True and runs.look({"1": "redis:7"}) is False
    Slice(tmp_path)
    late = RunUsage(lambda: [], root=tmp_path)
    assert late.look({"1": "redis:7"}) is False


@pytest.mark.parametrize("line, image", [
    ("docker run -d --name x redis:7 --port 1", "redis:7"), ("docker run --rm -- node:22", "node:22"),
    ("docker container run -e A=1 node", "node"), ("docker create redis:7", None),
    ("docker run --cgroup-parent=a.slice redis:7", None), ("docker run", None)])
def test_the_image_a_command_names(line, image):
    assert run_image(line.split()) == image


def test_an_image_is_compared_by_its_full_name():
    assert same_image("docker.io/library/redis", "redis:latest")
    assert same_image("host:5000/app", "host:5000/app:latest")
    assert same_image("redis:7", "sha256:abc") and not same_image("redis:7", "redis:8")


def test_a_job_with_a_measured_run_is_whole_and_busy(tmp_path):
    node, machine = Node(tmp_path), Machine(tmp_path)
    watch = Watch(lambda: [machine.group], proc=machine.proc, runs=node.runs,
                  builds=BuildUsage(tmp_path, machine.proc))
    meter = JobMeter(lambda: {"unit": 1.0, "memory": 5.0}, watch=watch)
    meter.update(0.0)
    machine.run(2, "docker run -d redis:7")
    meter.update(0.5)
    node.start("aa", "redis:7", 20.0, memory=700)
    machine.end(2)
    meter.update(10.0)
    found = meter.peaks.as_dict()
    assert whole(found) and found["cpu_s"] == 20.0 and found["peak_memory"] == 705
    assert meter.moved["service"] == RUN
