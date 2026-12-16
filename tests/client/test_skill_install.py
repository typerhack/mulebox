"""`mulebox skill`: only ever against temporary folders, never a real config folder."""

import json

import pytest

from mulebox import cli
from mulebox.client import skill_install as si
from mulebox.client.contract import SCHEMA

PACKAGED = si.packaged_text()
OLD = PACKAGED.replace(f"written for contract schema {SCHEMA}", "written for contract schema 1")


@pytest.fixture(autouse=True)
def no_pypi(monkeypatch):
    """Never asks PyPI: the latest release is what each test says."""
    monkeypatch.setattr("mulebox.common.latest_release.latest", lambda: "1.55.2")


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv(si.ENV_FOLDER, raising=False)
    return folder


def folder_in(parent, name):
    path = parent / name
    path.mkdir()
    return path


def put(folder, text):
    path = si.skill_path(folder)
    path.parent.mkdir(parents=True)
    path.write_text(text)
    return path


def run(capsys, *argv):
    code = cli.main(["skill", *argv])
    return code, capsys.readouterr()


def test_the_packaged_skill_says_its_schema():
    assert si.schema_of(PACKAGED) == SCHEMA


def test_folders_found_are_every_one_that_exists(tmp_path, home):
    claude, work = folder_in(home, ".claude"), folder_in(home, ".claude-work")
    named = folder_in(tmp_path, "custom")
    assert si.config_folders({si.ENV_FOLDER: str(named)}, home) == [named, claude, work]


def test_a_folder_is_listed_once_however_it_is_reached(home):
    claude = folder_in(home, ".claude")
    assert si.config_folders({si.ENV_FOLDER: str(claude)}, home) == [claude]


def test_missing_folders_are_not_created_or_listed(tmp_path, home):
    assert si.config_folders({si.ENV_FOLDER: str(tmp_path / "gone")}, home) == []
    assert not (home / ".claude").exists()


@pytest.mark.parametrize("text,state", [
    (PACKAGED, si.CURRENT),
    (OLD, si.BEHIND),
    ("# no stamp, from before skills had one\n", si.BEHIND),
    (PACKAGED + "\nedited\n", si.DIFFERS),
    (PACKAGED.replace(f"written for contract schema {SCHEMA}",
                      f"written for contract schema {SCHEMA + 1}"), si.AHEAD),
])
def test_states(tmp_path, text, state):
    folder = folder_in(tmp_path, "c")
    put(folder, text)
    assert si.inspect(folder, PACKAGED).state == state


def test_a_link_is_never_written_through(tmp_path, capsys):
    target = folder_in(tmp_path, "checkout")
    (target / "SKILL.md").write_text("mine\n")
    folder = folder_in(tmp_path, "c")
    (folder / "skills").mkdir()
    (folder / "skills" / "mulebox").symlink_to(target)
    assert si.inspect(folder, PACKAGED).state == si.LINKED
    code, out = run(capsys, "update", "--config-dir", str(folder))
    assert code == 0 and "link" in out.out and (target / "SKILL.md").read_text() == "mine\n"


def test_install_reaches_every_folder(tmp_path, home, monkeypatch, capsys):
    claude, work = folder_in(home, ".claude"), folder_in(home, ".claude-work")
    named = folder_in(tmp_path, "custom")
    monkeypatch.setenv(si.ENV_FOLDER, str(named))
    code, out = run(capsys, "install")
    assert code == 0 and out.out.count("installed") == 3
    for folder in (claude, work, named):
        assert si.skill_path(folder).read_text() == si.stamped(PACKAGED)


def test_install_leaves_an_existing_copy(home, capsys):
    path = put(folder_in(home, ".claude"), OLD)
    code, out = run(capsys, "install")
    assert code == 0 and "skill update" in out.out and path.read_text() == OLD


def test_update_replaces_only_what_is_there(home, capsys):
    claude, work = folder_in(home, ".claude"), folder_in(home, ".claude-work")
    path = put(claude, OLD)
    code, out = run(capsys, "update")
    assert code == 0 and "updated" in out.out and path.read_text() == si.stamped(PACKAGED)
    assert not si.skill_path(work).exists()


def test_update_leaves_a_newer_skill_alone(tmp_path, capsys):
    folder = folder_in(tmp_path, "c")
    newer = PACKAGED.replace(f"schema {SCHEMA}", f"schema {SCHEMA + 1}")
    path = put(folder, newer)
    code, out = run(capsys, "update", "--config-dir", str(folder))
    assert code == 0 and "upgrade mulebox" in out.out and path.read_text() == newer


def test_no_temporary_file_stays_behind(tmp_path, capsys):
    folder = folder_in(tmp_path, "c")
    run(capsys, "install", "--config-dir", str(folder))
    assert [p.name for p in si.skill_path(folder).parent.iterdir()] == ["SKILL.md"]


def test_config_dir_replaces_the_search(tmp_path, home, capsys):
    claude = folder_in(home, ".claude")
    chosen = folder_in(tmp_path, "chosen")
    run(capsys, "install", "--config-dir", str(chosen))
    assert si.skill_path(chosen).exists() and not si.skill_path(claude).exists()


def test_a_config_dir_that_does_not_exist_is_an_error(tmp_path, capsys):
    code, out = run(capsys, "install", "--config-dir", str(tmp_path / "gone"))
    assert code == 2 and "no such folder" in out.err


def test_no_folder_at_all_is_an_error_for_install_not_for_status(home, capsys):
    code, out = run(capsys, "install")
    assert code == 2 and "--config-dir" in out.err
    code, out = run(capsys, "status")
    assert code == 0 and "no Claude config folder" in out.out


def test_status_changes_nothing_and_reports_schemas(home, capsys):
    claude, work = folder_in(home, ".claude"), folder_in(home, ".claude-work")
    path = put(claude, OLD)
    code, out = run(capsys, "status", "--json")
    data = json.loads(out.out)
    assert code == 0 and data["contract_schema"] == SCHEMA
    assert data["copies"] == [
        {"folder": str(claude), "state": si.BEHIND, "schema": 1, "version": None},
        {"folder": str(work), "state": si.MISSING, "schema": None, "version": None}]
    assert data["latest_release"] == "1.55.2" and data["version"]
    assert path.read_text() == OLD and not si.skill_path(work).exists()


def test_status_as_text(home, capsys, monkeypatch):
    monkeypatch.setattr("mulebox.version.get_version", lambda: "1.55.2")
    put(folder_in(home, ".claude"), PACKAGED)
    code, out = run(capsys, "status")
    assert code == 0
    assert "this mulebox: 1.55.2" in out.out and "latest release: 1.55.2, the one you have" in out.out
    assert "skill in ~/.claude: 1.55.2, the same as this mulebox: up to date" in out.out


def test_status_names_the_mulebox_that_wrote_an_old_copy_and_the_fix(home, capsys, monkeypatch):
    monkeypatch.setattr("mulebox.version.get_version", lambda: "1.55.2")
    put(folder_in(home, ".claude"), OLD + "\n<!-- installed by mulebox 1.54.6 -->\n")
    code, out = run(capsys, "status")
    assert "from mulebox 1.54.6, out of date" in out.out
    assert "`mulebox skill update`, or ask your agent" in out.out


def test_status_says_when_this_mulebox_is_behind_the_latest_release(home, capsys, monkeypatch):
    monkeypatch.setattr("mulebox.version.get_version", lambda: "1.50.0")
    monkeypatch.setattr("mulebox.common.latest_release.latest", lambda: "1.55.2")
    folder_in(home, ".claude")
    code, out = run(capsys, "status")
    assert "latest release: 1.55.2; yours is older. Upgrade:" in out.out


def test_status_without_pypi_says_it_could_not_tell(home, capsys, monkeypatch):
    monkeypatch.setattr("mulebox.common.latest_release.latest", lambda: None)
    folder_in(home, ".claude")
    code, out = run(capsys, "status")
    assert code == 0 and "could not ask PyPI" in out.out


def test_a_copy_written_by_mulebox_names_its_version_and_still_counts_as_current(home):
    folder = folder_in(home, ".claude")
    si.write(folder, PACKAGED)
    copy = si.inspect(folder, PACKAGED)
    assert copy.state == si.CURRENT and copy.version
    assert si.written_by(si.skill_path(folder).read_text()) == copy.version



def test_the_skill_names_no_other_schema_than_its_own():
    """A number left from an older contract (an update check saying 44 when it was written for
    47) would have an agent update on every session or never."""
    import re as _re
    numbers = {int(n) for n in _re.findall(r"schema (?:higher than )?(\d+)", PACKAGED)}
    assert numbers == {SCHEMA}
