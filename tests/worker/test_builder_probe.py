"""Walled builds proven before they are offered (worker/builder_probe.py; M27.8)."""

from mulebox.common import isolation
from mulebox.worker import builder_probe
from mulebox.worker.builder_probe import Result, Watch


def test_no_rule_on_a_restricting_kernel_tries_nothing(monkeypatch):
    calls = []
    monkeypatch.setattr(builder_probe.apparmor_rule, "installed", lambda: False)
    found = builder_probe.probe(lambda argv, t: calls.append(argv) or (0, ""), restricted=True)
    assert not found.ok and "rule" in found.why and calls == []


def test_a_run_line_that_prints_passes_and_the_builder_goes(monkeypatch):
    calls = []

    def run(argv, timeout_s):
        calls.append(list(argv))
        return 0, builder_probe.MARK if argv[:2] == ["docker", "exec"] and "sh" in argv else ""

    found = builder_probe.probe(run, restricted=False)
    assert found.ok
    assert calls[-1] == ["docker", "rm", "--force", "--volumes", builder_probe.NAME]
    started = next(c for c in calls if c[:2] == ["docker", "run"])
    assert started[started.index("--network") + 1] == "none"


def test_a_sandbox_that_does_not_start_fails_with_its_error():
    def run(argv, timeout_s):
        if "sh" in argv:
            return 1, "runc run failed: operation not permitted\nerror: failed to solve"
        return 0, ""

    found = builder_probe.probe(run, restricted=False)
    assert not found.ok and "failed to solve" in found.why


def test_offered_only_when_enabled_walled_and_passed():
    offers = [isolation.WALLED_COMPOSE]
    assert Watch(lambda: Result(True, "ok")).offered(offers) == []  # not enabled: tests, tools
    watch = Watch(lambda: Result(True, "ok"), enabled=True)
    assert watch.offered([]) == []
    watch.offered(offers, now=0.0)
    watch._task.wait(5)
    assert watch.offered(offers, now=1.0) == [isolation.WALLED_BUILD]
    failing = Watch(lambda: Result(False, "no"), enabled=True)
    failing.offered(offers, now=0.0)
    failing._task.wait(5)
    assert failing.offered(offers, now=1.0) == []
