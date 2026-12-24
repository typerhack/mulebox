"""Which steps the node's answer skipped, only where proven (skip_proof.py, M34.8)."""

from mulebox.coordinator.skip_proof import prove

IF = "(success() && (steps.ask.outputs.passed != 'true'))"


def step(name, start, end, result="passed", step_id=None, asks=None, condition=None, skipped_on=None):
    return {"name": name, "started_at": start, "finished_at": end, "result": result,
            "step_id": step_id, "asks": asks, "condition": condition, "skipped_on": skipped_on}


def ref(name, at):
    return {"name": name, "started_at": at}


YES = {"passed": True, "asked_at": 106.5}
NO = {"passed": False, "asked_at": 106.5}


def job(asks=1, ask_id="ask", first="passed"):
    return [step("Set up job", 100, 102), step("Checkout", 102, 106, first),
            step("Ask the node", 106, 107, step_id=ask_id, asks=asks),
            step("Install", 107, 107, "skipped", "__run", condition=IF),
            step("Test", 107, 107, "skipped", "__run_2", condition=IF),
            step("Upload coverage", 107, 107, "skipped", "__run_3", condition="failure()"),
            step("Complete job", 107, 108)]


def test_a_yes_skipped_the_steps_whose_if_names_the_step_that_asked():
    (answer,) = prove(job(), [YES])
    assert answer["asked_in"] == ref("Ask the node", 106)
    assert answer["skipped"] == [ref("Install", 107), ref("Test", 107)]


def test_the_asking_step_is_the_one_the_condition_names_even_unmarked():
    (answer,) = prove(job(asks=None), [YES])  # no `asks`: the condition's `id:` still proves it
    assert answer["asked_in"] == ref("Ask the node", 106) and len(answer["skipped"]) == 2


def test_a_no_skipped_nothing_and_is_placed_only_by_what_its_step_runs():
    assert prove(job(), [NO])[0] == {**NO, "asked_in": ref("Ask the node", 106), "skipped": []}
    assert prove(job(asks=None), [NO])[0]["asked_in"] is None  # times alone never place it


def test_any_failure_before_a_skipped_step_leaves_it_plain():
    """Build failed, the asking step ran on always() and said yes: `success()` alone skipped Test."""
    (answer,) = prove(job(first="failed"), [YES])
    assert answer["skipped"] == []


def test_no_step_with_the_named_id_or_two_of_them_proves_nothing():
    assert prove(job(ask_id="other"), [YES])[0]["skipped"] == []
    rows = job()
    rows[1]["step_id"] = "ask"  # two steps claim the id: not proven
    assert prove(rows, [YES])[0]["skipped"] == []


def test_the_named_step_must_have_run_when_the_node_got_the_question():
    late = {"passed": True, "asked_at": 120.0}  # after it ended
    (answer,) = prove(job(), [late])
    assert answer["skipped"] == [] and answer["asked_in"] is None


def test_a_runner_step_marked_as_asking_is_never_the_place():
    rows = [step("Set up job", 100, 107, asks=1), step("Complete job", 107, 108)]
    assert prove(rows, [YES])[0]["asked_in"] is None


def test_two_steps_marked_in_the_window_place_nothing():
    rows = job()
    rows[1]["asks"] = 1  # Checkout ends in the second the question came
    assert prove(rows, [NO])[0]["asked_in"] is None


def test_each_answer_on_its_own_step_and_the_last_of_a_step_proves():
    rows = [step("Ask", 100, 102, step_id="a", asks=1),
            step("Build", 102, 110, "skipped", condition="steps.a.outputs.passed != 'true'"),
            step("Ask", 110, 112, step_id="b", asks=1),
            step("Test", 112, 112, "skipped", condition="steps.b.outputs.passed != 'true'")]
    first, second = prove(rows, [{"passed": True, "asked_at": 101.0}, {"passed": False, "asked_at": 111.0}])
    assert (first["asked_in"], first["skipped"]) == (ref("Ask", 100), [ref("Build", 102)])
    assert (second["asked_in"], second["skipped"]) == (ref("Ask", 110), [])
    again = prove(rows[:2], [{"passed": True, "asked_at": 100.5}, {"passed": False, "asked_at": 101.5}])
    assert [a["skipped"] for a in again] == [[], []]  # the step's output is its last answer: no


def test_an_older_worker_with_no_ids_proves_nothing():
    rows = job()
    for row in rows:
        row["step_id"] = row["asks"] = row["condition"] = None
    (answer,) = prove(rows, [YES])
    assert answer["skipped"] == [] and answer["asked_in"] is None


def test_two_steps_of_one_name_in_one_second_are_named_by_neither():
    rows = job()
    rows[3]["name"] = "Test"  # Install renamed: two Tests started at 107
    (answer,) = prove(rows, [YES])
    assert answer["skipped"] == [] and answer["asked_in"] == ref("Ask the node", 106)


def test_a_further_term_counts_once_the_node_saw_it_hold():
    """A workflow that also skips its steps on a docs change: the text alone cannot say which of
    the two skipped them, the node's `skipped_on` does."""
    both = "(success() && (steps.scope.outputs.docs_only != 'true') && (steps.ask.outputs.passed != 'true'))"
    rows = job()
    rows[3]["condition"] = rows[4]["condition"] = both
    assert prove(rows, [YES])[0]["skipped"] == []
    rows[3]["skipped_on"] = "ask"
    (answer,) = prove(rows, [YES])
    assert answer["asked_in"] == ref("Ask the node", 106) and answer["skipped"] == [ref("Install", 107)]
    assert prove(rows, [NO])[0]["skipped"] == []  # the node's own answer must agree
    rows[2]["step_id"] = "other"
    assert prove(rows, [YES])[0]["skipped"] == []


def test_a_failure_before_does_not_hide_a_skip_the_node_saw_on_the_answer_alone():
    rows = job(first="failed")
    rows[4]["skipped_on"] = "ask"  # `always() && ...`: the failure had no part in it
    assert prove(rows, [YES])[0]["skipped"] == [ref("Test", 107)]


def test_a_worker_that_saw_the_values_and_no_proof_is_believed():
    """A cancelled job: `success()` was false and the answer never read, though no step before it
    says so. The text alone would credit the yes; that is for a worker that sends no word."""
    rows = job()
    assert len(prove(rows, [YES])[0]["skipped"]) == 2
    rows[3]["skipped_on"] = rows[4]["skipped_on"] = ""
    assert prove(rows, [YES])[0]["skipped"] == []
