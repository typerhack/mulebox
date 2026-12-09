"""`mulebox init` on a Python project pins an exact .python-version, installed by uv."""

from mulebox.client import init_langs

from .test_init import _init, project  # noqa: F401 (a fixture)


def test_an_exact_python_version_is_pinned_with_this_computers_uv(project, monkeypatch):  # noqa: F811
    monkeypatch.setattr(init_langs, "uv_version", lambda: "0.13.13")
    (project / "requirements.txt").write_text("pytest==8.3.3\n")
    (project / ".python-version").write_text("3.12.8\n")
    config = _init(project)
    assert config.toolchain == {"python": "3.12.8", "uv": "0.13.13"}
    assert {"toolchain-python", "toolchain-uv"} <= set(config.all_needs)


def test_no_pin_with_no_uv_here_or_a_version_with_no_patch(project, monkeypatch):  # noqa: F811
    monkeypatch.setattr(init_langs, "uv_version", lambda: None)
    (project / "requirements.txt").write_text("pytest==8.3.3\n")
    (project / ".python-version").write_text("3.12.8\n")
    assert _init(project).toolchain == {}
    (project / ".mulebox.yml").unlink()
    monkeypatch.setattr(init_langs, "uv_version", lambda: "0.13.13")
    (project / ".python-version").write_text("3.12\n")
    assert _init(project).toolchain == {}
