"""`mulebox init` on a Go project pins the Go its go.mod names, which the first job installs."""

from .test_init import _init, project  # noqa: F401 (a fixture)


def test_the_exact_go_of_go_mod_is_pinned(project):  # noqa: F811
    (project / "go.mod").write_text("module example.com/app\n\ngo 1.22.5\n")
    config = _init(project)
    assert config.toolchain == {"go": "1.22.5"} and config.jobs["check"] == "go test ./..."
    assert "toolchain-go" in config.all_needs


def test_its_toolchain_line_wins_and_a_go_line_with_no_patch_pins_nothing(project):  # noqa: F811
    (project / "go.mod").write_text("module example.com/app\ngo 1.21\ntoolchain go1.23.4\n")
    assert _init(project).toolchain == {"go": "1.23.4"}
    (project / ".mulebox.yml").unlink()
    (project / "go.mod").write_text("module example.com/app\ngo 1.21\n")
    assert _init(project).toolchain == {}
