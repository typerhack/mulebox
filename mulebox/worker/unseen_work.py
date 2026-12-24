"""Work Docker does for a job that its figures cannot hold (docs/design.md, Job usage).

A job's cores and memory are its own processes' and its containers' (own_containers.py). Two
things run elsewhere, in Docker's own service or in a container nothing ties to the job: a
`docker build`, and a `docker run` that mounts nothing of the job's folder. What a build uses is
measured beside the job while its client runs (build_usage.py), and such a container from the
moment it appears beside its client (run_usage.py). Where they cannot be, the figures say too
little, so what was started is kept beside them (`unseen` in common/usage.py), and a job with any
of it is never judged light.

What was started is read from the command lines in the job's own control groups: the docker
client stays while a build runs, and a build Compose or `buildx bake` starts is a `docker-buildx`
process of the job as well. Looked at with every round of the worker's loop (half a second; a
second for a GitHub run). A process is read in its first two rounds, as a new one soon becomes
another program, then in every eighth, as a shell can `exec` one late. Not seen: a client gone
between two rounds (a `docker run -d` takes about 0.9 s), one that talks to Docker without its commands, and what a
GitHub run did before its first supervision round, at most 10 s.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from mulebox.common.compose import LABEL_JOB
from mulebox.common.mounts import is_within
from mulebox.common.proc import PROC
from mulebox.worker.background import Polled
from mulebox.worker.build_usage import BuildUsage
from mulebox.worker.docker import Docker
from mulebox.worker.own_containers import running
from mulebox.worker.run_usage import RunUsage

BUILD, RUN = "docker build", "docker run"
KINDS = (BUILD, RUN)
_CLIENTS = frozenset({"docker", "docker-compose", "docker-buildx"})
_GROUPS = frozenset({"buildx", "builder", "image", "container"})  # `docker image build`
_BUILDS = frozenset({"build", "bake", "b"})
_VALUED = frozenset({  # options before a subcommand that take the next word
    "-c", "--context", "-H", "--host", "-l", "--log-level", "--config", "--tlscacert", "--tlscert",
    "--tlskey", "--builder", "-f", "--file", "-p", "--project-name", "--profile", "--env-file",
    "--project-directory", "--ansi", "--progress", "--parallel"})
_SHORT_FLAGS = frozenset("ditPq")
_FLAGS = frozenset({  # options of `docker run` that take no word after them
    "-d", "-i", "-t", "-P", "-q", "--detach", "--interactive", "--tty", "--publish-all", "--quiet",
    "--rm", "--init", "--privileged", "--read-only", "--no-healthcheck", "--oom-kill-disable",
    "--sig-proxy", "--disable-content-trust", "--use-api-socket"})
_READS, _AGAIN = 2, 8
_ELSEWHERE = frozenset({"-H", "--host", "--context"})
_SYSTEM = ("unix:///var/run/docker.sock", "unix:///run/docker.sock")


def _command(words: Sequence[str]) -> list[str]:
    """`words` from its first subcommand on, the options before it left out."""
    at = 0
    while at < len(words) and words[at].startswith("-"):
        at += 2 if words[at] in _VALUED else 1
    return list(words[at:])


def _options(words: Sequence[str]) -> tuple[list[tuple[str, str]], str]:
    """The options of a `docker run` with their values, and the image they end at: what follows it is the
    container's own command and says nothing of the container."""
    found, at = [], 0
    while at < len(words) and words[at].startswith("-") and words[at] != "--":
        name, equals, value = words[at].partition("=")
        at += 1
        if not name.startswith("--") and len(name) > 2:
            if set(name[1:]) <= _SHORT_FLAGS:
                continue  # `-dit`
            name, value, equals = name[:2], words[at - 1][2:], "="  # `-v/here:/there`
        if not equals and name not in _FLAGS:
            value, at = (words[at] if at < len(words) else ""), at + 1
        found.append((name, value))
    rest = words[at + 1:] if words[at:at + 1] == ["--"] else words[at:]
    return found, rest[0] if rest else ""


def run_image(argv: Sequence[str]) -> str | None:
    """The image of a `docker run` whose container appears where run_usage.py looks; None for a
    `docker create`, started later by another command, and one given a place of its own."""
    words = _command(argv[1:])
    words = _command(words[1:]) if words[0] in _GROUPS else words
    options, image = _options(words[1:])
    placed = any(name == "--cgroup-parent" for name, _ in options)
    return image if words[0] == "run" and image and not placed else None


def _sources(options: Sequence[tuple[str, str]]) -> list[str]:
    """What a `docker run` mounts from the machine, as written; volumes' names left out."""
    found = []
    for name, value in options:
        if name in ("-v", "--volume"):
            found.append(value.split(":", 1)[0])
        elif name == "--mount":
            fields = dict(part.partition("=")[::2] for part in value.split(","))
            found.append(fields.get("source") or fields.get("src") or "")
    return [source for source in found if source.startswith(("/", "."))]


def unseen(argv: Sequence[str], cwd: Path | None = None, folder: Path | None = None) -> str | None:
    """The kind of work this command line gives Docker that no figure of the job holds, or None.
    `folder`: containers that mount something inside it are counted (own_containers.py)."""
    if not argv or os.path.basename(argv[0]) not in _CLIENTS:
        return None
    client, words = os.path.basename(argv[0]), _command(argv[1:])
    if words[:1] == ["compose"] or client == "docker-compose":
        words = _command(words[1:] if words[:1] == ["compose"] else words)
        return BUILD if words[:1] == ["build"] or "--build" in words else None
    if words and words[0] in _GROUPS:
        words = _command(words[1:])
    if not words:
        return None
    if words[0] in _BUILDS:
        return BUILD
    if client != "docker" or words[0] not in ("run", "create"):
        return None
    options, _ = _options(words[1:])
    if any(name in ("-l", "--label") and value.startswith(f"{LABEL_JOB}=")
           for name, value in options):
        return None  # a container mulebox made for the job
    base = cwd or Path("/")
    inside = folder is not None and any(
        is_within(Path(os.path.normpath(base / source)), Path(os.path.normpath(place)))
        for source in _sources(options) for place in (folder, os.path.realpath(folder)))
    return None if inside else RUN


def _pids(group: Path) -> set[str]:
    """Every process in `group` and the groups under it."""
    found: set[str] = set()
    for listing in group.rglob("cgroup.procs"):
        try:
            found.update(listing.read_text(encoding="ascii").split())
        except OSError:
            continue  # it ended meanwhile
    return found


class Watch:
    """One job's look at its own processes. `kinds` is all it has seen so far that no figure
    holds, `builds` what its docker builds used, `runs` what the containers it ran did."""

    def __init__(self, groups: Callable[[], Iterable[Path | None]],
                 folder: Callable[[], Path | None] = lambda: None, proc: Path = PROC,
                 builds: BuildUsage | None = None, runs: RunUsage | None = None,
                 docker: Docker | None = None, fresh: bool = False) -> None:
        self._groups, self._folder, self._proc = groups, folder, proc
        self._reads: dict[str, int] = {}
        self.kinds: set[str] = set()
        self.builds = builds or BuildUsage()
        asked = Polled(lambda: running(docker or Docker()))
        self.runs = runs or RunUsage(asked.value, folder, fresh=fresh)
        self._running: dict[str, str] = {}  # a `docker run` client -> its image
        self._building: dict[str, bool] = {}  # a build's client -> whether it can be measured
        self._starters: set[str] = set()  # `compose up --build`: it lives on after its build
        self._buildx = False  # Compose's builds are `docker-buildx` processes here

    def look(self) -> set[str]:
        pids = {pid for group in self._groups() if group is not None for pid in _pids(group)}
        self._reads = {pid: self._reads.get(pid, 0) for pid in pids}
        for pid, reads in self._reads.items():
            self._reads[pid] = reads + 1
            if reads >= _READS and reads % _AGAIN:
                continue
            try:
                raw = (self._proc / pid / "cmdline").read_bytes()
            except OSError:
                continue
            argv = [word.decode(errors="replace") for word in raw.split(b"\0")[:-1]]
            if not argv or os.path.basename(argv[0]) not in _CLIENTS:
                continue
            try:
                cwd = Path(os.readlink(self._proc / pid / "cwd"))
            except OSError:
                cwd = None
            kind = unseen(argv, cwd, self._folder())
            if kind == BUILD:
                self._building.setdefault(pid, self._here(pid, argv))
                if os.path.basename(argv[0]) == "docker-buildx":
                    self._buildx = True
                elif "--build" in argv:
                    self._starters.add(pid)
            elif kind == RUN:
                image = run_image(argv)
                if image is not None and self._here(pid, argv):
                    self._running[pid] = image
                else:
                    self.kinds.add(RUN)
        self._building = {pid: here for pid, here in self._building.items() if pid in pids}
        self._starters &= pids
        running = any(here and not (self._buildx and pid in self._starters)
                      for pid, here in self._building.items())
        if not self.builds.look(running) or not all(self._building.values()):
            self.kinds.add(BUILD)
        self._running = {pid: image for pid, image in self._running.items() if pid in pids}
        if not self.runs.look(self._running):
            self.kinds.add(RUN)
        return self.kinds

    def figures(self) -> tuple[dict[str, float], int]:
        """CPU seconds so far of what Docker did elsewhere, by kind, and the bytes it holds."""
        return ({BUILD: self.builds.cpu_s, RUN: self.runs.cpu_s},
                self.builds.memory + self.runs.memory)

    def _here(self, pid: str, argv: Sequence[str]) -> bool:
        """Whether a build's client talks to the system's own Docker, as far as it says: another
        one's work (rootless Docker, another machine or context) is not in the groups read."""
        words = argv[1:len(argv) - len(_command(argv[1:]))]  # Docker's own, not a container's
        if any(word.partition("=")[0] in _ELSEWHERE for word in words):
            return False  # even one that names the system's own: rare, and only said as unseen
        try:
            raw = (self._proc / pid / "environ").read_bytes()
        except OSError:
            return True
        said = dict(entry.partition(b"=")[::2] for entry in raw.split(b"\0"))
        host = said.get(b"DOCKER_HOST", b"").decode(errors="replace")
        # Compose starts its builds with both set, to the system's own (seen on a real node).
        return said.get(b"DOCKER_CONTEXT", b"") in (b"", b"default") and host in ("", *_SYSTEM)
