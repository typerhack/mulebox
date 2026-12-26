"""The `jobs:` table of `.mulebox.yml`: a job is a command, or a command with settings.

    jobs:
      check: pnpm check
      lint:
        run: pnpm lint
        setup: false       # or another command; default: the top-level `setup`
        install: false     # the same for the top-level `install`
        download: false    # the same for the top-level `download`
        compose: false     # no containers for this job; default: the top-level `compose`
      e2e:
        run: pnpm e2e
        ports: [vite]      # a free port for a process of the job itself, MULEBOX_PORT_VITE

A plain string is a job with the defaults, so a file without settings means what it always
did. `setup` and the compose file list already go with every job, so those are only what the
client sends (`for_job`). The names of `ports:` travel the way the compose list does, inside the
job's `env`; the worker takes them out, and chooses the ports (runspec.py, ports.py).

A compose port's variable always ends in the container port (compose_file.py), so a name that
ends in a number is refused: it could say the same thing as a port of a service.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from typing import Any

from mulebox.common import env_rules, job_size, keep_files, related_jobs, shards
from mulebox.common.config_reader import Reader

PORT_PREFIX = "MULEBOX_PORT_"
HOST_PORTS_KEY = "MULEBOX_HOST_PORTS"
NO_SETUP = ""
_PORT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
_LIKE_A_SERVICE_PORT = re.compile(r"[_-]\d+([_-]udp)?$", re.IGNORECASE)
_SEPARATOR = ","
# An install that runs in a container (`docker compose exec api composer install`) cannot run in a
# job with no containers; such a job does not inherit it (issue #3).
_IN_A_CONTAINER = re.compile(r"\bdocker(?:-compose\b|\s+(?:compose|exec|run)\b)")


@dataclass(frozen=True)
class JobOptions:
    setup: str | None = None  # None: the top-level setup; NO_SETUP: none
    install: str | None = None  # the same
    download: str | None = None  # the same
    compose: bool = True
    ports: tuple[str, ...] = ()
    stuck_after_min: int | None = None  # None: the top-level one
    tests: str | None = None  # None: the top-level one (tests_mode)
    size: dict[str, float] | None = None  # None: the top-level one (job_size.py)
    keep: tuple[str, ...] | None = None  # None: the top-level one (keep_files.py)
    shards: shards.Shards = ()  # named groups run side by side (common/shards.py)
    narrows: str | None = None  # the full job this one stands in for (common/related_jobs.py)
    full_when: tuple[str, ...] = ()  # paths whose change runs the full job instead
    base: str | None = None  # the branch a related run counts the change from; None: the default


MAX_STUCK_AFTER_MIN = 24 * 60


def stuck_after(reader: Reader) -> int | None:
    """`stuck_after_min:`, minutes a job may do nothing before it looks stuck; None if unset.
    It only ever raises the node's limit (common/stuck.py)."""
    if "stuck_after_min" not in reader.data:
        return None
    return reader.integer("stuck_after_min", 0, 1, MAX_STUCK_AFTER_MIN)


def size_of(reader: Reader) -> dict[str, float] | None:
    """`size:`, the cores and memory a job needs (common/job_size.py); None if unset."""
    if "size" not in reader.data:
        return None
    reader.seen.add("size")
    try:
        return job_size.checked(reader.data["size"])
    except ValueError as exc:
        reader.fail("size", str(exc).removeprefix("size ").removeprefix("size."))


TESTS_MODES = {True: "auto", False: "off", "auto": "auto", "required": "required"}


def tests_mode(reader: Reader) -> str | None:
    """`tests:`: whether a pass is held to its test count (docs/design.md, Proof that tests ran):
    true (the default, when a runner's summary shows), false, or required; None if unset."""
    if "tests" not in reader.data:
        return None
    reader.seen.add("tests")
    value = reader.data["tests"]
    if not isinstance(value, (bool, str)) or value not in TESTS_MODES:
        reader.fail("tests", "must be true, false or required")
    return TESTS_MODES[value]


def port_problem(name: str) -> str | None:
    """Why `name` cannot be a job's port, or None."""
    if not _PORT_NAME.fullmatch(name):
        return "must start with a letter and hold only letters, digits, - and _"
    if _LIKE_A_SERVICE_PORT.search(name):
        return "must not end in a port number, which could clash with a compose service's port"
    return None


def port_variable(name: str) -> str:
    return PORT_PREFIX + name.upper().replace("-", "_")


def join_ports(names: tuple[str, ...]) -> str:
    return _SEPARATOR.join(names)


def split_ports(value: str) -> tuple[str, ...]:
    return tuple(name for name in value.split(_SEPARATOR) if name)


def _ports(entry: Reader) -> tuple[str, ...]:
    names = entry.strings("ports")
    for index, name in enumerate(names):
        problem = port_problem(name)
        if problem:
            entry.fail(f"ports[{index}]", problem)
    variables = [port_variable(name) for name in names]
    if len(set(variables)) < len(variables):
        entry.fail("ports", "names the same port twice")
    return names


def _line(entry: Reader, name: str) -> str | None:
    if entry.get(name, None) is False:
        return NO_SETUP
    return entry.text(name, None)


def read_jobs(reader: Reader) -> tuple[dict[str, str], dict[str, JobOptions]]:
    """(job name -> command, job name -> settings of the jobs that have any)."""
    sub = reader.table("jobs", required=True)
    commands: dict[str, str] = {}
    options: dict[str, JobOptions] = {}
    for name in sub.data:
        if not isinstance(name, str) or not name.strip():
            sub.fail_at("jobs", f"keys must be non-empty strings, got {name!r}")
        if not isinstance(sub.data[name], dict):
            commands[name] = sub.text(name)
            continue
        entry = sub.table(name)
        groups = shards.from_config(entry)
        if groups and "run" in entry.data:
            entry.fail("run", "cannot be set beside shards; each shard has its own command")
        commands[name] = shards.joined(groups) if groups else entry.text("run")
        narrows, full_when, base = related_jobs.from_config(entry)
        if groups and narrows:
            entry.fail("narrows", "cannot be set beside shards")
        options[name] = JobOptions(setup=_line(entry, "setup"), install=_line(entry, "install"),
                                   download=_line(entry, "download"),
                                   compose=entry.boolean("compose", True), ports=_ports(entry),
                                   stuck_after_min=stuck_after(entry), tests=tests_mode(entry),
                                   size=size_of(entry), keep=keep_files.from_config(entry),
                                   shards=groups, narrows=narrows, full_when=full_when,
                                   base=base)
        entry.finish()
    if "check" not in commands:
        reader.fail("jobs", "must define a 'check' job")
    related_jobs.check_all(reader, commands, options)
    return commands, options


# `mulebox run --bare`: the command alone, with no containers, install or setup (issue #5).
BARE = JobOptions(setup=NO_SETUP, install=NO_SETUP, download=NO_SETUP, compose=False)


def for_job(project: Any, name: str | None,
            options: JobOptions | None = None) -> tuple[Any, list[str]]:
    """(`project` as job `name` sees it, the `env:` entries it cannot have); None is `mulebox
    run`, and `options` stand in for the job's own (BARE). A job without containers has no
    compose port, and a job has none of another job's `ports:`: an entry built on one goes,
    not the whole job."""
    options = options or project.job_options.get(name, JobOptions())
    setup = project.setup if options.setup is None else options.setup or None
    install = project.install if options.install is None else options.install or None
    download = project.download if options.download is None else options.download or None
    files = project.compose if options.compose else ()
    if options.install is None and not files and install and _IN_A_CONTAINER.search(install):
        install = None
    own = {port_variable(port) for port in options.ports}
    others = {port_variable(port) for job in project.job_options.values() for port in job.ports}

    def gone(used: str) -> bool:
        if used in own:
            return False
        return used in others or bool(project.compose and not files
                                      and used.startswith(PORT_PREFIX))

    env, dropped = env_rules.without(project.env, gone)
    stuck = project.stuck_after_min if options.stuck_after_min is None else options.stuck_after_min
    tests = project.tests if options.tests is None else options.tests
    size = project.size if options.size is None else options.size
    keep = project.keep if options.keep is None else options.keep
    return dataclasses.replace(project, setup=setup, install=install, download=download,
                               compose=files, env=env,
                               host_ports=options.ports, stuck_after_min=stuck, tests=tests,
                               size=size, keep=keep), dropped
