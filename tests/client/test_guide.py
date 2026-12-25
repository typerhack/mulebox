"""`mulebox guide`: topics and error codes, with no network, no project and no client config."""

import pytest

from mulebox.cli import build_parser, main
from mulebox.client import guide


@pytest.fixture(autouse=True)
def nowhere(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MULEBOX_CONFIG", str(tmp_path / "missing.toml"))


def test_the_index_then_a_topic(capsys):
    assert main(["guide"]) == 0
    assert "- `trains`: " in capsys.readouterr().out
    assert main(["guide", "trains"]) == 0
    assert capsys.readouterr().out.startswith("# Several ready branches")


def test_an_error_code_gives_its_meaning_and_fix(capsys):
    assert main(["guide", "node.unreachable"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("node.unreachable (exit 3): ") and "\nfix: `mulebox doctor`" in out


@pytest.mark.parametrize("name", ["nothing", "../SKILL", "no.such_code"])
def test_an_unknown_topic_names_the_ones_there_are(name, capsys):
    assert main(["guide", name]) == 2
    assert ", ".join(guide.topics()) in capsys.readouterr().err


def test_the_help_names_it():
    assert "mulebox guide" in " ".join(build_parser().format_help().split())
