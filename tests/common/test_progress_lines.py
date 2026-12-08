"""A job's output read for how far its tests are: each runner's own lines, nothing else's."""

from mulebox.common.progress_lines import ProgressLines, clean


def read(*lines, stage="command"):
    found = ProgressLines()
    found.step(stage)
    for line in lines:
        found.line(line + "\n")
    return found.reading()


def test_pytest_counter_from_the_end_of_its_lines_and_from_xdist():
    got = read("tests/test_a.py ....... [ 12%]", "tests/test_b.py ...F... [ 45%]")
    assert got["counter"] == {"runner": "pytest", "done": 45, "total": 100}
    assert read("[gw1] [ 63%] PASSED tests/test_c.py::test_x")["counter"]["done"] == 63
    assert read("\x1b[32m.....\x1b[0m [100%]")["counter"]["done"] == 100


def test_lines_of_other_tools_are_not_read_as_counters():
    assert read("[ 45%] Building CXX object src/main.o", "[3/40] Building CXX object a.o",
                "the review is 45% done", "running smoke tests") is None


def test_playwright_line_and_list_reporters():
    got = read("[120/340] [chromium] › a.spec.ts:3:5 › has title")
    assert got["counter"] == {"runner": "playwright", "done": 120, "total": 340}
    listed = read("Running 14 tests using 4 workers",
                  "  ✓  3 [chromium] › a.spec.ts:3:5 › one (1.2s)",
                  "  ✓  2 [chromium] › a.spec.ts:9:5 › two (0.8s)")
    assert listed["counter"] == {"runner": "playwright", "done": 3, "total": 14}
    assert listed["seen"] == {"playwright": 2}


def test_cargo_test_lines_and_what_its_binaries_announced():
    got = read("running 3 tests", "test a::one ... ok", "test a::two ... ignored",
               "test result: ok. 1 passed; 0 failed; 1 ignored", "running 2 tests",
               "test b::three ... FAILED")
    assert got["seen"] == {"cargo": 3} and got["announced"] == 5 and got["runner"] == "cargo"
    assert got["counter"] is None


def test_per_test_lines_of_pytest_v_go_and_xctest():
    assert read("tests/a.py::test_x PASSED", "tests/a.py::test_y SKIPPED")["seen"] == {"pytest": 2}
    assert read("--- PASS: TestA (0.00s)", "    --- PASS: TestA/sub (0.00s)")["seen"] == {"go": 1}
    assert read("Test Case '-[AppTests.A testOne]' passed (0.001 seconds).")["seen"] == {
        "xctest": 1}


def test_the_runner_running_now_is_the_last_one_with_a_line():
    got = read("tests/test_a.py .... [100%]", "running 1 test", "test x ... ok")
    assert got["runner"] == "cargo" and got["counter"]["runner"] == "pytest"


def test_a_new_stage_starts_from_nothing():
    found = ProgressLines()
    found.step("command")
    found.line("tests/test_a.py .. [ 50%]\n")
    found.step("cleanup")
    assert found.reading() is None


def test_clean_keeps_known_keys_and_sane_numbers():
    assert clean(None) is None and clean("x") is None
    got = clean({"counter": {"runner": "pytest", "done": 120, "total": 100},
                 "seen": {"cargo": 3, "go": -1, "pytest": True}, "runner": 5, "announced": 7,
                 "extra": 1})
    assert got == {"counter": None, "seen": {"cargo": 3}, "runner": None, "announced": 7}
