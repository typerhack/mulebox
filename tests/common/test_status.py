from mulebox.common import status, view_marks


def job(state, **extra):
    return {"job_id": "j", "state": state, **extra}


def test_sections_cover_every_state():
    assert status.section_of(job("starting")) == "running"
    assert status.section_of(job("cleaning")) == "running"
    assert status.section_of(job("uploading")) == "queued"
    assert status.section_of(job("finished")) == "recent"
    assert status.section_of(job("nonsense")) is None


def test_shown_state_is_the_outcome_when_finished():
    assert status.shown_state(job("finished", outcome="timed_out")) == "timed_out"
    assert status.shown_state(job("running", outcome=None)) == "running"


def test_finished_runner_slot_shows_released_but_keeps_abnormal_outcomes():
    assert status.shown_state(job("finished", outcome="passed", kind="runner")) == "released"
    assert status.shown_state(job("finished", outcome="failed", kind="runner")) == "released"
    assert status.shown_state(job("finished", outcome="interrupted", kind="runner")) == "interrupted"
    assert status.shown_state(job("finished", outcome="failed", kind="runner", ci_result={})) == "released"


def test_a_runner_slot_whose_hook_read_the_github_result_shows_it():
    for outcome in ("passed", "failed", "cancelled"):
        found = job("finished", outcome=outcome, kind="runner", ci_result={"outcome": outcome})
        assert status.shown_state(found) == outcome


def test_elapsed_by_state():
    assert status.elapsed_s(job("queued", created_at=90.0), 100.0) == 10.0
    assert status.elapsed_s(job("running", created_at=50.0, started_at=90.0), 100.0) == 10.0
    assert status.elapsed_s(job("finished", duration_s=7.0), 100.0) == 7.0
    assert status.elapsed_s(job("finished", started_at=1.0, finished_at=4.0), 100.0) == 3.0
    assert status.elapsed_s(job("finished"), 100.0) is None


def test_malformed_fields_never_raise():
    bad = job("running", created_at="soon", started_at=True, position="x")
    assert status.elapsed_s(bad, 100.0) is None
    assert status.row(bad, 100.0)["section"] == "running"


def test_sections_are_ordered():
    jobs = [job("queued", job_id="q2", position=2), job("queued", job_id="q1", position=1),
            job("finished", job_id="old", finished_at=1.0),
            job("finished", job_id="new", finished_at=2.0)]
    parts = dict(status.sections(jobs))
    assert [j["job_id"] for j in parts["queued"]] == ["q1", "q2"]
    assert [j["job_id"] for j in parts["recent"]] == ["new", "old"]


def test_fingerprint_ignores_the_passing_of_time():
    first = job("running", started_at=1.0)
    assert view_marks.fingerprint([first]) == view_marks.fingerprint([dict(first)])
    assert view_marks.fingerprint([first]) != view_marks.fingerprint([job("cleaning", started_at=1.0)])


def test_fingerprint_sees_where_a_waiting_job_may_go_change():
    waiting = job("queued", position=1, can_run_on=["build-1"])
    assert view_marks.fingerprint([waiting]) != view_marks.fingerprint([{**waiting, "can_run_on": []}])
    assert view_marks.fingerprint([waiting]) != view_marks.fingerprint(
        [{**waiting, "waiting_for": "no node for this job is online"}])
    assert view_marks.fingerprint([waiting]) == view_marks.fingerprint([{**waiting, "elapsed_s": 5.0}])


def test_fingerprint_sees_a_new_reason_for_a_place_and_a_move():
    waiting = job("queued", position=2, place_reason="project example-app -1; then by arrival")
    aged = {**waiting, "place_reason": "project example-app -1; waited 30m or more +1; then by "
                                       "arrival", "order": {"level": 0}}
    assert view_marks.fingerprint([waiting]) != view_marks.fingerprint([aged])
    assert view_marks.fingerprint([waiting]) != view_marks.fingerprint([{**waiting, "moved": "front"}])
    assert view_marks.fingerprint([waiting]) == view_marks.fingerprint([{**waiting, "order": {"x": 1}}])


def test_an_upgrades_step_ending_or_failing_redraws_its_card():
    from mulebox.common.view_marks import fingerprint
    base = {"job_id": "u", "state": "running", "kind": "upgrade"}
    open_ = {**base, "upgrade_steps": [{"stage": "trial", "finished_at": None, "exit_code": None}]}
    ended = {**base, "upgrade_steps": [{"stage": "trial", "finished_at": 5.0, "exit_code": 0}]}
    failed = {**base, "upgrade_steps": [{"stage": "trial", "finished_at": 5.0, "exit_code": 1}]}
    marks = {fingerprint([job]) for job in (base, open_, ended, failed)}
    assert len(marks) == 4


def test_a_transfer_through_the_relay_redraws_in_steps_and_counts_its_quiet():
    from mulebox.common.view_marks import fingerprint, transfer_mark

    row = {"kind": "delta", "state": "moving", "bytes": 786_000, "total": 2_000_000,
           "resumes": 0, "quiet_s": 1.0}
    assert transfer_mark(row) == ("delta", "moving", 19, 0, None)
    assert transfer_mark({**row, "bytes": 790_000}) == transfer_mark(row)  # under a step
    assert transfer_mark({**row, "bytes": 830_000}) != transfer_mark(row)
    assert transfer_mark({**row, "quiet_s": 29}) == transfer_mark(row)
    assert transfer_mark({**row, "quiet_s": 34})[-1] == 2
    assert transfer_mark({**row, "quiet_s": 46})[-1] == 3
    assert transfer_mark({**row, "state": "dropped", "quiet_s": 5})[-1] == 0
    assert transfer_mark(None) is None
    job = {"job_id": "job-1", "state": "uploading"}
    assert fingerprint([job]) != fingerprint([{**job, "transfer": row}])
    assert fingerprint([job]) != fingerprint([{**job, "via_relay": "alice-laptop"}])


def test_a_card_hears_each_new_line_of_a_job_that_uses_no_cpu():
    def mark(line, at, progress=None):
        doing = {"stage": "command", "cpu_pct": 0.0, "last_line": line, "output_at": at,
                 "progress": progress}
        return view_marks.fingerprint([{**job("running", started_at=1.0), "doing": doing}])

    first = mark("guard 11 checked", 100.0)
    assert first == mark("guard 11 checked", 101.0)  # the same line, its age ticks in the viewer
    assert first != mark("guard 12 checked", 101.0)
    assert first != mark("guard 11 checked", 110.0)  # printed again: fresh, not an old line
    # A percentage hides the Output row, so its lines redraw nothing.
    pct = {"source": "counter", "pct": 40}
    assert mark("a", 100.0, pct) == mark("b", 110.0, pct)
