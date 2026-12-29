"""The decoy on the VPS (mulebox/relay/decoy.py): made once, read by root alone, said nowhere, and its
hash in one line with the home's token."""

import hashlib
import json
import os
import re
import stat
from types import SimpleNamespace

import pytest

from mulebox.relay import commands, decoy, homes, install, paths, uninstall
from mulebox.relay.errors import RelayError
from mulebox.relay.system import Done

from .conftest import NAME
from .helpers import options, plan, run, tree

HOME = "mbh1_" + "a" * 64
VOLUME = "/var/lib/docker/volumes/mulebox-relay/_data"


@pytest.fixture(params=[False, True], ids=["program", "docker"])
def place(request, vps, pem):
    """A VPS, install's options there and where the file goes, for the program and for Docker."""
    given = {"name": NAME, "cert": pem[0], "key": pem[1]}
    if request.param:
        request.getfixturevalue("docker_vps")
        vps.images["mulebox-relay:try"] = "sha256:1"
        given |= {"docker": True, "image": "mulebox-relay:try", "binary": None}
    vps.answers[f"{paths.BINARY} --state {paths.STATE} home add"] = Done(0, HOME + "\n")
    file = vps.layout.at(f"{VOLUME if request.param else paths.STATE}/{decoy.FILE}")
    return vps, given, file


def tokens(file) -> list[str]:
    return [row["token"] for row in json.loads(file.read_text())["devices"]]


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def test_the_plan_names_it_and_install_makes_it_once_and_says_it_nowhere(place):
    vps, given, file = place
    shown = plan(vps, **given)
    assert decoy.FILE in shown.text() and "mbd1_" not in json.dumps(shown.public())
    said = []
    done = install.install(options(vps, **given), vps, vps.version, said.append,
                           expect=shown.digest, fetch_ips=lambda url: "")
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    (token,) = tokens(file)
    assert re.fullmatch(r"mbd1_[0-9a-f]{64}", token)
    everywhere = json.dumps([said, done.public(), done.text(), vps.ran, vps.told])
    everywhere += "".join(v for k, v in tree(vps).items() if not k.endswith(decoy.FILE))
    assert token not in everywhere and digest(token) not in everywhere
    text = file.read_text()
    assert "decoy" not in text and paths.MARK not in text, "nothing warns whoever breaks in"
    assert run(vps, **given).steps == [] and tokens(file) == [token]


def test_one_line_holds_the_homes_token_and_its_own_hash(place):
    vps, given, file = place
    run(vps, **given)
    (first,) = tokens(file)
    line = homes.add(vps, "home")
    assert line.endswith("_" + digest(first)) and line.startswith("mbh1_")
    assert homes.add(vps, "home", replace=True) == line, "a new token of the home, the same decoy"
    other = homes.add(vps, "home-b").rsplit("_", 1)[1]
    assert other != digest(first) and [digest(t) for t in tokens(file)] == [digest(first), other]
    homes.remove(vps, "home")
    third = homes.add(vps, "home-c").rsplit("_", 1)[1]
    assert third not in (digest(first), other), "the relay may still be told the old one"
    assert decoy.hashes(vps, ["home-c", "home-b"]) == {"home-c": third, "home-b": other}
    homes.remove(vps, "home-b")
    homes.remove(vps, "home-c")
    (last,) = tokens(file)
    assert homes.add(vps, "home").endswith("_" + digest(last)) and digest(last) not in (digest(first), other, third)


def test_it_stays_until_purge(place):
    vps, given, file = place
    run(vps, **given)
    kept = tokens(file)
    images = dict(vps.images)
    uninstall.uninstall(vps, lambda line: None)
    vps.images = images
    run(vps, **given)
    assert tokens(file) == kept
    said = uninstall.make_plan(vps, purge=True).text()
    assert "the decoy beside them" in said
    uninstall.uninstall(vps, lambda line: None, purge=True)
    assert not file.exists()


def test_a_relay_installed_before_gets_it_by_installing_again(vps, pem, monkeypatch, capsys):
    given = {"name": NAME, "cert": pem[0], "key": pem[1]}
    run(vps, **given)
    file = vps.layout.at(f"{paths.STATE}/{decoy.FILE}")
    file.unlink()
    vps.answers[f"{paths.BINARY} --state {paths.STATE} home add"] = Done(0, HOME + "\n")
    vps.answers[f"{paths.BINARY} --state {paths.STATE} home list"] = Done(
        0, '{"homes": [{"name": "home"}]}')
    assert homes.add(vps, "home") == HOME, "as before, with nothing alarming"
    assert [s.kind for s in plan(vps, **given).steps] == ["decoy"]
    vps.ran.clear()

    monkeypatch.setattr(commands, "System", lambda: vps)
    monkeypatch.setattr(commands, "install",
                        SimpleNamespace(install=lambda *a, **k: run(vps, **given)))
    args = SimpleNamespace(json=True, expect=None)
    monkeypatch.setattr(commands, "_opts", lambda args: None)
    for _ in range(2):  # and again when nothing changed
        assert commands._install(args) == 0
        out, err = capsys.readouterr()
        (token,) = tokens(file)
        assert json.loads(out)["decoys"] == {"home": digest(token)}
        assert digest(token) in err and token not in out + err
    assert not any(r[0] in ("systemctl", "nginx") and r[1] in ("reload", "try-restart", "restart")
                   for r in vps.ran), "the relay goes on"


def test_without_root_the_plan_says_it_may_be_made(vps, pem, monkeypatch):
    if os.geteuid() == 0:
        pytest.skip("root reads every folder")
    given = {"name": NAME, "cert": pem[0], "key": pem[1]}
    run(vps, **given)
    state = vps.layout.at(paths.STATE)
    state.chmod(0)
    try:
        (step,) = [s for s in plan(vps, **given).steps if s.kind == "decoy"]
        assert "only if there is none" in step.why and step.maybe
    finally:
        state.chmod(0o700)


def test_only_roots_own_file_is_taken(vps, pem, monkeypatch):
    given = {"name": NAME, "cert": pem[0], "key": pem[1]}
    run(vps, **given)
    monkeypatch.setattr(decoy, "OWNER", os.getuid() + 1)  # the relay's user wrote one with our mode
    assert decoy.hashes(vps, ["home"]) == {}
    assert [s.kind for s in plan(vps, **given).steps] == ["decoy"]


def test_root_is_not_led_out_of_the_relays_folder(vps, pem, monkeypatch):
    """The relay's user swaps what root wrote for a link, at the worst time."""
    given = {"name": NAME, "cert": pem[0], "key": pem[1]}
    run(vps, **given)
    file, other = vps.layout.at(f"{paths.STATE}/{decoy.FILE}"), vps.layout.root / "shadow"
    file.unlink()
    other.write_text("secret")
    other.chmod(0o640)
    synced = os.fsync

    def swap(fd):
        synced(fd)
        for temp in file.parent.glob(f".{decoy.FILE}.*"):
            temp.unlink()
            temp.symlink_to(other)
    monkeypatch.setattr(os, "fsync", swap)
    run(vps, **given)
    assert (stat.S_IMODE(other.stat().st_mode), other.read_text()) == (0o640, "secret")
    monkeypatch.setattr(os, "fsync", synced)
    assert file.is_symlink() and decoy.hashes(vps, ["home"]) == {}, "never followed after either"


def test_what_was_not_read_as_roots_own_is_not_put_back(vps, pem):
    given = {"name": NAME, "cert": pem[0], "key": pem[1]}
    run(vps, **given)
    file, other = vps.layout.at(f"{paths.STATE}/{decoy.FILE}"), vps.layout.root / "shadow"
    other.write_text("secret")
    vps.answers["nginx -t"] = [Done(0), Done(1, err="bad"), Done(0)]
    for link in (True, False):
        file.unlink()
        if link:
            file.symlink_to(other)
        else:
            file.write_text("theirs")
            file.chmod(0o644)
        with pytest.raises(RelayError):
            run(vps, port=9000 + link, **given | {"cdn": "cloudflare"})
        assert not file.is_symlink() and not file.exists()
        file.write_text("x")
        vps.answers["nginx -t"] = [Done(0), Done(1, err="bad"), Done(0)]


@pytest.mark.parametrize("bad", ["link", "open", "text", "empty"])
def test_what_is_no_file_of_roots_own_is_never_followed_and_made_again(vps, pem, bad):
    given = {"name": NAME, "cert": pem[0], "key": pem[1]}
    run(vps, **given)
    file = vps.layout.at(f"{paths.STATE}/{decoy.FILE}")
    old, target = file.read_text(), vps.layout.root / "elsewhere"
    if bad == "link":
        target.write_text(old)
        target.chmod(0o600)
        file.unlink()
        file.symlink_to(target)
    elif bad == "open":
        file.chmod(0o644)
    else:
        file.write_text("not json" if bad == "text" else '{"devices": [1, {"token": "x"}]}')
    run(vps, **given)
    assert not file.is_symlink() and stat.S_IMODE(file.stat().st_mode) == 0o600
    assert len(tokens(file)) == 1
    if bad == "link":
        assert target.read_text() == old


def test_a_failed_install_puts_it_back_too(place):
    vps, given, file = place
    before = tree(vps)
    vps.answers["nginx -t"] = [Done(0), Done(1, err="bad"), Done(0)]
    with pytest.raises(RelayError):
        run(vps, **given)
    assert tree(vps) == before


def test_docker_makes_the_volume_its_own_before_the_first_file(docker_vps, pem):
    docker_vps.images["mulebox-relay:try"] = "sha256:1"
    run(docker_vps, name=NAME, cert=pem[0], key=pem[1], docker=True, image="mulebox-relay:try",
        binary=None)
    calls = [r[1:3] if r[1] != "run" else ("run",) for r in docker_vps.commands("/usr/bin/docker")]
    assert calls.index(("volume", "create")) < calls.index(("run",))
    (first,) = [r for r in docker_vps.ran if "run" in r[:2]]
    assert first[-3:] == ("home", "list", "--json") and "none" in first
