"""The gateway step of an upgrade in line (worker/upgrade_gateway.py, M32.6)."""

import io
import subprocess

from mulebox.worker import upgrade_gateway


def bundle(tmp_path, programs=("mulebox-gateway",)):
    rust = tmp_path / "upgrade-1" / "rust"
    rust.mkdir(parents=True)
    for name in (*upgrade_gateway.STAGED, *programs):
        (rust / name).write_bytes(name.encode())
    return rust.parent


def test_no_step_without_the_gateway_in_the_bundle_or_its_upgrader(tmp_path, monkeypatch):
    monkeypatch.setattr(upgrade_gateway, "_ready", lambda: True)
    empty = tmp_path / "upgrade-0"
    empty.mkdir()
    assert not upgrade_gateway.wanted(empty)
    folder = bundle(tmp_path)
    assert upgrade_gateway.wanted(folder)
    monkeypatch.setattr(upgrade_gateway, "_ready", lambda: False)  # the owner's one line first
    assert not upgrade_gateway.wanted(folder)


def test_it_puts_the_files_where_setup_does_and_runs_the_upgrader(tmp_path, monkeypatch):
    folder, home, ran = bundle(tmp_path), tmp_path / "home", []
    home.mkdir()

    def run(argv, **kw):
        ran.append(argv)
        kw["stdout"].write(b"mulebox-gateway-upgrade: upgraded\n")
        return subprocess.CompletedProcess(argv, 0)
    monkeypatch.setattr(upgrade_gateway.subprocess, "run", run)
    out = io.BytesIO()
    assert upgrade_gateway.run(folder, out, home=home)
    assert ran == [["sudo", "-n", upgrade_gateway.SYSTEM_UPGRADER]]
    gateway = home / ".mulebox" / "bin" / "mulebox-gateway"
    assert gateway.read_bytes() == b"mulebox-gateway" and gateway.stat().st_mode & 0o777 == 0o755
    staged = home / ".mulebox" / "upgrade"
    assert sorted(p.name for p in staged.iterdir()) == sorted(
        (*upgrade_gateway.STAGED, "mulebox-gateway"))
    assert (staged / "manifest.sig").stat().st_mode & 0o777 == 0o600
    assert b"upgraded" in out.getvalue()


def test_an_upgrader_that_refuses_fails_the_step_only(tmp_path, monkeypatch):
    monkeypatch.setattr(upgrade_gateway.subprocess, "run",
                        lambda argv, **kw: subprocess.CompletedProcess(argv, 1))
    (tmp_path / "home").mkdir()
    assert not upgrade_gateway.run(bundle(tmp_path), io.BytesIO(), home=tmp_path / "home")


def test_a_planted_link_is_never_written_through(tmp_path, monkeypatch):
    monkeypatch.setattr(upgrade_gateway.subprocess, "run",
                        lambda argv, **kw: subprocess.CompletedProcess(argv, 0))
    home, victim = tmp_path / "home", tmp_path / "victim"
    victim.write_bytes(b"keep")
    staged = home / ".mulebox" / "upgrade"
    staged.mkdir(parents=True)
    (staged / ".manifest.json.new").symlink_to(victim)  # the old fixed name, planted
    (staged / "manifest.json").symlink_to(victim)
    assert upgrade_gateway.run(bundle(tmp_path), io.BytesIO(), home=home)
    assert victim.read_bytes() == b"keep" and not (staged / "manifest.json").is_symlink()


def test_a_linked_folder_is_refused(tmp_path):
    home, elsewhere = tmp_path / "home", tmp_path / "elsewhere"
    (home / ".mulebox").mkdir(parents=True)
    elsewhere.mkdir()
    (home / ".mulebox" / "upgrade").symlink_to(elsewhere)
    out = io.BytesIO()
    assert not upgrade_gateway.run(bundle(tmp_path), out, home=home)
    assert b"is a link" in out.getvalue() and not any(elsewhere.iterdir())


def test_slices_alone_or_beside_the_gateway_are_staged_the_same_way(tmp_path, monkeypatch):
    monkeypatch.setattr(upgrade_gateway, "_ready", lambda: True)
    monkeypatch.setattr(upgrade_gateway.subprocess, "run",
                        lambda argv, **kw: subprocess.CompletedProcess(argv, 0))
    folder, home = bundle(tmp_path, ("mulebox-slices",)), tmp_path / "home"
    home.mkdir()
    assert upgrade_gateway.wanted(folder)
    assert upgrade_gateway.run(folder, io.BytesIO(), home=home)
    assert (home / ".mulebox" / "bin" / "mulebox-slices").read_bytes() == b"mulebox-slices"
    assert not (home / ".mulebox" / "bin" / "mulebox-gateway").exists()
    assert (home / ".mulebox" / "upgrade" / "mulebox-slices").is_file()
