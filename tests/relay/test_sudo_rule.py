"""The owner's sudo rule (sudo_rule.py): exactly the lines `mulebox away` runs over ssh, checked by
sudo's own visudo, written by install, left alone by a second install, removed by uninstall."""

import shutil
import subprocess

import pytest

from mulebox.relay import paths, state, sudo_rule, uninstall
from mulebox.relay.system import Done

from .conftest import NAME
from .helpers import plan, run


def test_the_rule_names_exactly_these_commands():
    text = sudo_rule.text("alice", "/usr/bin/systemctl")
    rules = [line for line in text.splitlines() if line and not line.startswith("#")]
    assert rules == [
        "alice ALL=(root) NOPASSWD: /usr/bin/systemctl start mulebox-relay.service, "
        "/usr/bin/systemctl stop mulebox-relay.service, "
        "/usr/bin/systemctl enable mulebox-relay.service, "
        "/usr/bin/systemctl disable mulebox-relay.service",
        "alice ALL=(mulebox-relay) NOPASSWD: /usr/local/bin/mulebox-relay --state "
        "/var/lib/mulebox-relay until",
    ]
    assert paths.MARK in text and "mulebox " not in text.split("\n", 2)[2].replace(
        "mulebox-relay", "")


@pytest.mark.skipif(not (shutil.which("visudo") or shutil.which("/usr/sbin/visudo")),
                    reason="no visudo here")
def test_sudo_reads_the_rule(tmp_path):
    rule = tmp_path / "mulebox-relay"
    rule.write_text(sudo_rule.text("alice", "/usr/bin/systemctl"))
    visudo = shutil.which("visudo") or "/usr/sbin/visudo"
    done = subprocess.run([visudo, "-cf", str(rule)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize("name", ["root ALL=(ALL) ALL #", "Alice", "a b", "", "x" * 40])
def test_a_name_that_is_not_a_user_name_is_refused(name):
    assert not sudo_rule.valid(name)
    with pytest.raises(ValueError):
        sudo_rule.text(name, "/usr/bin/systemctl")


def test_whose_rule():
    assert sudo_rule.owner(None, {"SUDO_USER": "alice", "USER": "root"}) == "alice"
    assert sudo_rule.owner(None, {"USER": "alice"}) == "alice"
    assert sudo_rule.owner("bob", {"SUDO_USER": "alice"}) == "bob"
    assert sudo_rule.owner(None, {"USER": "root"}) is None


def test_install_writes_and_checks_it_then_a_second_install_changes_nothing(vps, pem):
    vps.programs.add("visudo")
    shown = plan(vps, name=NAME, cert=pem[0], key=pem[1], owner="alice")
    kinds = [(s.kind, s.path or " ".join(s.argv)) for s in shown.steps]
    at = kinds.index(("write", sudo_rule.PATH))
    assert kinds[at + 1] == ("check", f"visudo -cf {sudo_rule.PATH}")
    run(vps, name=NAME, cert=pem[0], key=pem[1], owner="alice")
    rule = vps.layout.at(sudo_rule.PATH)
    assert rule.stat().st_mode & 0o777 == 0o440 and "alice ALL=(root)" in rule.read_text()
    assert ("visudo", "-cf", sudo_rule.PATH) in vps.ran
    assert run(vps, name=NAME, cert=pem[0], key=pem[1], owner="alice").steps == []
    uninstall.uninstall(vps, lambda line: None)
    assert not rule.exists()


def test_no_rule_without_an_owner_or_without_sudo(vps, pem):
    assert sudo_rule.PATH not in [s.path for s in plan(vps, name=NAME, cert=pem[0], key=pem[1])
                                  .steps]
    shown = plan(vps, name=NAME, cert=pem[0], key=pem[1], owner="alice")
    assert sudo_rule.PATH not in [s.path for s in shown.steps]
    assert any("sudo is not installed" in w for w in shown.warnings)


def test_switching_on_by_hand_forgets_an_earlier_end(vps, pem):
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    until = vps.layout.at(paths.UNTIL)
    until.parent.mkdir(parents=True, exist_ok=True)
    until.write_text("1\n")
    vps.told.clear()
    state.switch(vps, True)
    assert vps.told == ["no end\n"] and until.exists(), "by the relay's own command, under its lock"
    vps.answers[f"{paths.BINARY} --state"] = Done(2, err="usage: mulebox-relay ...")
    state.switch(vps, True)
    assert not until.exists(), "an older relay refuses the word"


def test_off_by_hand_is_off_for_nodes_in_other_places_too(vps, pem):
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    nodes = vps.layout.at(f"{paths.STATE}/{paths.NODES_FILE}")
    nodes.parent.mkdir(parents=True, exist_ok=True)
    nodes.write_text("on\n")
    state.switch(vps, True)
    assert nodes.exists(), "on by hand leaves them let in"
    vps.told.clear()
    state.switch(vps, False)
    assert vps.told == ["nodes off\n"] and nodes.exists()
    vps.answers[f"{paths.BINARY} --state"] = Done(1, err="mulebox-relay: no space left [relay.state]")
    state.switch(vps, False)
    assert not nodes.exists() and vps.ran[-1] == ("systemctl", "stop", paths.SERVICE), "off always works"
    assert ("systemctl", "disable", paths.SERVICE) in vps.ran, "and it stays off at boot"


def test_an_install_as_root_keeps_the_rule_listed_so_uninstall_removes_it(vps, pem):
    vps.programs.add("visudo")
    run(vps, name=NAME, cert=pem[0], key=pem[1], owner="alice")
    assert run(vps, name=NAME, cert=pem[0], key=pem[1], cdn="none").steps == []
    run(vps, name=NAME, cert=pem[0], key=pem[1], email="ops@example.com")
    uninstall.uninstall(vps, lambda line: None)
    assert not vps.layout.at(sudo_rule.PATH).exists()


def test_install_never_tells_a_relay_with_homes_to_add_one(vps, pem):
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    kept = " ".join(state.after_install(vps, ["home"]))
    assert "home add <home>" not in kept and "kept its homes (home)" in kept
    assert "is installed and off" in kept and "mulebox away on|off" in kept
    fresh = " ".join(state.after_install(vps, []))
    assert "relay home add <home>`" in fresh
    vps.active.add(paths.SERVICE)
    on = " ".join(state.after_install(vps, ["home"]))
    assert "is installed and on" in on and "404" not in on and "away on|off" not in on


def test_a_second_install_takes_the_digest_of_a_plan_made_without_root(vps, pem):
    """Found in a real drill (1.95.0): the owner's plan cannot read root's files, so it says the
    rule and the keys may be written; root's install finds nothing to do. The rule's check
    followed the unread rule into the digest, so `--expect` always refused."""
    vps.programs.add("visudo")
    run(vps, name=NAME, cert=pem[0], key=pem[1], owner="alice")
    hidden = [vps.layout.at(sudo_rule.PATH), *vps.layout.at(paths.TLS).iterdir()]
    modes = [path.stat().st_mode & 0o777 for path in hidden]
    for path in hidden:  # root's alone on a real VPS
        path.chmod(0)
    try:
        shown = plan(vps, name=NAME, cert=pem[0], key=pem[1], owner="alice")
    finally:
        for path, mode in zip(hidden, modes):
            path.chmod(mode)
    assert ("check", True) in [(s.kind, s.maybe) for s in shown.steps]
    assert run(vps, expect=shown.digest, name=NAME, cert=pem[0], key=pem[1],
               owner="alice").steps == []
