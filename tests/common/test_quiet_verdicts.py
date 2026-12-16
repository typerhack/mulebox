"""A quiet job that is working says so (common/quiet_verdicts.py through common/stuck.py, M33.13):
only with evidence, never a bare "Working", and "Looks stuck" follows the stage's usual quiet."""

from mulebox.common import quiet_verdicts, stuck

JOB = {"kind": "job", "state": "running", "paused": 0, "cancel_requested": 0}
LIMIT = 120.0
NOW = 1000.0
USUAL = {"runs": 5, "gaps": {"command": {"max_s": 150.0, "runs": 5}}}


def report(**fields):
    return {"at": NOW, "idle_s": 5.0, "compute_idle_s": 5.0, "io_kib_s": 0.0,
            "output_idle_s": 70.0, "last_line": "webpack compiling", "download": None,
            "moved": None, **fields}


def look(job=JOB, typical=None, progress=None, stage="command", **fields):
    return stuck.verdict(job, report(**fields), stage, LIMIT, NOW, typical, progress)


def test_quiet_with_its_own_data_moving_is_still_working_with_the_figure():
    seen = look(moved={"signal": "io", "kib_s": 3027.3, "ago_s": 4.0})
    assert seen["verdict"] == "quiet_working"
    assert seen["figure"] == "reading and writing 3.1 MB/s"
    assert seen["text"] == ("Quiet, still working: no output for 1m 10s, and reading and "
                            "writing 3.1 MB/s.")
    assert seen["since"] == NOW - 70.0


def test_each_signal_has_its_words():
    words = quiet_verdicts.mover_text
    assert words({"signal": "cpu", "cores": 0.31}) == "using 0.3 cores"
    assert words({"signal": "cpu", "cores": 0.02}) == "using a little CPU"
    assert words({"signal": "service", "service": "db", "cores": 0.4}) == "its db service is busy"
    assert words({"signal": "service", "service": None}) == "its services are busy"
    assert words({"signal": "traffic", "service": "cache", "kib_s": 40}) == \
        "its cache service is moving data"
    assert words({"signal": "machine"}) is None and words("io") is None


def test_evidence_expires_after_a_few_missed_samples():
    assert look(moved={"signal": "cpu", "cores": 0.3, "ago_s": 31.0})["verdict"] == "working"
    old = report(at=NOW - 20.0, moved={"signal": "cpu", "cores": 0.3, "ago_s": 15.0})
    assert stuck.verdict(JOB, old, "command", LIMIT, NOW)["verdict"] == "working"


def test_quiet_within_the_stages_usual_quiet_is_as_usual():
    seen = look(typical=USUAL)
    assert seen["verdict"] == "quiet_usual" and seen["usual_gap_s"] == 150.0
    assert seen["text"] == ("Quiet, as usual: no output for 1m 10s; up to 2m 30s between lines "
                            "is usual in stage command, from its last 5 passed runs.")


def test_history_of_fewer_than_three_runs_or_another_stage_says_nothing():
    few = {"gaps": {"command": {"max_s": 150.0, "runs": 2}}}
    assert look(typical=few)["verdict"] == "working"
    assert look(typical=USUAL, stage="setup")["verdict"] == "working"


def test_past_the_usual_quiet_with_no_evidence_is_nothing():
    assert look(typical=USUAL, output_idle_s=160.0)["verdict"] == "working"


def test_nothing_while_output_is_fresh_or_a_download_or_progress_bar_shows():
    moving = {"signal": "io", "kib_s": 900.0, "ago_s": 2.0}
    assert look(output_idle_s=12.0, moved=moving)["verdict"] == "working"
    download = {"what": "tool", "rate_bytes_s": 900_000.0, "waiting_on_network": True}
    assert look(moved=moving, download=download)["verdict"] == "working"
    bar = {"pct": 40, "source": "stages"}
    assert look(moved=moving, progress=bar)["verdict"] == "working"
    count = {"pct": None, "source": "count", "done": 120}
    assert look(moved=moving, progress=count)["verdict"] == "quiet_working"


def test_nothing_for_a_paused_or_cancelling_job_or_a_github_run():
    moving = {"signal": "io", "kib_s": 900.0, "ago_s": 2.0}
    for job in ({**JOB, "paused": 1}, {**JOB, "cancel_requested": 1}, {**JOB, "kind": "runner"}):
        assert look(job=job, moved=moving) is None


def test_another_verdict_comes_first():
    moving = {"signal": "cpu", "cores": 0.3, "ago_s": 1.0}
    seen = look(typical=USUAL, idle_s=400.0, compute_idle_s=400.0, output_idle_s=400.0,
                moved=moving)
    assert seen["verdict"] == "stuck"


def test_looks_stuck_follows_the_stages_usual_quiet():
    quiet = {"idle_s": 200.0, "compute_idle_s": 200.0, "output_idle_s": 200.0}
    assert look(**quiet)["verdict"] == "stuck"  # the node's 2 minutes, with no history
    seen = look(typical=USUAL, **quiet)
    assert seen["verdict"] == "working" and seen["limit_s"] == 300.0
    late = {"idle_s": 320.0, "compute_idle_s": 320.0, "output_idle_s": 320.0}
    assert look(typical=USUAL, **late)["verdict"] == "stuck"


def test_history_never_lowers_the_limit():
    short = {"gaps": {"command": {"max_s": 10.0, "runs": 4}}}
    assert quiet_verdicts.stuck_limit(LIMIT, quiet_verdicts.usual_gap(short, "command")) == LIMIT
    assert quiet_verdicts.stuck_limit(LIMIT, None) == LIMIT


def test_each_calm_verdict_says_when_its_evidence_ends():
    seen = look(moved={"signal": "cpu", "cores": 0.3, "ago_s": 4.0})
    assert seen["holds_until"] == NOW - 4.0 + quiet_verdicts.EVIDENCE_S
    assert look(typical=USUAL)["holds_until"] == NOW - 70.0 + 150.0
