"""The containers a job starts itself: a real load test ran nine at 2 cores, its card read 0.1."""

from pathlib import Path

from mulebox.worker import cgroups, job_meter
from mulebox.worker.docker import DockerError, DockerMissing
from mulebox.worker.own_containers import ContainerList, parse, started_in

TREE = Path("/data/projects/example-app/trees/main-1")


def line(cid, job="", project="", folder="", service="", mounts=""):
    return "\t".join((cid, job, project, str(folder), service, str(mounts))).strip()


class Daemon:
    def __init__(self, *lines, error=None):
        self.answer, self.error, self.calls = list(lines), error, []

    def lines(self, *args):
        self.calls.append(args)
        if self.error:
            raise self.error
        return self.answer


def ids(containers):
    containers.ids()
    containers._task.wait(5)
    found = containers.ids()
    containers._task.wait(5)
    return found


def found(*lines, folder=TREE):
    return [one.id for one in started_in([parse(one) for one in lines], folder)]


def test_a_stack_the_job_started_is_its_own_with_the_one_that_names_no_folder():
    assert found(line("api", project="load-1", folder=TREE / ".work/1", service="api"),
                 line("db", project="load-1", folder=TREE / ".work/1", service="db"),
                 line("k6", project="load-1")) == ["api", "db", "k6"]


def test_a_docker_run_that_mounts_the_folder_is_its_own():
    assert found(line("run", mounts=f"cache-volume,{TREE}/src")) == ["run"]
    assert found(line("cache", mounts="cache-volume")) == []


def test_what_came_from_elsewhere_is_not():
    assert found(line("owner", project="site", folder="/srv/site"),
                 line("branch", folder=f"{TREE}2"),  # a sibling whose name starts the same
                 line("above", mounts="/data/projects"),
                 line("up", folder=f"{TREE}/../other"),
                 line("made", job="job-2", folder=TREE)) == []


def test_a_shared_project_name_takes_no_stack_that_names_another_folder():
    assert found(line("api", project="app", folder=TREE),
                 line("owner", project="app", folder="/srv/app")) == ["api"]


def test_a_folder_reached_through_a_link_is_the_same(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    assert found(line("api", folder=(tmp_path / "real").resolve()), folder=tmp_path / "link") == ["api"]


def test_the_list_has_the_made_and_the_own_with_their_services():
    daemon = Daemon(line("made", job="job-1", service="db"), line("other", job="job-2"),
                    line("own", folder=TREE, service="api"))
    containers = ContainerList(daemon, "job-1", lambda: TREE)
    assert ids(containers) == ["made", "own"] and containers.names == {"made": "db", "own": "api"}
    assert ids(ContainerList(daemon, "job-1")) == ["made"]  # its folder is not made yet


def test_a_job_mulebox_made_none_for_is_measured_without_docker():
    for error in (DockerMissing("no docker"), DockerError("late")):
        assert ids(ContainerList(Daemon(error=error), "job-1", lambda: TREE, needed=False)) == []
        assert ContainerList(Daemon(error=error), "job-1", needed=False).now() == []
        assert ids(ContainerList(Daemon(error=error), "job-1")) is None


def test_a_late_answer_keeps_the_last_list():
    daemon = Daemon(line("own", folder=TREE))
    containers = ContainerList(daemon, "job-1", lambda: TREE, needed=False)
    assert ids(containers) == ["own"]
    daemon.error = DockerError("late")
    assert ids(containers) == ["own"]


def test_the_card_reads_the_cores_of_a_stack_the_command_started(tmp_path, monkeypatch):
    """The load test, on a job with no `compose:`: its script idles, its containers work."""
    slot = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
    group = cgroups.slot_group(slot, tmp_path)
    scope = tmp_path / "system.slice" / "docker-api.scope"
    for place, memory in ((group, 40), (scope, 900)):
        place.mkdir(parents=True)
        (place / "cpu.stat").write_text("usage_usec 0\n")
        (place / "memory.current").write_text(f"{memory}\n")
    monkeypatch.setattr(cgroups.slot_group, "__defaults__", (tmp_path,))
    monkeypatch.setattr(cgroups.slot_unit_group, "__defaults__", (tmp_path,))
    monkeypatch.setattr(cgroups.container_group, "__defaults__", (tmp_path, None))
    daemon = Daemon(line("api", project="load-1", folder=TREE / ".work", service="api"))
    listing = ContainerList(daemon, f"job-{slot}", lambda: TREE, needed=False)
    ids(listing)
    meter = job_meter.JobMeter(lambda: job_meter.read_job(f"job-{slot}", listing, slot),
                               lambda: listing.names)
    meter.update(0.0, "command")
    (scope / "cpu.stat").write_text(f"usage_usec {int(2 * job_meter.SAMPLE_S * 1e6)}\n")
    listing._task.wait(5)
    meter.update(job_meter.SAMPLE_S, "command")
    assert meter.cpu_pct == 200.0 and meter.memory == 940
    assert meter.outside == 1  # and a boost says it does not reach them
    assert meter.moved == {"signal": "service", "service": "api", "cores": 2.0}


def test_a_container_compose_made_is_told_from_one_that_only_has_its_project():
    whole = ("aa", "", "shop", "/srv/shop", "api", "", "shop-api:latest")
    assert parse("\t".join((*whole, "1"))).composed is True
    assert parse("\t".join((*whole, ""))).composed is False
    assert parse("\t".join(whole)).project == "shop"
