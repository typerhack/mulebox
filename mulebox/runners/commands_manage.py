"""CLI subcommands for runner management (docs/interfaces-m3.md, Runner management).

On the node (the token is read from stdin, or prompted without echo on a TTY):

    mulebox runner add --repo <owner/repo> --actors a,b [--labels a,b] [--name N]
    mulebox runner add --isolated --repo <owner/repo> --actors a,b [--labels a,b] [--name N]
        (no token: the node's `gh`, an admin of the repository, makes a one-job runner per job)
    mulebox runner list
    mulebox runner remove <name> | --repo <owner/repo> [--name N]
    mulebox runner caches <name> --project <project> [--only cache-npm,...] | --off
    mulebox runner size <name> --cores N [--memory 8GB] | --off   (runner_size.py)

On the dev machine (the token comes from `gh`, the command runs on the coordinator over ssh):

    mulebox runner register --repo <owner/repo> [--labels a,b] [--name N] [--actors a,b]
        [--isolated]  (a fresh container per job; the only way for a public repository)
    mulebox runner unregister --repo <owner/repo> [--name N]

Exit codes: 0 done, 1 runner operation failed, 2 usage or config error, 3 node
unreachable, 4 remote command or `gh` failed.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Callable

from mulebox.client import report
from mulebox.common import job_size, off_mark, package_cache
from mulebox.common.config import ConfigError, load_client_config, load_node_config
from mulebox.common import error_report
from mulebox.common.errors import MuleboxError
from mulebox.common.ssh import RemoteTimeout, SSHUnavailable
from mulebox.runners import commands_mirror, runner_size
from mulebox.runners.names import RunnerUsageError, default_name, parse_actors, parse_labels

EXIT_FAILED = 1
Handler = Callable[[argparse.Namespace], int]
_TOKENS: list[str] = []  # tokens read in this process, redacted from every error


def register(sub: argparse._SubParsersAction) -> None:
    """Add the subcommands. Each sets func=handler(args) -> int."""
    runner = sub.add_parser("runner", help="manage GitHub Actions runners")
    actions = runner.add_subparsers(dest="runner_command", metavar="<action>", required=True)

    add = actions.add_parser("add", help="add a runner on this node (token on stdin)")
    _options(add, labels=True, config=True)
    _isolated(add)
    _size(add)
    add.set_defaults(func=_guarded(_add))

    listing = actions.add_parser("list", help="list the runners on this node")
    listing.add_argument("--config", help="node config file")
    listing.set_defaults(func=_guarded(_list))

    remove = actions.add_parser("remove", help="remove a runner (removal token on stdin)")
    remove.add_argument("runner", nargs="?", help="runner name")
    remove.add_argument("--repo", help="remove this repository's only runner (owner/name)")
    remove.add_argument("--name", help="runner name (same as the positional argument)")
    remove.add_argument("--config", help="node config file")
    remove.set_defaults(func=_guarded(_remove))

    shared = actions.add_parser(
        "caches", help="let a runner use a project's package caches, as its mulebox jobs do")
    shared.add_argument("runner", help="runner name (see `mulebox runner list`)")
    shared.add_argument("--project", help="the project name in .mulebox.yml")
    shared.add_argument("--only", help=f"comma-separated caches (default all: {','.join(package_cache.CAPABILITIES)})")
    shared.add_argument("--off", action="store_true", help="stop sharing")
    shared.add_argument("--config", help="node config file")
    shared.set_defaults(func=_guarded(_caches))

    sized = actions.add_parser("size", help="the cores and memory a runner's run counts as")
    sized.add_argument("runner", help="runner name (see `mulebox runner list`)")
    _size(sized)
    sized.add_argument("--off", action="store_true", help="count a run as one slot again")
    sized.add_argument("--config", help="node config file")
    sized.set_defaults(func=_guarded(_sized))

    moded = actions.add_parser("mode", help="how a host runner takes GitHub's jobs: listen, "
                                            "jit or once (runner_mode.py)")
    moded.add_argument("runner", help="runner name (see `mulebox runner list`)")
    moded.add_argument("mode", choices=("listen", "jit", "once"))
    moded.add_argument("--config", help="node config file")
    moded.set_defaults(func=_guarded(_moded))
    commands_mirror.register(actions, _guarded)  # `runner mirror list|reset` (M23.14)

    reg = actions.add_parser("register", help="from the dev machine: add a runner for a repo")
    _options(reg, labels=True, config=False)
    _isolated(reg)
    _size(reg)
    reg.set_defaults(func=_guarded(_register))

    unreg = actions.add_parser("unregister", help="from the dev machine: remove a repo's runner")
    _options(unreg, labels=False, config=False)
    unreg.set_defaults(func=_guarded(_unregister))


def _options(parser: argparse.ArgumentParser, *, labels: bool, config: bool) -> None:
    parser.add_argument("--repo", required=True, help="GitHub repository, owner/name")
    parser.add_argument("--name", help="runner name (default <node>-<repo name>)")
    if labels:
        parser.add_argument("--labels", help="comma-separated labels (default mulebox)")
        parser.add_argument(
            "--actors", help="comma-separated GitHub accounts whose runs it takes; others are "
            "refused before anything runs (register: default the account `gh` is signed in as)")
    if config:
        parser.add_argument("--config", help="node config file")


def _size(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--cores", type=float, help="cores one run counts as on its node "
                        "(default one slot's share)")
    parser.add_argument("--memory", help='memory one run counts as, such as "8GB"')


def _isolated(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--isolated", action="store_true", help="run each job in a fresh, confined container "
        "(needs Docker, and the node's `gh` signed in as an admin of the repository)")
    parser.add_argument(
        "--count", type=int, default=1, help="isolated: how many jobs it runs at once "
        "(default 1); run again with a larger count to grow an existing one")


def _guarded(handler: Handler) -> Handler:
    def run(args: argparse.Namespace) -> int:
        from mulebox.runners.github import GitHubError

        try:
            return handler(args)
        except KeyboardInterrupt:
            return report.EXIT_CANCELLED
        except (ConfigError, RunnerUsageError) as exc:
            return _fail(exc, report.EXIT_USAGE)
        except (SSHUnavailable, RemoteTimeout) as exc:
            return _fail(exc, report.EXIT_UNREACHABLE)
        except GitHubError as exc:
            return _fail(exc, report.EXIT_REMOTE)
        except MuleboxError as exc:
            return _fail(exc, EXIT_FAILED)

    return run


def _fail(exc: Exception, code: int) -> int:
    return error_report.report(exc, exit_code=code, default_code="runner.failed",
                               secrets=_TOKENS)


def read_token(prompt: str) -> str:
    """One token line from stdin; prompted without echo when stdin is a terminal."""
    token = getpass.getpass(prompt) if sys.stdin.isatty() else sys.stdin.readline()
    token = token.strip()
    if not token:
        raise RunnerUsageError(
            "no token on stdin; pipe it in, e.g. from `gh api -X POST "
            "repos/<owner/repo>/actions/runners/registration-token --jq .token`")
    _TOKENS.append(token)
    return token


def _machine(args: argparse.Namespace):
    from mulebox.runners.manage import Machine
    from mulebox.worker.paths import NodePaths

    node = load_node_config(getattr(args, "config", None))
    return Machine(NodePaths.from_config(node.roots), node.name,
                   say=lambda text: print(text, flush=True))


def _add(args: argparse.Namespace) -> int:
    from mulebox.runners import manage

    off_mark.refuse_change("adding a runner")  # before the token is asked for
    machine = _machine(args)
    name = args.name or default_name(machine.node, args.repo)
    labels = parse_labels(args.labels)
    if not args.actors:
        raise RunnerUsageError("name the GitHub accounts whose runs it takes, --actors alice "
                               "(`runner register` fills in the account `gh` is signed in as)")
    actors = parse_actors(args.actors)
    size = runner_size.asked(args.cores, args.memory)
    token = None if args.isolated else read_token("GitHub runner registration token: ")
    with off_mark.changing("adding a runner"):
        if args.isolated:
            from mulebox.runners import place_manage

            place_manage.add_isolated(machine, args.repo, name=name, labels=labels, actors=actors,
                                      count=args.count)
        else:
            manage.add(machine, args.repo, token, name=name, labels=labels, actors=actors)
    if size:
        runner_size.store(machine.paths, name, size)
    return 0


def _sized(args: argparse.Namespace) -> int:
    size = runner_size.asked(args.cores, args.memory)
    if args.off == bool(size):
        raise RunnerUsageError("give --cores and or --memory, or --off")
    runner_size.store(_machine(args).paths, args.runner, size)
    print(f"runner {args.runner}: " + (f"a run counts as {job_size.words(size)} from its next "
                                       "run" if size else "a run counts as one slot again"))
    return 0


def _moded(args: argparse.Namespace) -> int:
    from mulebox.runners import runner_mode

    m = _machine(args)
    with off_mark.changing("changing a runner's mode"):
        runner_mode.set_mode(m.paths, args.runner, args.mode, m.services)
    if args.mode == runner_mode.LISTEN:
        print(f"runner {args.runner}: listens to GitHub all the time; a run waits for a slot "
              "in its hook, where GitHub's time limit counts the wait")
    elif args.mode == runner_mode.JIT:
        print(f"runner {args.runner}: mode jit, its service stopped: a run waits in GitHub's "
              "queue, where its time limit does not count, and gets a runner of its own once "
              "the line has room")
    else:
        print(f"runner {args.runner}: mode once, its service stopped: a run waits in GitHub's "
              "queue, where its time limit does not count, and the runner takes one job "
              "(`run.sh --once`) once the line has room. GitHub warns `--once` is going away; "
              "if a round fails, the runner listens again and the worker's log says why")
    return 0


def _list(args: argparse.Namespace) -> int:
    from mulebox.runners import manage

    rows = manage.list_runners(_machine(args))
    if not rows:
        print("no runners")
        return 0
    print(f"{'NAME':<32} {'REPO':<40} {'SERVICE':<10} JOB")
    for row in rows:
        print(f"{row.name:<32} {row.repo:<40} {row.state:<10} "
              f"{'busy' if row.busy else 'idle'}")
    return 0


def _remove(args: argparse.Namespace) -> int:
    from mulebox.runners import manage

    machine = _machine(args)
    if args.runner and args.name and args.runner != args.name:
        raise RunnerUsageError("two different runner names given")
    name = args.runner or args.name
    if name is None and args.repo is None:
        raise RunnerUsageError("name the runner, or give --repo")
    if name is None:
        name = manage.find_by_repo(machine, args.repo)
    elif args.repo is not None:
        manage.check_runner_repo(machine, name, args.repo)
    from mulebox.runners import place_manage

    if place_manage.is_isolated(machine, name):
        place_manage.remove_isolated(machine, name)
        return 0
    token = read_token("GitHub runner removal token: ")
    manage.remove(machine, name, token)
    return 0


def _caches(args: argparse.Namespace) -> int:
    from mulebox.runners import place_manage, runner_caches

    if args.off == bool(args.project):
        raise RunnerUsageError("give --project <name>, or --off")
    tools = [t.strip() for t in (args.only or "").split(",") if t.strip()]
    with off_mark.changing("restarting a runner"):
        env = runner_caches.share(_machine(args), args.runner, None if args.off else args.project, tools)
    for name, value in env.items():
        print(f"{name}={value}")
    if place_manage.is_isolated(_machine(args), args.runner):
        print(f"isolated runner {args.runner}: " + (
            "it names no project now" if args.off else
            f"its mulebox-gate job asks about {args.project}; its containers get no cache"))
        return 0
    print(f"runner {args.runner} restarted; " + (
        "it no longer uses mulebox's caches" if args.off else
        f"its jobs now use {args.project}'s caches"))
    return 0


def _register(args: argparse.Namespace) -> int:
    from mulebox.runners import github

    github.register(load_client_config(), args.repo, name=args.name, labels=args.labels,
                    actors=args.actors, isolated=args.isolated, count=args.count,
                    size=runner_size.asked(args.cores, args.memory))
    return 0


def _unregister(args: argparse.Namespace) -> int:
    from mulebox.runners import github

    github.unregister(load_client_config(), args.repo, name=args.name)
    return 0
