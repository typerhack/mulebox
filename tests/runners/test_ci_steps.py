"""A GitHub job's steps as rows, read from a runner's diary laid out as a real one is."""

import calendar

import pytest

from mulebox.common.protocol import Message, MessageType
from mulebox.runners.ci_steps import PlanCount, StepRows
from mulebox.runners.diary import line_time
from mulebox.runners.live_log import RunnerLog
from mulebox.worker.link import request as make

PLAN = "d20691f6-9c82-5b6a-b39b-8cea59a72f41"
# The job's message comes first, its `steps` the workflow's own: three here, with brackets and
# braces inside strings that must not count.
MESSAGE = f"""[2026-12-08 09:00:00Z INFO Worker] Job message:
 {{
  "plan": {{
    "planId": "{PLAN}",
    "planType": "free"
  }},
  "steps": [
    {{
      "type": "action",
      "reference": {{"name": "actions/checkout", "ref": "v4"}},
      "displayName": "Run actions/checkout"
    }},
    {{
      "type": "action",
      "inputs": {{"script": "echo '}} ] {{ [' \\"quoted\\""}},
      "displayName": "Run tests"
    }},
    {{
      "type": "action",
      "reference": {{"name": "actions/checkout", "ref": "v4"}},
      "displayName": "Run actions/checkout"
    }}
  ],
  "variables": {{"steps": []}}
 }}
"""


def at(text):
    return float(calendar.timegm(tuple(int(n) for n in text.replace("-", " ").replace(":", " ")
                                       .split()) + (0, 0, 0)))


def diary_lines():
    return [
        "[2026-12-08 09:00:01Z INFO StepsRunner] Processing step: DisplayName='Set up job'",
        "[2026-12-08 09:00:03Z INFO StepsRunner] No need for updating job result with current "
        "step result 'Succeeded'.",
        "[2026-12-08 09:00:03Z INFO StepsRunner] Processing step: "
        "DisplayName='Run actions/checkout'",
        "[2026-12-08 09:00:05Z INFO StepsRunner] No need for updating job result with current "
        "step result 'Succeeded'.",
        "[2026-12-08 09:00:05Z INFO StepsRunner] Processing step: DisplayName='Run tests'",
        "[2026-12-08 09:01:05Z INFO StepsRunner] No need for updating job result with current "
        "step result 'Succeeded'.",
        "[2026-12-08 09:01:05Z INFO StepsRunner] Processing step: "
        "DisplayName='Run actions/checkout'",
    ]


def test_the_job_message_gives_the_count_of_its_steps():
    count = PlanCount()
    for line in MESSAGE.splitlines():
        count.feed(line)
    assert count.total == 3


def test_a_message_with_no_steps_or_cut_short_leaves_the_count_unknown():
    count = PlanCount()
    for line in ('  "steps": [', "  ],"):
        count.feed(line)
    assert count.total is None
    cut = PlanCount()
    for line in MESSAGE.splitlines()[:12]:
        cut.feed(line)
    assert cut.total is None


def test_a_diary_line_has_its_own_time():
    assert line_time("[2026-12-08 09:00:01Z INFO x] y") == at("2026-12-08 09:00:01")
    assert line_time("no time here") is None


def test_the_runner_log_keeps_each_step_as_a_row_with_the_diarys_times(tmp_path):
    folder = tmp_path / "runner"
    (folder / "_diag" / "pages").mkdir(parents=True)
    (folder / "_diag" / "Worker_20261208-090000-utc.log").write_text(
        MESSAGE + "\n".join(diary_lines()) + "\n")
    log = RunnerLog("job-1", folder, make)
    log.poll(0)
    assert log.steps.total == 3
    rows = log.steps.due()
    assert [(r["seq"], r["stage"], r["result"]) for r in rows] == [
        (0, "Set up job", "passed"), (1, "Run actions/checkout", "passed"),
        (2, "Run tests", "passed"), (3, "Run actions/checkout", None)]
    assert rows[2]["started_at"] == at("2026-12-08 09:00:05")
    assert rows[2]["finished_at"] == at("2026-12-08 09:01:05")
    assert rows[3]["finished_at"] is None
    log.steps.sent(rows)
    assert log.steps.due() is None  # taken, and nothing new: nothing to send
    log.close()


def test_a_step_with_no_end_ends_where_the_next_begins_and_counters_belong_to_their_step():
    rows = StepRows()
    rows.start("Build", 100.0)
    rows.line("tests/test_a.py ....                [ 40%]")
    assert rows.progress.reading()["counter"]["done"] == 40
    rows.start("Test", 130.0)
    assert rows.progress.reading() is None
    found = rows.due()
    assert found[0]["finished_at"] == 130.0 and found[0]["result"] is None


def test_the_supervisor_sends_the_rows_and_stops_after_a_refusal(tmp_path):
    from mulebox.runners.supervise import Supervisor
    folder = tmp_path / "runners" / "runner-1"
    (folder / "_diag" / "pages").mkdir(parents=True)
    (folder / "_diag" / "Worker_20261208-090000-utc.log").write_text(
        MESSAGE + "\n".join(diary_lines()[:3]) + "\n")
    sent = []

    def send(msg):
        sent.append(msg)
        if msg.type is MessageType.STEPS:
            return Message(MessageType.ERROR, msg.request_id,
                           {"code": "bad_request", "message": "a runner reservation"})
        return Message(MessageType.STATUS_OK, msg.request_id, {"job_id": "job-1", "state": "running"})

    supervisor = Supervisor("build-1", tmp_path / "runners", alive=lambda folder: True)
    supervisor.logs["job-1"] = (RunnerLog("job-1", folder, make), 0.0)
    supervisor._follow(1.0, send)
    steps = [m for m in sent if m.type is MessageType.STEPS]
    assert [r["stage"] for r in steps[0].body["steps"]] == ["Set up job", "Run actions/checkout"]
    with open(folder / "_diag" / "Worker_20261208-090000-utc.log", "a") as fh:
        fh.write("\n".join(diary_lines()[3:]) + "\n")
    supervisor._follow(5.0, send)  # an older coordinator refused them: not sent again
    assert len([m for m in sent if m.type is MessageType.STEPS]) == 1


def test_an_escaped_quote_in_a_script_does_not_end_its_string():
    count = PlanCount()
    for line in ['  "steps": [', '    {"inputs": {"script": "echo \\"}\\""}},',
                 '    {"inputs": {"script": "echo \\"}\\""}}', "  ],"]:
        count.feed(line)
    assert count.total == 2


def test_rows_stay_due_until_their_send_was_answered():
    rows = StepRows()
    rows.start("Build", 100.0)
    first = rows.due()
    assert first is not None
    assert rows.due() == first  # the send failed: not acknowledged, still due
    rows.sent(first)
    assert rows.due() is None


def test_the_supervisor_sends_the_rows_again_after_a_lost_link(tmp_path):
    from mulebox.worker.link import LinkError
    from mulebox.runners.supervise import Supervisor
    folder = tmp_path / "runners" / "runner-1"
    (folder / "_diag" / "pages").mkdir(parents=True)
    (folder / "_diag" / "Worker_20261208-090000-utc.log").write_text(
        MESSAGE + "\n".join(diary_lines()[:3]) + "\n")
    sent, down = [], [True]

    def send(msg):
        if msg.type is MessageType.STEPS and down[0]:
            raise LinkError("link lost")
        sent.append(msg)
        return Message(MessageType.STATUS_OK, msg.request_id, {"job_id": "job-1", "state": "running"})

    supervisor = Supervisor("build-1", tmp_path / "runners", alive=lambda folder: True)
    supervisor.logs["job-1"] = (RunnerLog("job-1", folder, make), 0.0)
    try:
        supervisor._follow(1.0, send)
    except LinkError:
        pass
    down[0] = False
    supervisor._follow(5.0, send)
    assert [m for m in sent if m.type is MessageType.STEPS]


def test_an_earlier_steps_page_does_not_feed_a_later_step_of_the_same_name(tmp_path):
    folder = tmp_path / "runner"
    pages = folder / "_diag" / "pages"
    pages.mkdir(parents=True)
    old, new = "1d474f7c-0a18-43e9-9ad8-57d8d0598a92", "2d474f7c-0a18-43e9-9ad8-57d8d0598a92"
    diary = folder / "_diag" / "Worker_20261208-090000-utc.log"
    diary.write_text(
        f'    "planId": "{PLAN}",\n'
        "[2026-12-08 09:00:01Z INFO StepsRunner] Processing step: DisplayName='Tests'\n"
        f"[x INFO JobServerQueue] web console lines for record '{old}'\n"
        "[2026-12-08 09:00:09Z INFO StepsRunner] No need for updating job result with current "
        "step result 'Succeeded'.\n"
        "[2026-12-08 09:00:09Z INFO StepsRunner] Processing step: DisplayName='Tests'\n"
        f"[x INFO JobServerQueue] web console lines for record '{new}'\n")
    log = RunnerLog("job-1", folder, make)
    log.poll(0)
    (pages / f"{PLAN}_{old}_1.log").write_text(
        "2026-12-08T09:00:08Z tests/test_a.py ....        [100%]\n")
    log.poll(0)
    assert log.steps.progress.reading() is None
    (pages / f"{PLAN}_{new}_1.log").write_text(
        "2026-12-08T09:00:10Z tests/test_b.py ..          [ 20%]\n")
    log.poll(0)
    assert log.steps.progress.reading()["counter"]["done"] == 20
    log.close()


def test_a_long_condition_keeps_its_start_and_its_end():
    """M34.8: the term that reads the answer is often last; a long `if:` keeps it."""
    from mulebox.runners.ci_steps import MAX_CONDITION, cut_condition
    long = "success() && " + " && ".join(f"env.X{n} != 'a'" for n in range(400)) + \
        " && steps.ask.outputs.passed != 'true'"
    cut = cut_condition(long)
    assert len(cut) <= MAX_CONDITION
    assert cut.startswith("success() && ") and cut.endswith("steps.ask.outputs.passed != 'true'")
    assert cut_condition("a  &&\n b") == "a && b"


def script(name, text, guid="g"):
    return {"contextName": name, "id": guid, "inputs": {"map": [{"key": "script", "value": {"lit": text}}]}}


def test_the_message_names_the_steps_that_ask_the_node_by_a_command_never_a_comment():
    from mulebox.runners.ci_plan import asking_ids, step_ids
    steps = [script("ask", "set -e\nmulebox passed check", "g1"), script("tests", "pytest -q  # not mulebox passed", "g2"),
             script("note", "# mulebox passed check\necho hi"), script("echo", "echo 'mulebox passedcheck'"),
             script("sub", "out=$(mulebox passed check --json)"),
             {"contextName": "co", "id": "g3", "reference": {"name": "actions/checkout"}}, "not a step"]
    assert asking_ids(steps) == {"ask", "sub"}
    assert step_ids(steps)["g1"] == "ask" and step_ids(steps)["g3"] == "co"
    assert asking_ids(None) == frozenset() and step_ids(None) == {}


@pytest.mark.parametrize("junk", [
    [{"contextName": "a", "inputs": "x"}], [{"contextName": "a", "inputs": {"map": "x"}}],
    [{"contextName": "a", "inputs": {"map": [1, None, {"key": "script", "value": 3}]}}],
    [{"contextName": "a", "inputs": {"map": [{"key": "script", "value": {"lit": ["x"]}}]}}],
    [{"contextName": 5, "id": 7}], [None, 1, "s", []], {"steps": 1},
])
def test_a_malformed_message_is_unknown_never_an_error(junk):
    from mulebox.runners.ci_plan import asking_ids, step_ids
    assert asking_ids(junk) == frozenset() and step_ids(junk) == {}


def test_a_message_that_is_not_json_is_unknown():
    count = PlanCount()
    for line in ('  "steps": [', '    {"contextName": "ask", "inputs": {not json}}', "  ],"):
        count.feed(line)
    assert count.total == 1 and count.asking == frozenset() and count.ids == {}
