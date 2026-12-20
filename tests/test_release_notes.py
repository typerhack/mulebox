"""tools/release_notes.py: the text of a GitHub release (roadmap M6.8)."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
_SPEC = importlib.util.spec_from_file_location("release_notes", ROOT / "tools" / "release_notes.py")
notes = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(notes)

LOG = """# Project log

Entry format:

    ## <version> - <YYYY-MM-DD> - <patch|minor|major>

## 1.86.1 - 2026-12-10 - patch
- not in this release

## 1.86.0 - 2026-12-09 - minor
- the newest change

## 1.85.2 - 2026-12-09 - patch
- a version never released

## 1.85.1 - 2026-12-09 - patch
- the release before
"""


def test_the_release_before_is_the_newest_older_tag():
    tags = ["v1.85.1", "v1.9.0", "v1.86.0", "v1.84.1", "v2.0.0", "nightly", "v1.85.1-rc"]
    assert notes.previous("1.86.0", tags) == "1.85.1"
    assert notes.previous("1.0.0", tags) is None


def test_what_changed_spans_versions_never_released_and_stops_at_the_last_release():
    text = notes.changes(LOG, "1.86.0", "1.85.1")
    assert "### 1.86.0 - 2026-12-09 - minor\n- the newest change" in text
    assert "### 1.85.2" in text and "a version never released" in text
    assert "1.85.1" not in text and "1.86.1" not in text and "Entry format" not in text
    assert notes.changes(LOG, "1.85.1", None).startswith("### 1.85.1")
    with pytest.raises(ValueError):
        notes.changes(LOG, "9.9.9", "1.85.1")


def test_the_page_names_every_file_in_plain_words_and_how_to_check_it():
    page = notes.render("1.86.0", LOG, "1.85.1")
    assert "uv tool install mulebox==1.86.0" in page and "mulebox setup <node>" in page
    for target, machine in notes.MACHINES:
        assert f"| {machine} | `-{target}.tar.gz` |" in page
    for program, _, _ in notes.PROGRAMS:
        assert f"| `{program}` |" in page
    assert "gh attestation verify <file> --repo typerhack/mulebox" in page
    assert "mulebox-1.86.0-manifest.json" in page and "verify-release" in page
    assert "blob/v1.86.0/docs/building.md" in page
    assert "Mac with Apple silicon" in page and "Linux on 64-bit ARM" in page


def test_the_files_it_names_are_the_ones_binaries_yml_builds(monkeypatch):
    from mulebox.common import rust_release

    monkeypatch.syspath_prepend(str(ROOT / "tools"))   # sign_release imports mac_try beside it
    spec = importlib.util.spec_from_file_location("sign_release", ROOT / "tools" / "sign_release.py")
    sign = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sign)
    assert {t for t, _ in notes.MACHINES} == set(rust_release.TARGETS.values())
    assert {p for p, _, _ in notes.PROGRAMS} == set(sign.PROGRAMS)
    workflow = (ROOT / ".github" / "workflows" / "binaries.yml").read_text()
    assert 'tools/release_notes.py "${GITHUB_REF_NAME#v}" > notes.md' in workflow
    assert workflow.count("--notes-file notes/notes.md") == 2
    assert (ROOT / "docs" / "building.md").is_file()


def test_this_repositorys_log_gives_the_current_version():
    version = (ROOT / "VERSION").read_text().strip()
    log = (ROOT / "PROJECT_LOG.md").read_text()
    assert notes.changes(log, version, None).startswith(f"### {version} ")
