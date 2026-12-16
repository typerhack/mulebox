"""tools/related_tests.py: the tests mulebox's own `related` job picks (M34.2)."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
_SPEC = importlib.util.spec_from_file_location("related_tests", ROOT / "tools" / "related_tests.py")
related = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(related)

FILES = {
    "tests/client/test_route.py": "from mulebox.client import route\n",
    "tests/client/test_route_away.py": "import os\n",
    "tests/client/test_other.py": "from mulebox.client import (\n    excludes,\n    route as r,\n)\n",
    "tests/client/test_errors.py": "text = (ROOT / 'docs' / 'errors.md').read_text()\n",
    "tests/client/helpers_test.py": "",
    "tests/client/test_uses_helper.py": "from tests.client.helpers import fake\n",
    "tests/common/test_paths.py": "from mulebox.common.path_safety import inside\n",
    "tests/test_docs.py": "",
    "tests/test_release_notes.py": "ROOT / 'tools' / 'release_notes.py'\n",
    "tests/test_version_source.py": "ROOT / 'VERSION'\n",
    "tests/test_line_counts.py": "for path in (ROOT / \"web\" / \"src\").rglob('*.ts'):\n",
}


@pytest.fixture
def root(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    return tmp_path


def test_a_module_runs_its_named_tests_and_its_importers(root):
    chosen, why = related.pick(["mulebox/client/route.py"], root)
    assert chosen == ["tests/client/test_other.py", "tests/client/test_route.py",
                      "tests/client/test_route_away.py"]
    assert why.startswith("3 test file(s)")


def test_a_dotted_import_counts(root):
    assert related.pick(["mulebox/common/path_safety.py"], root)[0] == ["tests/common/test_paths.py"]


def test_a_test_file_runs_itself(root):
    assert related.pick(["tests/client/test_route.py"], root)[0] == ["tests/client/test_route.py"]


def test_a_helper_runs_its_importers_else_its_folder(root):
    assert related.pick(["tests/client/helpers.py"], root)[0] == ["tests/client/test_uses_helper.py"]
    folder = related.pick(["tests/client/unused.py"], root)[0]
    assert folder and all(path.startswith("tests/client/") for path in folder)


def test_a_tool_runs_the_tests_that_name_it(root):
    assert related.pick(["tools/release_notes.py"], root)[0] == ["tests/test_release_notes.py"]


def test_a_doc_runs_the_tests_that_read_it_and_the_docs_test(root):
    assert related.pick(["docs/errors.md"], root)[0] == ["tests/client/test_errors.py",
                                                         "tests/test_docs.py"]


def test_version_reaches_no_test(root):
    assert related.pick(["VERSION"], root) == ([], "no test reaches the changed files, so none ran")


@pytest.mark.parametrize("path", ["mulebox/client/untested.py", "mulebox/client/__init__.py",
                                  "mulebox/client/skill/unnamed.txt", "pyproject.toml"])
def test_what_no_test_reaches_runs_the_whole_suite(root, path):
    chosen, why = related.pick([path], root)
    assert chosen is None and path in why and "whole suite" in why


def test_too_many_test_files_run_the_whole_suite(root, monkeypatch):
    monkeypatch.setattr(related, "MAX_FILES", 2)
    chosen, why = related.pick(["mulebox/client/route.py"], root)
    assert chosen is None and "3 test files" in why


def test_main_runs_nothing_when_no_test_is_reached(root, monkeypatch, capsys):
    monkeypatch.setattr(related, "ROOT", root)
    monkeypatch.setattr(related, "pick", lambda paths: ([], "no test reaches the changed files"))
    assert related.main(["README.md"]) == 0
    assert "related: no test reaches" in capsys.readouterr().out


def test_main_hands_the_picked_files_to_pytest(root, monkeypatch):
    seen = []
    monkeypatch.setattr(related, "ROOT", root)
    monkeypatch.setattr(related.os, "execv", lambda program, argv: seen.append(argv))
    related.main(["tools/release_notes.py"])
    assert seen == [[*related.PYTEST, "tests/test_release_notes.py"]]


def test_a_dashboard_file_runs_only_the_tests_that_read_its_folders(root):
    assert related.pick(["web/src/features/jobs/JobCard.tsx"], root)[0] == ["tests/test_line_counts.py"]


def test_a_file_whose_folders_no_test_reads_reaches_none(root):
    assert related.pick(["crates/mulebox-relay/src/lib.rs"], root) == ([], "no test reaches the changed files, so none ran")


def test_a_mockup_runs_the_tests_that_read_docs(root):
    assert related.pick(["docs/design-system/m34/skipped-why.html"], root)[0] == ["tests/client/test_errors.py"]
