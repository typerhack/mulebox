"""The agent skill, its topics (`mulebox guide`) and what they share with the contract's text and a
project's own rule: short, one source, and no prohibition lost. Every byte of the skill is sent
again with each request of a session (design.md, What mulebox costs an agent)."""

import argparse
import re
from pathlib import Path

import pytest
import yaml

from mulebox.cli import build_parser
from mulebox.client import contract, contract_text, guide, skill_install
from mulebox.common.config import ProjectConfig

SKILL = Path(__file__).resolve().parents[1] / "skills" / "mulebox" / "SKILL.md"
PACKAGE = SKILL.parents[2] / "mulebox"
AGENT_DOC = SKILL.parents[2] / "docs" / "agents.md"
SUBCOMMANDS = argparse._SubParsersAction
MAX_DESCRIPTION = 1024
MAX_CORE, MAX_TOPIC = 8 * 1024, 6 * 1024  # bytes


def parts():
    text = SKILL.read_text(encoding="utf-8")
    match = re.fullmatch(r"---\n(.*?)\n---\n(.*)", text, re.S)
    assert match, "SKILL.md needs a frontmatter block"
    return yaml.safe_load(match[1]), match[2]


def test_frontmatter_is_what_a_skill_loader_needs():
    meta, _ = parts()
    assert meta["name"] == SKILL.parent.name
    assert 0 < len(meta["description"]) <= MAX_DESCRIPTION
    assert "mulebox.yml" in meta["description"]  # what makes it trigger in a project


def test_the_schema_it_was_written_for_is_the_contract_schema():
    """Raising contract.SCHEMA means revisiting the skill, and stating the new number in it."""
    assert skill_install.schema_of(SKILL.read_text(encoding="utf-8")) == contract.SCHEMA


def test_the_repository_path_and_the_packaged_skill_are_one_file():
    assert SKILL.is_symlink()
    assert SKILL.read_text(encoding="utf-8") == skill_install.packaged_text()


def test_the_core_and_each_topic_stay_small():
    assert len(SKILL.read_bytes()) <= MAX_CORE
    for topic in guide.topics():
        assert len(guide.text_of(topic).encode()) <= MAX_TOPIC, topic


def test_it_tells_the_agent_to_update_a_stale_skill_and_read_it_again():
    body = " ".join(parts()[1].split())
    assert "run `mulebox skill update`, read the SKILL.md it names again" in body


def test_there_is_one_way_to_run_with_nothing_beside_it():
    body = " ".join(parts()[1].split())
    assert "no `mulebox queue` before it, no `--detach`" in body
    assert "no `status`, no `queue`, no `logs`, no sleep loop" in body
    assert "`mulebox wait <job-id>`, once" in body


# What an agent must know before it acts, each in the core, never only in a topic.
PROHIBITIONS = (
    "Never run builds, type checks, lint or tests on this machine instead",
    "On the node, through mulebox: builds, type checks, lint, tests", "Never ssh into the node",
    "Never cancel, move, pause or boost a job that is not yours", "A GitHub run is the user's",
    "through the dashboard or its API", "Never answer a request made to the owner",
    "storage approve|decline|undo", "approve|decline|agents", "Never put secrets",
    "Silence, or a yes to something else, is no yes", "`mulebox boost`, `first`, `up`",
    "ask for a 2FA code only when the user wants that one action", "never in the chat",
    "`mulebox storage ask`", "`mulebox project reset`", "retire`", "`mulebox storage clean`",
    "Settings: `.mulebox.yml`, workflows", "`mulebox gate on`", "`mulebox hold`",
    "`mulebox feedback post`: once they approved", "drain|resume|config", "Never change the order rules",
    "for the owner:", "stop and ask the user", "never the same job a second time",
    "Never the full check after each fix", "whose end line shows its tests ran",
    "It counts, do not run it again", "not a failed check",
)


@pytest.mark.parametrize("words", PROHIBITIONS)
def test_each_prohibition_is_in_the_core_and_so_in_the_contract(words):
    contracts = contract_text.render(contract.build(None, "1"))
    for text in (parts()[1], contracts):
        assert words.lower().replace("\n", " ") in " ".join(text.split()).lower()


def test_the_prohibitions_come_before_everything_but_the_steps():
    """After a compaction only the start of a skill is given back."""
    heads = re.findall(r"^## .+$", parts()[1], re.M)
    assert heads[:4] == [guide.STEPS, guide.SKILL_ONLY, guide.FIRST_RULE,
                         "## Only with the user's word"]
    assert heads[-1] == guide.INDEX


def test_every_topic_is_in_the_index_and_every_one_in_the_index_exists():
    listed = re.findall(r"^- `([a-z-]+)`:", guide.index(), re.M)
    assert sorted(listed) == guide.topics() and len(set(listed)) == len(listed)


def test_topics_named_in_a_text_or_a_message_exist():
    code = "\n".join(path.read_text(encoding="utf-8") for path in PACKAGE.rglob("*.py"))
    named = {name for text in (everything(), code)
             for name in re.findall(r"mulebox\s+guide\s+([a-z-]+(?:\.[a-z_]+)?)`", text)}
    assert {"setup", "away", "node.unreachable"} <= named
    for name in named:
        assert guide.text_of(name)


def test_it_does_not_copy_what_the_contract_generates():
    body = parts()[1].replace(f"contract schema {contract.SCHEMA}", "contract schema")
    body = re.sub(r"^\d\. ", "", body, flags=re.M)  # the steps' own numbers
    for code, _, _ in contract.EXIT_CODES:
        if code != 3:  # 3 means stop, so it stays
            assert not re.search(rf"\b{code}\b", body.replace("2FA", ""))


def test_every_mulebox_command_it_names_exists():
    parser = build_parser()._subparsers._group_actions[0].choices
    named = set(re.findall(r"`mulebox\s+([a-z0-9][a-z0-9-]*)(?:\s+([a-z][a-z-]*))?", everything()))
    assert {"check", "wait", "doctor", "skill", "guide", "storage"} <= {name for name, _ in named}
    for name, action in named:
        assert name in parser, name
        groups = [item for item in parser[name]._actions if isinstance(item, SUBCOMMANDS)]
        if action and groups and any(item.required for item in groups):
            assert action in groups[0].choices, f"{name} {action}"


def test_no_tables_and_no_emojis():
    assert not re.search(r"^\|", everything(), re.M)
    assert everything().isascii()


def test_a_projects_own_rule_has_the_same_steps():
    """docs/agents.md's snippet for AGENTS.md: the steps word for word, and nothing much beside."""
    doc = AGENT_DOC.read_text(encoding="utf-8")
    snippet = re.search(r"```markdown\n(## Builds and tests.*?)```", doc, re.S)[1]
    assert guide.steps().split("\n\n", 1)[1].strip() in snippet
    assert "No need to load the mulebox skill" in snippet
    assert len([line for line in snippet.splitlines() if line.strip()]) <= 10


TAUGHT = (
    ("cache-pnpm", "cache-composer", "MULEBOX_CACHE_PNPM", "MULEBOX_CACHE_COMPOSER"),
    ("external", "same container path", "CI-only compose file"),
    ("same path", "node_modules"),
    ("root", "${UID}:${GID}"),
    ("every branch", "do not ssh in"),
    ("job_env",),
    ("65536", "ulimits.nofile"),
    ("steps", "usual", "percentage"),
    ("summarised", "quiet log"),
    ("30 days", "stages remain"),
    ("upgraded together",),
    ("mulebox remote revoke", "authenticator"),
)


def everything():
    """The core and every topic: all an agent can read of the skill."""
    return "\n".join([parts()[1], *(guide.text_of(topic) for topic in guide.topics())])


def everything_the_contract_says():
    terms = contract.build(ProjectConfig(project="example-app", jobs={"check": "true"},
                                         compose=("compose.yml",)), "1")
    return contract_text.render_full(terms)


@pytest.mark.parametrize("words", TAUGHT, ids=lambda words: words[0])
@pytest.mark.parametrize("read", [everything, everything_the_contract_says,
                                  lambda: AGENT_DOC.read_text(encoding="utf-8")],
                         ids=["skill", "contract", "docs"])
def test_what_agents_must_know_is_in_all_three_places(read, words):
    text = " ".join(read().split()).lower()
    for word in words:
        assert word.lower() in text


def test_no_personal_paths_or_hosts():
    text = everything().replace("127.0.0.1", "")
    assert not re.search(r"/Users/|/home/|\b\d{1,3}(\.\d{1,3}){3}\b", text)
