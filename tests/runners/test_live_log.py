"""A runner job's steps and output, read from files laid out as the runner writes them."""

import pytest

from mulebox.common.protocol import Message, MessageType
from mulebox.runners.live_log import RunnerLog
from mulebox.worker.link import request as make

JOB = "b75fcf21-8ea5-5571-9290-eee81c654533"
PLAN = "d20691f6-9c82-5b6a-b39b-8cea59a72f41"
RECORD = "1d474f7c-0a18-43e9-9ad8-57d8d0598a92"
STAMP = "[2026-11-07 09:32:11Z INFO StepsRunner]"


def sent_text(log):
    chunks = []
    log.send(lambda msg: chunks.append(msg) or Message(MessageType.STATUS_OK, "r", {"job_id": "job-1", "state": "running"}))
    return "".join(m.body["data"] for m in chunks if m.type is MessageType.LOG_CHUNK)


def runner(tmp_path):
    diag = tmp_path / "runner" / "_diag"
    (diag / "pages").mkdir(parents=True)
    return tmp_path / "runner", diag


def test_steps_live_and_a_step_output_under_its_name_even_after_the_page_is_deleted(tmp_path):
    folder, diag = runner(tmp_path)
    diary = diag / "Worker_20261107-093210-utc.log"
    diary.write_text(f'    "planId": "{PLAN}",\n'
                     f"[x INFO JobRunner] Job ID {JOB}\n"
                     f"{STAMP} Processing step: DisplayName='First step'\n")
    page = diag / "pages" / f"{PLAN}_{RECORD}_1.log"
    page.write_bytes(b"")
    (diag / "pages" / f"{PLAN}_{JOB}_1.log").write_text("2026-11-07T09:32:41Z every step again\n")
    log = RunnerLog("job-1", folder, make)
    log.poll(0)
    assert sent_text(log) == "mulebox: step at 2026-11-07T09:32:11Z: First step\n"

    with open(diary, "a") as fh:
        fh.write(f"[x INFO JobServerQueue] Try to append 1 batches web console lines for record "
                 f"'{RECORD}', success rate: 1/1.\n")
    page.write_bytes("﻿2026-11-07T09:32:41.1Z ##[group]Run tests\n"
                     "2026-11-07T09:32:41.2Z first line\n"
                     "2026-11-07T09:32:41.3Z ##[endgroup]\n".encode())
    log.poll(0)
    page.unlink()  # GitHub has it: the runner deletes it, the open file still reads
    with open(diary, "a") as fh:
        fh.write(f"{STAMP} Step result: Failed\n"
                 "[2026-11-07 09:33:02Z INFO StepsRunner] Update job result with current step "
                 "result 'Failed'.\n")
    log.poll(0)
    assert sent_text(log) == ("--- output of First step\nRun tests\nfirst line\n"
                              "mulebox: step failed at 2026-11-07T09:33:02Z: First step\n")


def test_every_step_ends_with_its_result_and_time_as_the_diary_says(tmp_path):
    """Lines as a real runner wrote them (2.3xx): a passed, a skipped and a cancelled step."""
    folder, diag = runner(tmp_path)
    (diag / "Worker_20261111-072502-utc.log").write_text("\n".join([
        f'    "planId": "{PLAN}",',
        "[2026-11-11 07:25:03Z INFO StepsRunner] Processing step: DisplayName='Set up runner'",
        "[2026-11-11 07:26:33Z INFO StepsRunner] Step result: ",
        "[2026-11-11 07:26:33Z INFO StepsRunner] No need for updating job result with current "
        "step result 'Succeeded'.",
        "[2026-11-11 07:26:33Z INFO StepsRunner] Current state: job state = ''",
        "[2026-11-11 07:26:33Z INFO StepsRunner] Processing step: DisplayName='Post Run x'",
        "[2026-11-11 07:26:33Z INFO StepsRunner] Skipping step due to condition evaluation.",
        "[2026-11-11 07:26:33Z INFO StepsRunner] No need for updating job result with current "
        "step result 'Skipped'.",
        "[2026-11-11 07:26:33Z INFO StepsRunner] Processing step: DisplayName='count'",
        "[2026-11-11 07:31:17Z INFO StepsRunner] Step result: Canceled",
        "[2026-11-11 07:31:17Z INFO StepsRunner] No need for updating job result with current "
        "step result 'Canceled'.",
        "[2026-11-11 07:31:17Z INFO StepsRunner] Current state: job state = 'Canceled'", ""]))
    log = RunnerLog("job-1", folder, make)
    log.poll(0)
    assert sent_text(log) == (
        "mulebox: step at 2026-11-11T07:25:03Z: Set up runner\n"
        "mulebox: step passed at 2026-11-11T07:26:33Z: Set up runner\n"
        "mulebox: step at 2026-11-11T07:26:33Z: Post Run x\n"
        "mulebox: step skipped at 2026-11-11T07:26:33Z: Post Run x\n"
        "mulebox: step at 2026-11-11T07:26:33Z: count\n"
        "mulebox: step cancelled at 2026-11-11T07:31:17Z: count\n")


ASK_GUID = "de1eeb24-e235-49c4-8ac7-10fc7bd24c48"


def telemetry(step_id, name, stage="Main"):
    return ["[2026-12-15 08:10:45Z INFO ExecutionContext] Publish step telemetry for current step {",
            '  "action": "sh",', f'  "stage": "{stage}",', f'  "stepId": "{step_id}",',
            f'  "stepContextName": "{name}",', '  "result": "succeeded"', "}."]


def diary_with(tmp_path, ask_block):
    folder, diag = runner(tmp_path)
    t = "[2026-12-15 08:10:44Z INFO StepsRunner]"
    (diag / "Worker_20261215-081020-utc.log").write_text("\n".join([
        f'    "planId": "{PLAN}",',
        '  "steps": [',
        '    {', '      "contextName": "ask",', f'      "id": "{ASK_GUID}",',
        '      "inputs": {"type": 2, "map": [{"key": "script", "value": {"type": 0, "lit": "mulebox passed check"}}]}',
        '    },', '    {"contextName": "__run", "id": "x", "inputs": {"map": [{"key": "script", "value": {"lit": "pytest"}}]}}',
        '  ],',
        f"{t} Processing step: DisplayName='Run mulebox passed check'",
        f"{t} Evaluating: success()",
        f"{t} Result: true",
        *ask_block,
        "[2026-12-15 08:10:45Z INFO StepsRunner] No need for updating job result with current step result 'Succeeded'.",
        "[2026-12-15 08:10:45Z INFO StepsRunner] Processing step: DisplayName='Test'",
        "[2026-12-15 08:10:45Z INFO StepsRunner] Evaluating: (success() && (steps.ask.outputs.passed != 'true'))",
        "[2026-12-15 08:10:45Z INFO StepsRunner] Expanded: (true && ('true' != 'true'))",
        "[2026-12-15 08:10:45Z INFO StepsRunner] Result: false",
        "[2026-12-15 08:10:45Z INFO StepsRunner] Skipping step due to condition evaluation.",
        "[2026-12-15 08:10:45Z INFO StepsRunner] No need for updating job result with current step result 'Skipped'.",
        ""]))
    log = RunnerLog("job-1", folder, make)
    log.poll(0)
    return log


def test_a_step_keeps_its_id_and_the_condition_it_was_skipped_on_never_its_values(tmp_path):
    """Lines as the node's runner wrote them on 2026-12-12 and 2026-12-15 (M34.8): the job's
    message gives a step `ask` that runs `mulebox passed`; its top-level telemetry names its id;
    a step whose `if:` was false keeps the expression as written, never the `Expanded:` values;
    the log gets no line of either."""
    log = diary_with(tmp_path, telemetry(ASK_GUID, "ask"))
    asked, test = log.steps.due()
    assert asked["step_id"] == "ask" and asked["asks"] is True and "condition" not in asked
    assert test["result"] == "skipped" and "asks" not in test
    assert test["condition"] == "(success() && (steps.ask.outputs.passed != 'true'))"
    assert test["skipped_on"] == "ask"
    assert "condition" not in sent_text(log) and "Expanded" not in sent_text(log)


SKIPPED = "[2026-12-15 08:10:45Z INFO StepsRunner] "


def skipped_row(tmp_path, *lines):
    folder, diag = runner(tmp_path)
    (diag / "Worker_20261215-081042-utc.log").write_text("\n".join([
        f'    "planId": "{PLAN}",', f"{SKIPPED}Processing step: DisplayName='Test'", *lines,
        f"{SKIPPED}Result: false", f"{SKIPPED}Skipping step due to condition evaluation.",
        f"{SKIPPED}No need for updating job result with current step result 'Skipped'.", ""]))
    log = RunnerLog("job-1", folder, make)
    log.poll(0)
    (row,) = log.steps.due()
    return row


def test_a_further_term_and_a_line_of_another_part_between(tmp_path):
    both = "(success() && (steps.scope.outputs.docs_only != 'true') && (steps.ask.outputs.passed != 'true'))"
    row = skipped_row(tmp_path, f"{SKIPPED}Evaluating: {both}",
                      "[2026-12-15 08:10:45Z INFO JobServerQueue] Try to upload 2 log files or attachments, success rate: 2/2.",
                      f"{SKIPPED}Expanded: (true && ('false' != 'true') && ('true' != 'true'))")
    assert row["condition"] == both and row["skipped_on"] == "ask"
    assert "false" not in str({k: v for k, v in row.items() if k != "condition"})  # no value is kept


ASKED = "always() && github.head_ref != 'a' && steps.ask.outputs.passed != 'true'"


@pytest.mark.parametrize("value", [
    "x] Evaluating: private-value",
    f"{SKIPPED}Evaluating: private-value",
    "Processing step: DisplayName=''private-value''",
    "x\n] Evaluating: private-value",
    f"x\n{SKIPPED}Evaluating: private-value",
    f"x\n{SKIPPED}Result: false\n{SKIPPED}Evaluating: private-value",
    f"x''\n{SKIPPED}Processing step: DisplayName=''private-value''\ny",
])
def test_a_value_never_poses_as_a_line_of_the_diary(tmp_path, value):
    """A branch's name or a step's output is anyone's text: it stays where the runner wrote it."""
    row = skipped_row(tmp_path, f"{SKIPPED}Evaluating: {ASKED}",
                      f"{SKIPPED}Expanded: (true && ('{value}' != 'a') && ('true' != 'true'))")
    assert row["stage"] == "Test" and row["result"] == "skipped" and row["condition"] == ASKED
    assert "private-value" not in str(row)


@pytest.mark.parametrize("expanded", [
    [], [f"{SKIPPED}Expanded: (false && (steps['ask']['outputs']['passed'] != 'true'))"],
])
def test_a_skip_not_shown_to_be_the_answers_is_said_so(tmp_path, expanded):
    row = skipped_row(tmp_path, f"{SKIPPED}Evaluating: (success() && (steps.ask.outputs.passed != 'true'))", *expanded)
    assert row["skipped_on"] == ""  # not absent, which is an older worker's


def test_a_condition_of_several_lines_is_not_taken_from_its_first(tmp_path):
    row = skipped_row(tmp_path, f"{SKIPPED}Evaluating: always() && steps.ask.outputs.passed != 'true'", "&& false",
                      f"{SKIPPED}Expanded: (true && ('true' != 'true') && false)")
    assert "condition" not in row and "skipped_on" not in row


@pytest.mark.parametrize("block", [
    telemetry("c0ffee00-0000-4000-8000-000000000000", "ask"),  # a composite action's inner step
    telemetry(ASK_GUID, "other"),                              # an id the message gives no step
    telemetry(ASK_GUID, "ask", stage="Post"),
    telemetry(ASK_GUID, "ask")[:-1],                           # cut short: no end
])
def test_an_id_only_from_the_top_level_steps_own_telemetry(tmp_path, block):
    log = diary_with(tmp_path, block)
    asked, _ = log.steps.due()
    assert "step_id" not in asked


def test_pages_of_an_earlier_job_and_an_older_diary_are_left_alone(tmp_path):
    folder, diag = runner(tmp_path)
    (diag / "pages" / f"other-job_{RECORD}_1.log").write_text("2026-11-03T19:25:41Z old\n")
    old = diag / "Worker_20261103-192537-utc.log"
    old.write_text(f"{STAMP} Processing step: DisplayName='Old step'\n")
    log = RunnerLog("job-1", folder, make)
    log.poll(started_after=old.stat().st_mtime + 60)
    assert sent_text(log) == ""


def test_the_open_steps_cache_restore_is_read_at_the_times_the_runner_stamped(tmp_path):
    """Lines as the node's runner wrote them on 2026-11-12, restoring pip's cache over its VPN."""
    from mulebox.runners.live_log import stamp_time
    folder, diag = runner(tmp_path)
    diary = diag / "Worker_20261112-143740-utc.log"
    diary.write_text(f'    "planId": "{PLAN}",\n'
                     "[2026-11-12 14:38:06Z INFO StepsRunner] Processing step: "
                     "DisplayName='Run actions/setup-python@6d4fd22'\n"
                     f"[x INFO JobServerQueue] web console lines for record '{RECORD}'\n")
    page = diag / "pages" / f"{PLAN}_{RECORD}_1.log"
    page.write_bytes("﻿2026-11-12T14:38:20.1000000Z Cache hit for: setup-python-Linux-x64-"
                     "24.04-Ubuntu-python-3.13.18-pip-e3c887ed\n"
                     "2026-11-12T14:38:21.0000000Z Received 0 of 9806923 (0.0%), 0.0 MBs/sec\n"
                     "2026-11-12T14:40:21.0000000Z Received 1418315 of 9806923 (14.5%), "
                     "0.1 MBs/sec\n".encode())
    log = RunnerLog("job-1", folder, make)
    log.poll(0)
    at = stamp_time("2026-11-12T14:40:21.0000000Z x")
    assert at == stamp_time("﻿2026-11-12T14:40:21Z x") == 1794494421.0
    assert stamp_time("no stamp") is None
    found = log.download.reading(at + 30, cpu_pct=0.5)
    assert (found["name"], found["done_bytes"], found["total_bytes"]) == (
        "pip cache", 1418315, 9806923)
    assert found["step"] == "Run actions/setup-python@6d4fd22" and found["as_of_s"] == 30.0
    assert found["rate_bytes_s"] == round(1418315 / 120, 1) and found["stalled"] is False
    with open(diary, "a") as fh:
        fh.write("[2026-11-12 14:48:13Z INFO StepsRunner] No need for updating job result with "
                 "current step result 'Succeeded'.\n")
    log.poll(0)
    assert log.download.reading(at + 60) is None  # the step is over
