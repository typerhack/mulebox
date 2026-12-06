"""Finding mulebox's Rust binaries: a setting, mulebox's own folder, then the PATH."""

import os
import stat

import pytest

from mulebox.common import rust_bins


def _program(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    os.chmod(path, 0o755)
    return path


def test_names_its_setting_after_the_binary():
    assert rust_bins.env_name("mulebox-link") == "MULEBOX_LINK_BIN"
    assert rust_bins.env_name("mulebox-gateway") == "MULEBOX_GATEWAY_BIN"


def test_a_setting_comes_first_and_must_be_a_program(tmp_path):
    given = _program(tmp_path / "elsewhere" / "link")
    _program(tmp_path / ".mulebox" / "bin" / "mulebox-link")
    env = {"MULEBOX_LINK_BIN": str(given), "PATH": ""}
    assert rust_bins.find("mulebox-link", env, tmp_path) == str(given)
    os.chmod(given, stat.S_IRUSR)
    with pytest.raises(rust_bins.MissingBinary, match="not a program"):
        rust_bins.find("mulebox-link", env, tmp_path)


def test_then_muleboxs_own_folder_then_the_path(tmp_path, monkeypatch):
    own = _program(tmp_path / ".mulebox" / "bin" / "mulebox-link")
    assert rust_bins.find("mulebox-link", {}, tmp_path) == str(own)
    own.unlink()
    on_path = _program(tmp_path / "path" / "mulebox-link")
    monkeypatch.setenv("PATH", str(on_path.parent))
    assert rust_bins.find("mulebox-link", {}, tmp_path) == str(on_path)


def test_missing_says_where_it_looked(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(rust_bins.MissingBinary) as found:
        rust_bins.find("mulebox-gateway", {}, tmp_path)
    assert found.value.error_code == "remote.not_installed"
    assert ".mulebox/bin/mulebox-gateway" in str(found.value)
