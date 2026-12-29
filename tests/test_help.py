"""`mulebox --help` and `mulebox help`: by what a person wants to do (help_text.py)."""

import argparse

import pytest

from mulebox import cli, help_text


def test_every_command_has_its_place_or_is_internal():
    shown = {line.usage.split()[0] for group in help_text.GROUPS for line in group.lines}
    known = set(help_text.commands(cli.build_parser()))
    assert known - shown == help_text.INTERNAL
    assert not shown - known, "help names a command that does not exist"


def test_every_part_a_line_names_exists():
    known = help_text.commands(cli.build_parser())
    for line in (line for group in help_text.GROUPS for line in group.lines):
        name, *rest = line.usage.split()
        parts = [a for a in known[name]._actions if isinstance(a, argparse._SubParsersAction)]
        if parts and rest and rest[0].isalpha():
            assert rest[0] in parts[0].choices, line.usage


def test_no_help_shows_argparse_s_own_mark():
    def walk(parser: argparse.ArgumentParser):
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for choice in action.choices.values():
                    assert "==SUPPRESS==" not in choice.format_help(), choice.prog
                    walk(choice)
    walk(cli.build_parser())


@pytest.mark.parametrize("argv", [["--help"], ["help"], []])
def test_the_short_help_fits_a_terminal(argv, capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "80")
    try:
        assert cli.main(argv) == 0
    except SystemExit as exc:
        assert exc.code == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) <= 45 and max(map(len, lines)) <= 80
    assert "rpc" not in "\n".join(lines)


@pytest.mark.parametrize(("word", "has"), [
    ("all", "Typed on the VPS, with sudo"), ("steer", "mulebox boost <id>"),
    ("run", "mulebox check [job]"), ("run", "usage: mulebox run"), ("nodes", "mulebox off [node]"),
    ("nodes", "usage: mulebox nodes"), ("away", "mulebox remote pair"), ("away", "usage: mulebox away"),
    ("check", "usage: mulebox check"), ("docker", "mulebox mirrors"), ("relay", "relay on --for 3h"),
])
def test_help_about_a_word(word, has, capsys):
    assert cli.main(["help", word]) == 0
    assert has in capsys.readouterr().out


def test_a_word_nobody_knows_and_a_mistyped_command_say_what_was_meant(capsys):
    assert cli.main(["help", "canceling"]) == 2
    assert "did you mean cancel" in capsys.readouterr().err
    assert cli.main(["chek"]) == 2
    assert "Did you mean: mulebox check" in capsys.readouterr().err
