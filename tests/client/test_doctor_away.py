"""`mulebox doctor` away from home: what the owner has yet to allow, and what the walls of a job sent
from away refuse in the compose files, said before a job is sent (client/doctor_away.py)."""

import re

import pytest

from mulebox import cli
from mulebox.client import compose_check, doctor_away, remote, skill_install
from mulebox.common.config import load_project_config
from mulebox.common.protocol import MessageType
from mulebox.common.relay_call import RelayRefused

ALLOWED = {"device": "alice-laptop", "projects": ["example-app"], "compose": ["example-app"],
           "at_node": "http://127.0.0.1:8091"}
COMPOSE = "project: example-app\ncompose: [docker/ci.yml]\njobs:\n  check: x\n"
PLAIN = "services:\n  db:\n    image: mysql:8\n  web:\n    image: ghcr.io/x/web:1\n"


@pytest.fixture
def project(make_repo, monkeypatch, tmp_path):
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv(skill_install.ENV_FOLDER, raising=False)
    root = make_repo(tracked={".mulebox.yml": COMPOSE, "docker/ci.yml": PLAIN})
    monkeypatch.chdir(root)
    return root


@pytest.mark.parametrize("away, says", [
    (ALLOWED, []),
    ({**ALLOWED, "compose": []}, [
        "--device alice-laptop --compose-on example-app", '"Compose from away"',
        "http://127.0.0.1:8091/#/remote"]),
    ({**ALLOWED, "compose": [], "remote_page": True}, ["From here: `mulebox dashboard open`"]),
    ({**ALLOWED, "projects": [], "compose": [], "asks": True}, [
        "jobs of example-app are refused from away: `mulebox remote ask` gives the question",
        "compose jobs of example-app are refused", "waits 10 minutes for their answer"]),
    ({"projects": [], "compose": []}, [  # a node that says no more than its lists
        "`mulebox check --code <code>`", "--compose-on example-app"])])
def test_doctor_says_what_the_owner_has_to_allow(fake, project, capsys, monkeypatch, away, says):
    fake.scenario(away=away)
    ask = remote.Remote.call

    def call(self, message, *args, **more):
        if message.type in (MessageType.REACH, MessageType.USAGE):
            raise RelayRefused("not from away", error_code="remote.not_allowed")
        return ask(self, message, *args, **more)

    monkeypatch.setattr(remote.Remote, "call", call)
    cli.main(["doctor"])
    out = capsys.readouterr().out
    assert "through the relay" in out and "registry" not in out
    assert bool(says) == bool(re.search(r"warn +away", out)) and all(text in out for text in says)


def test_at_home_nothing_is_said_and_an_apple_project_is_told_it_stays_there(project):
    app = load_project_config(project / ".mulebox.yml")
    assert doctor_away.findings(app, {"workers": []}, project) == []
    (project / "mac.yml").write_text("project: example-app\nos: macos\njobs:\n  check: x\n")
    found = doctor_away.findings(load_project_config(project / "mac.yml"), {"away": ALLOWED}, project)
    assert [f.level for f in found] == ["ok", "warn"] and "macOS" in found[1].text


def walls(project, text, builds=True):
    (project / "docker" / "ci.yml").write_text(text)
    return " ".join(f"{f.level} {f.text}" for f in compose_check.away_findings(
        ("docker/ci.yml",), project, builds))


@pytest.mark.parametrize("service, says", [
    ("network_mode: bridge", "service app has `network_mode: bridge`"),
    ("extra_hosts: ['node:host-gateway']", "host-gateway"),
    ("volumes: ['~/.ssh:/keys:ro']", "outside the project"),
    ("volumes: ['/srv/data:/data:ro']", "mounts /srv/data"),
    ("env_file: ../../other/.env", "reads env_file"),
    ("build: {context: .., dockerfile_inline: FROM x}", "Dockerfile inline"),
    ("build: https://example.com/repo.git", "not a folder of the checkout"),
    ("build: ../..", "outside the project"),
])
def test_what_the_walls_refuse_is_a_warning_with_its_fix(project, service, says):
    said = walls(project, f"services:\n  app:\n    image: x\n    {service}\n")
    assert said.startswith("warn ") and says in said and "Fix: " in said


def test_every_problem_is_said_at_once_each_fix_once(project):
    said = walls(project, "services:\n  a:\n    image: 192.168.1.50:5000/x\n  b:\n    build: ..\n"
                          "  c:\n    image: x\n    network_mode: bridge\n  d:\n    image: x\n"
                          "    pid: service:c\n", builds=False)
    assert said.count("Fix: ") == 3 and said.count("send it at home, or change") == 1
    assert "service a pulls from 192.168.1.50" in said and "mulebox setup <node>" in said
    assert "network_mode: bridge" in said and "pid: service:c" in said


@pytest.mark.parametrize("text", [
    PLAIN,
    "services:\n  db:\n    image: x\n  web:\n    network_mode: service:db\n    build: ..\n"
    "    env_file: [ci.env]\n    volumes: ['../src:/app', '/etc/timezone:/etc/timezone:ro', "
    "'${MULEBOX_CACHE_NPM}:/npm']\n",
    "services:\n  app:\n    image: x\n    network_mode: host\n",  # refused at home too: said there
    "services: [nonsense",
])
def test_what_the_walls_take_or_another_line_says_is_not_warned_of(project, text):
    assert walls(project, text) == ""
