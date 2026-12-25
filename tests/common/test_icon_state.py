"""Where a machine's icon stands, read from its files (common/icon_state.py, M31.6)."""

import pytest

from mulebox.common import icon_state


def put(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.mark.parametrize("system, os, notify", [("Linux", "linux", False), ("Darwin", "macos", None)])
def test_each_state_from_the_files_alone(tmp_path, system, os, notify):
    def read():
        return icon_state.read(tmp_path, system)
    assert read() == {"os": os, "state": "none", "notify": notify}
    put(icon_state.installed_file(system, tmp_path))
    assert read()["state"] == "on"
    for hidden in ("until-login", "for-good"):
        put(icon_state.hidden_file(tmp_path), f'{{"hidden": "{hidden}", "at": 1}}')
        assert read()["state"] == hidden
    for broken in ("[]", "{", '{"hidden": "maybe"}'):
        put(icon_state.hidden_file(tmp_path), broken)
        assert read()["state"] == "on"
    put(icon_state.notify_file(tmp_path), '{"on": true}')
    assert read()["notify"] is (True if system == "Linux" else None)


def test_a_system_with_no_icon_says_nothing(tmp_path):
    assert icon_state.read(tmp_path, "Windows") is None


def test_the_icons_own_program_starting_ends_hidden_until_login(tmp_path):
    cgroup, hidden = tmp_path / "cgroup", icon_state.hidden_file(tmp_path)
    put(hidden, '{"hidden": "until-login", "at": 1}')
    put(cgroup, "0::/user.slice/user-1000.slice/session-2.scope\n")
    icon_state.started(tmp_path, cgroup)
    icon_state.started(tmp_path, tmp_path / "no-such-file")
    assert hidden.exists()
    put(cgroup, "0::/user.slice/user@1000.service/app.slice/mulebox-tray.service\n")
    icon_state.started(tmp_path, cgroup)
    icon_state.started(tmp_path, cgroup)
    assert not hidden.exists()
