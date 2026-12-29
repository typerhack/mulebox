"""`sudo mulebox` on the VPS: install's link for sudo, and whose link it is."""

import json

import pytest

from mulebox.relay import command_link, install, paths, uninstall
from mulebox.relay.errors import RelayError
from mulebox.relay.system import Done

from .conftest import NAME
from .helpers import plan, run

HOME = "/home/alice/.local/bin/mulebox"


def link(vps):
    return vps.layout.at(paths.COMMAND)


def record(vps) -> dict:
    return json.loads(vps.layout.at(paths.INSTALLED).read_text())


def test_install_links_mulebox_where_sudo_looks_and_uninstall_takes_it_away(vps):
    assert f"link {paths.COMMAND} -> {HOME}" in plan(vps, name=NAME).text()
    run(vps, name=NAME)
    assert str(link(vps).readlink()) == HOME and record(vps)["command"] == HOME
    vps.called = paths.COMMAND  # as `sudo mulebox` runs it from now on
    assert not run(vps, name=NAME).steps
    uninstall.uninstall(vps, lambda line: None)
    assert not link(vps).is_symlink()


def test_an_upgrade_adds_the_link_and_a_moved_mulebox_moves_it(vps):
    vps.called = "/somewhere/mulebox/__main__.py"  # no path to link to
    run(vps, name=NAME)
    assert not link(vps).is_symlink()
    for called in (HOME, "/home/alice/venv/bin/mulebox"):
        vps.called = called
        run(vps, name=NAME)
        assert str(link(vps).readlink()) == called == record(vps)["command"]


@pytest.mark.parametrize("theirs", ["file", "link", "same"])
def test_what_mulebox_did_not_put_there_is_left_alone(vps, theirs):
    if theirs == "file":
        link(vps).write_text("another program")
    else:
        link(vps).symlink_to(HOME if theirs == "same" else "/opt/other/mulebox")
    made = plan(vps, name=NAME)
    assert bool(made.warnings) == (theirs != "same")
    run(vps, name=NAME)
    assert record(vps)["command"] == ""
    uninstall.uninstall(vps, lambda line: None)
    assert link(vps).exists() or link(vps).is_symlink()


def test_a_failed_install_takes_the_link_back(vps):
    vps.answers["nginx -t"] = [Done(0), Done(1, err="bad")]
    with pytest.raises(RelayError):
        run(vps, name=NAME)
    assert not link(vps).is_symlink()


def test_messages_say_the_short_way_once_sudo_finds_it(vps):
    assert command_link.sudo(vps.layout) == command_link.LONG
    link(vps).write_text("")
    assert command_link.sudo(vps.layout) == command_link.SHORT
    vps.root_user = False
    with pytest.raises(RelayError) as caught:
        install.install(install.Options(name=NAME), vps, vps.version, lambda line: None)
    assert "`sudo mulebox relay ...`" in caught.value.fix
