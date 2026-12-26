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


def test_vitest_counts_each_test_file_as_it_ends_not_its_nested_lines():
    """Seen on a real project (2026-12-09): a vitest job of 7830 tests showed no progress, as no
    line was read. Its test-file lines carry their count; the lines nested under them do not."""
    got = read(" RUN  v5.1.0 /app",
               " \x1b[32m✓\x1b[39m \x1b[30m\x1b[45m dom \x1b[49m\x1b[39m tests/unit/a.test.tsx "
               "\x1b[2m(\x1b[22m\x1b[2m6 tests\x1b[22m\x1b[2m)\x1b[22m 3701ms",
               "   ✓ the Coverage tab's counted notice (6)",
               "     ✓ says when the numbers were counted 1253ms",
               " ✓ src/b.spec.ts (1 test) 4ms",
               " ❯ src/c.test.ts (12 tests | 2 failed) 80ms",
               " ↓ src/d.test.mts (3 tests | 3 skipped)")
    assert got["seen"] == {"vitest": 22} and got["runner"] == "vitest"
    assert read("✓ built in 1.2s (12 tests of patience)") is None



def test_a_runners_dots_count_the_tests_that_passed_once_a_runner_started():
    got = read("Pest 3.1", "." * 40, "..F..S..E.")
    assert got["seen"] == {"dots": 47} and got["runner"] == "dots" and got["counter"] is None


def test_dots_with_no_runner_known_are_plain_output():
    assert read("...", "....................", "END.") is None
    found = ProgressLines()
    found.step("command")
    assert found.line("Waiting for the database......\n") is False
    assert found.line("..........\n") is False  # nothing says a runner runs


def test_short_runs_are_plain_output_even_with_a_runner():
    found = ProgressLines()
    found.step("command")
    found.line("PHPUnit 11.2.1 by Sebastian Bergmann and contributors.\n")
    assert found.line("...\n") is False and found.line("END.\n") is False
    assert found.line(".....\n") is True


def test_phpunits_dots_with_its_count_are_its_counter_too():
    got = read("." * 61 + "F.  63 / 120 ( 52%)")
    assert got["counter"] == {"runner": "phpunit", "done": 63, "total": 120}
    assert got["seen"] == {"phpunit": 62} and got["runner"] == "phpunit"


def test_pytests_dots_with_its_percentage_count_both():
    got = read("....F.s.x [ 45%]")
    assert got["counter"] == {"runner": "pytest", "done": 45, "total": 100}
    assert got["seen"] == {"pytest": 6}


def test_only_a_line_of_progress_characters_is_progress_only():
    from mulebox.common.progress_lines import progress_only
    for line in ("..F..   63 / 120 ( 52%)", "....F.s.x [ 45%]", "\x1b[32m.....\x1b[0m"):
        assert progress_only(line, True), line
    assert progress_only("..F..   63 / 120 ( 52%)", False)  # the runner's own count says it
    for line in ("E", "FAILED", "Loading...", "...", "END.", "tests/test_a.py ... [ 45%]", "",
                 "OK (12 tests)"):
        assert not progress_only(line, True), line
    assert not progress_only(".....", False)


def test_playwrights_dots_count_also_with_the_servers_log_after_them():
    lines = ProgressLines()
    lines.step("command")
    assert not lines.line("·[WebServer] before any run")
    assert lines.reading() is None
    lines.line("Running 12 tests using 1 worker")
    assert not lines.line('···[WebServer] {"level":"warn"}')   # still an output line of its own
    assert lines.line("·°±")                                   # and this is only progress
    lines.line("×F[WebServer] {}")                             # one tried again, one failed
    lines.line("T")
    for plain in ("Failed to load", "TypeError: x", "FT is a paper", "[WebServer] up"):
        lines.line(plain)
    said = lines.reading()
    assert said["counter"] == {"runner": "playwright", "done": 8, "total": 12}
    assert said["seen"] == {"playwright": 5}
    lines.line("Running 3 tests using 1 worker")               # a second run counts from its start
    lines.line("·")
    assert lines.reading()["counter"] == {"runner": "playwright", "done": 1, "total": 3}
