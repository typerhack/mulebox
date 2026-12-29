"""One table of error codes (common/error_codes.py): every code the code names is in it, and
docs/errors.md is made from it (common/error_docs.py)."""

import re
from pathlib import Path

from mulebox.common import error_codes

ROOT = Path(__file__).resolve().parents[2]
# `error_code="x"`, `error_code = "x"` and a kind's code beside its exit (`report.EXIT_X, "x"`)
NAMED = re.compile(r'(?:error_code\s*=\s*|EXIT_[A-Z_]+, )"([a-z]+\.[a-z_]+)"')


def test_codes_are_dotted_words_with_a_fix():
    for code in error_codes.CODES.values():
        assert re.fullmatch(r"[a-z]+\.[a-z_]+", code.name), code.name
        assert code.fix.strip() and code.meaning.strip()
        assert code.exit in (1, 2, 3, 4, 5)


def test_every_code_in_the_code_is_in_the_table():
    named = set()
    for path in (ROOT / "mulebox").rglob("*.py"):
        if path.name == "error_codes.py":
            continue
        for match in NAMED.finditer(path.read_text()):
            named.add(match.group(1))
    assert named, "the pattern found no code at all"
    assert named <= set(error_codes.CODES), named - set(error_codes.CODES)


def test_wire_codes_map_to_known_codes():
    assert set(error_codes.FROM_WIRE.values()) <= set(error_codes.CODES)


def test_errors_md_is_what_the_table_makes():
    """A code with no entry on the page fails here: regenerate it with
    `python -m mulebox.common.error_docs > docs/errors.md`."""
    from mulebox.common import error_docs

    text = (ROOT / "docs" / "errors.md").read_text()
    assert text == error_docs.render()
    rows = re.findall(r"^\| `([a-z_.]+)` \| (\d) \| ", text, re.M)
    assert sorted(rows) == sorted((c.name, str(c.exit)) for c in error_codes.CODES.values())


def test_who_fixes_it_reads_the_fix():
    from mulebox.common.error_docs import who

    fix = lambda text: error_codes.Code("a.b", 1, "m", text)  # noqa: E731
    assert who(fix("`mulebox init` writes one")) == "you"
    assert who(fix("for the owner: `mulebox setup <node>`")) == "the user"
    assert who(fix("ask your user to pair it again")) == "the user"
    assert who(fix("tell your user which job; they steer it")) == "the user"
    assert who(fix("run it again; if it repeats, ask your user to check")) == "you, then the user"


# What needs the user before a job from away can run: each says from where that works.
ASKS = ("remote.not_paired", "remote.revoked", "remote.trust_expired", "remote.project_not_allowed",
        "remote.compose_refused", "remote.compose_build", "remote.away_off", "remote.nodes_off",
        "remote.not_allowed", "remote.apple_refused")


def test_what_a_user_must_allow_says_where_and_every_command_in_a_fix_exists():
    from mulebox.cli import build_parser

    for name in ASKS:
        code = error_codes.CODES[name]
        assert "at home" in code.fix and "user" in error_codes.who(code.fix), name
    known = build_parser()._subparsers._group_actions[0].choices
    for code in error_codes.CODES.values():
        for first, second in re.findall(r"`(?:sudo )?mulebox ([a-z0-9][a-z0-9-]*)(?: ([a-z-]+))?", code.fix):
            assert first in known, code.name
            nested = known[first]._subparsers
            if second and nested:
                assert second in nested._group_actions[0].choices, (code.name, first, second)


def test_an_unknown_code_gets_the_internal_fix():
    assert error_codes.fix_for("no.such") == error_codes.CODES["mulebox.internal"].fix


def test_every_code_the_gateway_gives_is_in_the_table():
    """The Rust gateway's refusals reach the dev machine by their code (remote_pair.ask)."""
    named = set()
    for path in (ROOT / "crates" / "mulebox-gateway" / "src").rglob("*.rs"):
        named |= set(re.findall(r'"(remote\.[a-z_]+)"', path.read_text()))
    assert {"remote.code_wrong", "remote.trust_expired", "remote.limit"} <= named
    # and what mulebox-link says as `[<code>]` (M27.6)
    for path in (ROOT / "crates" / "mulebox-link" / "src").rglob("*.rs"):
        named |= set(re.findall(r"\[((?:remote|relay)\.[a-z_]+)\]", path.read_text()))
    assert {"relay.unreachable", "remote.session"} <= named
    assert named <= set(error_codes.CODES), named - set(error_codes.CODES)


def test_every_code_the_relay_gives_is_in_the_table():
    """`mulebox relay home ...` reads the Rust relay's `[code]` back (mulebox/relay/homes.py)."""
    named = set()
    for path in (ROOT / "crates" / "mulebox-relay" / "src").rglob("*.rs"):
        named |= set(re.findall(r'"((?:relay|usage)\.[a-z_]+)"', path.read_text()))
    assert {"relay.home", "relay.state", "relay.config"} <= named
    assert named <= set(error_codes.CODES), named - set(error_codes.CODES)
