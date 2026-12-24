"""A sealed `mulebox-gate` job asks through its round's folder (runners/place_gate.py,
gate_helper.py, place_bridge.decide, client/passed_sealed.py; M34.4)."""

import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from mulebox.client import passed_commands
from mulebox.common import gate_files
from mulebox.common.config import load_project_config
from mulebox.common.protocol import Message, MessageType
from mulebox.runners import gate_helper, hooks, layout, place_bridge, place_gate

from .test_place_parts import REPO, place_folder, request, run_hook

TREE = "a" * 64
GOOD = {"project": "example-app", "job": "check", "argv": ["bash", "-c", "echo ok"],
        "tree": TREE}


class Link:
    def __init__(self, passed=True):
        self.calls, self.passed = [], passed

    def call(self, msg):
        self.calls.append(msg)
        return Message(type=MessageType.PASSED_OK, request_id=msg.request_id,
                       body={"passed": self.passed, "why": "these files passed the full job",
                             "job_id": "j-1"})


def put(io_dir, n, body):
    (io_dir / gate_files.question_name(n)).write_text(
        body if isinstance(body, str) else json.dumps(body))


def answered(io_dir, n):
    path = io_dir / gate_files.answer_name(n)
    return json.loads(path.read_text()) if path.exists() else None


def serve(paths, io_dir, link, project="example-app", rounds=1, **extra):
    """`rounds` looks over the folder, then the round ends."""
    waits = []
    return place_gate.serve(io_dir, meta={"caches_of": project} if project else {},
                            place="place-1", link=link, paths=paths,
                            ended=lambda: len(waits) >= rounds, wait=waits.append, **extra)


def test_a_question_for_its_project_is_asked_through_the_node(paths):
    _, io_dir = place_folder(paths)
    put(io_dir, 1, GOOD)
    link = Link()
    assert serve(paths, io_dir, link) == 1
    assert link.calls[0].type is MessageType.PASSED and link.calls[0].body == GOOD
    assert answered(io_dir, 1) == {"passed": True, "why": "these files passed the full job"}


def test_the_node_names_the_round_s_reservation_and_the_job_cannot(paths):
    """Which row asked comes from the node, never from the question (M33.14)."""
    _, io_dir = place_folder(paths)
    put(io_dir, 1, GOOD)
    put(io_dir, 2, {**GOOD, "reservation": "gh-another-job"})
    link = Link()
    serve(paths, io_dir, link, reservation="gh-the-round")
    assert [c.body for c in link.calls] == [{**GOOD, "reservation": "gh-the-round"}]
    assert answered(io_dir, 2)["passed"] is False


def test_another_project_or_none_named_is_no_without_asking(paths):
    _, io_dir = place_folder(paths)
    put(io_dir, 1, {**GOOD, "project": "other-app"})
    link = Link()
    serve(paths, io_dir, link)
    assert answered(io_dir, 1)["passed"] is False and not link.calls
    put(io_dir, 2, GOOD)
    serve(paths, io_dir, link, project=None)
    assert "mulebox runner caches place-1 --project" in answered(io_dir, 2)["why"]
    assert not link.calls


@pytest.mark.parametrize("bad, why", [
    ("x" * (gate_files.QUESTION_BYTES + 1), "over 64 KiB"),
    ("{not json", "not JSON"),
    ({**GOOD, "secret": "x"}, "fields"),
    ({"project": "example-app"}, "fields"),
    ({**GOOD, "env": {"a": {"b": {"c": {"d": 1}}}}}, "not a `passed` request"),
    ('{"project": "example-app", "job": "check", "tree": "%s", "argv": %s}'
     % (TREE, "[" * 600 + "]" * 600), "not a `passed` request"),
])
def test_bad_questions_are_refused(paths, bad, why):
    _, io_dir = place_folder(paths)
    put(io_dir, 1, bad)
    link = Link()
    serve(paths, io_dir, link)
    assert answered(io_dir, 1)["passed"] is False and why in answered(io_dir, 1)["why"]
    assert not link.calls


def test_a_fifo_or_a_link_is_refused_without_blocking(paths, tmp_path):
    _, io_dir = place_folder(paths)
    os.mkfifo(io_dir / gate_files.question_name(1))
    secret = tmp_path / "secret.json"
    secret.write_text(json.dumps(GOOD))
    os.symlink(secret, io_dir / gate_files.question_name(2))
    link = Link()
    done = threading.Thread(target=serve, args=(paths, io_dir, link))
    done.start()
    done.join(timeout=10)
    assert not done.is_alive() and not link.calls
    assert "not a regular file" in answered(io_dir, 1)["why"]
    assert "not a regular file" in answered(io_dir, 2)["why"]


def test_four_questions_a_round_and_never_a_fifth(paths):
    _, io_dir = place_folder(paths)
    for n in range(1, 6):
        put(io_dir, n, GOOD)
    link = Link()
    assert serve(paths, io_dir, link, rounds=10) == 4
    assert len(link.calls) == 4 and answered(io_dir, 5) is None


def test_a_round_that_ended_answers_nothing(paths):
    _, io_dir = place_folder(paths)
    put(io_dir, 1, GOOD)
    assert place_gate.serve(io_dir, meta={"caches_of": "example-app"}, place="place-1",
                            link=Link(), paths=paths, ended=lambda: True,
                            wait=lambda s: None) == 0
    assert answered(io_dir, 1) is None


class FakePlace:
    def __init__(self, folder, paths, link, may_ask=True):
        self.folder, self.paths, self.link, self.worker = folder, paths, link, "build-1"
        self.name, self.handed_over = folder.name, False
        self.mirror_gen, self.gh = None, None  # no checkout copy (M23.14)
        self.unanswered = "mulebox-place-place-1-abcd1234" if may_ask else None


def decide(paths, monkeypatch, job, may_ask=True):
    folder, io_dir = place_folder(paths)
    layout.write_meta(paths, folder, {**layout.read_meta(folder), "caches_of": "example-app"})
    monkeypatch.setattr(place_bridge, "handle", lambda *a, **k: (True, "granted", False))
    served = []
    monkeypatch.setattr(place_gate, "serve", lambda io, **kw: served.append(kw))
    place = FakePlace(folder, paths, Link(), may_ask)
    place_bridge.decide(place, {**request(), "GITHUB_JOB": job}, io_dir, threading.Event())
    return json.loads((io_dir / "answer.json").read_text()), [kw["meta"] for kw in served], served


def test_only_a_job_let_in_as_mulebox_gate_may_ask(paths, monkeypatch):
    said, served, kw = decide(paths, monkeypatch, "mulebox-gate")
    assert said["ok"] is True and said[gate_files.ADMITTED] is True
    assert served == [{"repo": REPO, "actors": ["alice"], "isolated": True,
                       "caches_of": "example-app"}]
    # The key the round's slot was reserved under (place_bridge.job_env), for which row asked.
    assert kw[0]["reservation"] == place_bridge.job_env(
        {**request(), "GITHUB_JOB": "mulebox-gate"}, Path("io"), "place-1")[hooks.KEY_ENV]


def test_another_job_or_a_round_the_node_cannot_vouch_for_may_not(paths, monkeypatch):
    said, served, _ = decide(paths, monkeypatch, "tests")
    assert gate_files.ADMITTED not in said and served == []
    shutil.rmtree(paths.runners / "place-1")
    said, served, _ = decide(paths, monkeypatch, "mulebox-gate", may_ask=False)
    assert gate_files.ADMITTED not in said and served == []


def test_the_hook_puts_the_helper_on_path_only_when_the_node_answers(tmp_path):
    for said, expected in (({"ok": True, "message": "", gate_files.ADMITTED: True},
                            "/mulebox-hooks/gate/bin\n"), ({"ok": True, "message": ""}, "")):
        folder = tmp_path / ("yes" if expected else "no")
        folder.mkdir()
        github_path = folder / "path"
        github_path.write_text("")
        proc, _ = run_hook(folder, said, {"GITHUB_PATH": str(github_path)})
        assert proc.returncode == 0 and github_path.read_text() == expected


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com",
                        "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com"})


def checkout(tmp_path, name, outside_link=False):
    repo = tmp_path / name
    repo.mkdir()
    (repo / ".mulebox.yml").write_text("project: example-app\nexclude: [skipped.txt]\n"
                                       "jobs:\n  check: echo ok\n")
    (repo / "a.py").write_text("x = 1\n")
    if outside_link:
        (repo / "out").symlink_to("/etc/hostname")  # left out of a job: a no on both sides
        (repo / "skipped.txt").write_text("tracked, excluded\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    return repo


def ask_sealed(helper, hooks, repo, io_dir, tmp_path):
    """The helper's `mulebox passed`, run as the container runs it (`python3 -I`)."""
    output = tmp_path / f"output-{repo.name}"
    ask = tmp_path / "ask.py"
    ask.write_text((helper / "ask.py").read_text().replace(gate_files.HOOKS_MOUNT, str(hooks)))
    proc = subprocess.run([sys.executable, "-I", str(ask), "passed"], cwd=repo,
                          capture_output=True, text=True, timeout=60,
                          env={"PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(output),
                               "MULEBOX_GATE_IO": str(io_dir), "HOME": str(tmp_path)})
    assert proc.returncode == 0, proc.stderr
    return proc.stderr, output.read_text()


def test_the_helper_asks_what_a_host_runner_asks(paths, tmp_path, monkeypatch):
    """The built helper against a fake node answering in the round's folder: its question is
    the host's, its no for a link outside the host's, and GitHub's output gets the answer."""
    for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"):
        monkeypatch.delenv(name, raising=False)  # under CI the host would add a run_url
    folder, io_dir = place_folder(paths)
    hooks = folder / "hooks"
    hooks.mkdir()
    helper = gate_helper.write(paths, hooks)
    stamp = (helper / gate_helper.STAMP).stat().st_mtime_ns
    assert gate_helper.write(paths, hooks) == helper  # unchanged mulebox: not built again
    assert (helper / gate_helper.STAMP).stat().st_mtime_ns == stamp
    assert not list(helper.rglob("*.so"))
    assert all(p.stat().st_mode & 0o005 == 0o005 for p in [helper, *helper.rglob("*")]
               if p.is_dir()), "the container's user reads and enters every folder"
    (io_dir / "answer.json").write_text(json.dumps({"ok": True, gate_files.ADMITTED: True}))
    link = Link()
    stop = threading.Event()
    node = threading.Thread(target=place_gate.serve, args=(io_dir,), kwargs=dict(
        meta={"caches_of": "example-app"}, place="place-1", link=link, paths=paths,
        ended=stop.is_set, wait=stop.wait))
    node.start()
    clean, linked = checkout(tmp_path, "clean"), checkout(tmp_path, "linked", outside_link=True)
    try:
        said, output = ask_sealed(helper, hooks, clean, io_dir, tmp_path)
        said_linked, output_linked = ask_sealed(helper, hooks, linked, io_dir, tmp_path)
    finally:
        stop.set()
        node.join(timeout=10)
    assert "passed check: yes" in said and output == "passed=true\n"
    host, why = passed_commands.question(load_project_config(clean / ".mulebox.yml"), "check",
                                         clean)
    assert why == "" and [c.body for c in link.calls] == [host]
    _, host_why = passed_commands.question(load_project_config(linked / ".mulebox.yml"),
                                           "check", linked)
    assert host_why and host_why in said_linked and output_linked == "passed=false\n"


def test_the_helper_says_no_when_not_let_in_or_out_of_questions(tmp_path, monkeypatch):
    from mulebox.client import passed_sealed
    call = passed_sealed.file_call(tmp_path, wait_s=0.0)
    with pytest.raises(passed_sealed.NoAnswer, match="not let in"):
        call(GOOD)
    (tmp_path / "answer.json").write_text(json.dumps({"ok": True, gate_files.ADMITTED: True}))
    with pytest.raises(passed_sealed.NoAnswer, match="no answer in 30 s"):
        call(GOOD)
    for n in range(2, gate_files.QUESTIONS + 1):
        put(tmp_path, n, GOOD)
    with pytest.raises(passed_sealed.NoAnswer, match="4 questions already"):
        call(GOOD)
    assert json.loads((tmp_path / gate_files.question_name(1)).read_text()) == GOOD
    assert not [p for p in Path(tmp_path).iterdir() if p.name.endswith(".tmp")]


def test_a_number_taken_meanwhile_is_never_overwritten(tmp_path, monkeypatch):
    from mulebox.client import passed_sealed
    (tmp_path / "answer.json").write_text(json.dumps({"ok": True, gate_files.ADMITTED: True}))
    put(tmp_path, 1, {"theirs": True})
    with pytest.raises(passed_sealed.NoAnswer, match="no answer"):
        passed_sealed.file_call(tmp_path, wait_s=0.0)(GOOD)
    assert json.loads((tmp_path / gate_files.question_name(1)).read_text()) == {"theirs": True}
    assert json.loads((tmp_path / gate_files.question_name(2)).read_text()) == GOOD


def test_a_fifo_as_the_request_or_event_never_blocks(tmp_path):
    from mulebox.runners import guard
    os.mkfifo(tmp_path / "request.json")
    os.mkfifo(tmp_path / "event.json")
    found = []
    reader = threading.Thread(target=lambda: found.extend([
        place_bridge.read_request(tmp_path), guard.read_event(str(tmp_path / "event.json"))]))
    reader.start()
    reader.join(timeout=10)
    assert not reader.is_alive() and found == [None, None]
