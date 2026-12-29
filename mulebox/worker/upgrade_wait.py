"""The machine's side of an upgrade that waits its turn (coordinator/upgrades.py, M16.5).

    mulebox upgrade-queue --bundle DIR [--behind] [--client NAME]
    mulebox upgrade-wait <job-id> --bundle DIR
    mulebox upgrade-report <job-id> --log FILE (--passed | --failed)

`mulebox setup <machine> --queued` unpacks the new version into ~/.mulebox/tmp and runs
`upgrade-queue`, which moves it into `<staging>/upgrades/`, puts the upgrade in line and
starts the waiter apart (services `detach`: a systemd unit of its own, or a session of its own on
macOS), so it outlives the ssh session and the service
restarts the install makes. The waiter asks for its turn every few seconds; on it, it runs the
bundle's install.sh. The installed `mulebox` (the new one, as the waiter's own code is now
replaced) reports the result with the installer's output, and the bundle goes through safepath.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from mulebox.common import off_mark, safepath
from mulebox.common.config import load_node_config
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import Message, MessageType
from mulebox.common.redact import Redactor, secret_values
from mulebox.common.status import GATEWAY, PROGRAMS
from mulebox.coordinator.validate import check_job_id
from mulebox.worker.link import request
from mulebox.services.manager import for_platform
from mulebox.worker import upgrade_gateway, upgrade_left, upgrade_steps
from mulebox.worker.paths import NodePaths

ASK_EVERY_S = 5.0
INSTALL_TIMEOUT_S = 1500.0
REPORT_FOR_S = 600.0  # the coordinator may be restarting from this very upgrade
OFFERS_TIMEOUT_S = 120.0
_PROGRAM = upgrade_left.installed_program()


def register(sub: argparse._SubParsersAction) -> None:
    queue = sub.add_parser("upgrade-queue", help="put an upgrade of this machine in line")
    queue.add_argument("--bundle", required=True, help="the unpacked new version")
    queue.add_argument("--behind", action="store_true",
                       help="behind the jobs already waiting, not next")
    queue.add_argument("--client", default="upgrade", help="who sent it, for the queue")
    queue.set_defaults(func=_queue)
    wait = sub.add_parser("upgrade-wait", help="wait for an upgrade's turn and install it")
    wait.add_argument("job_id")
    wait.add_argument("--bundle", required=True)
    wait.set_defaults(func=_wait)
    report = sub.add_parser("upgrade-report", help="report how an upgrade went")
    report.add_argument("job_id")
    report.add_argument("--log", required=True)
    report.add_argument("--passed", action="store_true")
    report.add_argument("--failed", action="store_true")
    report.set_defaults(func=_report)


def open_node() -> tuple[Any, Any, NodePaths]:
    from mulebox.worker.commands import open_link

    node = load_node_config(None)
    paths = NodePaths.from_config(node.roots)
    return node, open_link(node, paths), paths


class Refused(MuleboxError):
    """The coordinator answered no; asking again would get the same answer."""


FINAL_CODES = ("conflict", "not_found", "bad_request", "forbidden")  # a no; else a passing fault


def call(link: Any, **body: Any) -> dict[str, Any]:
    reply: Message = link.call(request(MessageType.UPGRADE, **body))
    if reply.type == MessageType.ERROR:
        message = reply.body.get("message", "the coordinator refused")
        if reply.body.get("code") in FINAL_CODES:
            raise Refused(message)
        raise MuleboxError(message)
    return reply.body


def _wheel(bundle: Path) -> Path:
    found = sorted(bundle.glob("mulebox-*.whl"))
    if not found or not (bundle / "install.sh").is_file():
        raise MuleboxError(f"{bundle} holds no mulebox wheel and install.sh")
    return found[-1]


def _version(wheel: Path) -> str:
    return wheel.name.split("-")[1]


def _queue(args: argparse.Namespace) -> int:
    try:
        node, link, paths = open_node()
        source = Path(args.bundle).resolve()
        version = _version(_wheel(source))
        home = safepath.ensure_dir(paths.staging / "upgrades", paths.roots)
        bundle = home / source.name
        shutil.move(str(source), str(bundle))
        made = call(link, action="queue", worker=node.name, version=version,
                     first=not args.behind, client=args.client)
        try:
            for_platform().detach(f"mulebox-upgrade-{made['job_id'].lower()}", [
                _PROGRAM, "upgrade-wait", made["job_id"], "--bundle", str(bundle)])
        except MuleboxError as exc:
            link.call(request(MessageType.CANCEL, job_id=made["job_id"]))
            safepath.remove_tree(bundle, paths.roots)
            raise MuleboxError(f"could not start the waiter: {exc}") from exc
    except (MuleboxError, OSError) as exc:
        print(f"mulebox: {exc}", file=sys.stderr)
        return 2
    print(f"{made['job_id']} {version} {made.get('position') or ''}".strip())
    return 0


def wait_turn(link: Any, job_id: str) -> bool:
    """Ask for the row's turn until it comes (True) or the row ends, cancelled or let go."""
    while True:
        try:
            held = {} if off_mark.read() is None else {"off": True}  # keeps its place, gets no turn
            turn = call(link, action="turn", job_id=job_id, **held)
        except MuleboxError as exc:
            print(f"mulebox: asking for the turn failed, trying again: {exc}", file=sys.stderr)
            time.sleep(ASK_EVERY_S)
            continue
        if turn.get("outcome"):
            return False
        if turn.get("go"):
            return True
        time.sleep(ASK_EVERY_S)


def _wait(args: argparse.Namespace) -> int:
    job_id = check_job_id(args.job_id)
    _, link, paths = open_node()
    bundle = Path(args.bundle)
    lock = upgrade_left.hold(bundle, job_id)  # let go as this process ends, however it ends
    return proceed(link, job_id, bundle, paths, lock)


def proceed(link: Any, job_id: str, bundle: Path, paths: NodePaths, lock: Any,
            before_install: Any = None) -> int:
    """The bundle's turn, install, steps after the trial and report, `lock` held throughout;
    `before_install()`, a reason or None, is asked once the turn came (upgrade_fetch.py)."""
    if not wait_turn(link, job_id):
        safepath.remove_tree(bundle, paths.roots)
        lock.close()
        return 0
    upgrade_left.took_turn(bundle)
    log = bundle / "install.log"  # goes with the bundle
    book = upgrade_steps.StepLog(bundle)
    send = lambda: _send_steps(link, job_id, book)  # noqa: E731
    held = (lock.fileno(),)  # the installer and the programs hold the lock too
    why = before_install() if before_install is not None else None
    if why:
        log.write_text(f"mulebox: {why}\n")
        passed = False
    else:
        passed = _install(bundle, log, send, book, held)
    upgrade_left.keep_result(bundle, passed)  # the trial's verdict, should this process stop
    if passed:
        _step(book, send, GATEWAY, lambda: _gateway(bundle, log), upgrade_gateway.wanted(bundle))
        _step(book, send, PROGRAMS, lambda: _find_offers(log, held))
    if upgrade_left.report(_PROGRAM, job_id, bundle, passed) == 0:
        safepath.remove_tree(bundle, paths.roots)  # before the lock goes, so none reports it
    lock.close()
    return 0 if passed else 1


def _step(book: upgrade_steps.StepLog, send: Any, name: str, work: Any, wanted: bool = True) -> None:
    """A step after the trial: kept and sent as it starts and as it ends. One that fails is
    said on its row; the upgrade itself has passed."""
    if not wanted:
        return
    book.mark(name, "start")
    send()
    book.mark(name, "end", passed=work())
    send()


def _gateway(bundle: Path, log: Path) -> bool:
    with log.open("ab") as out:
        return upgrade_gateway.run(bundle, out)


def _send_steps(link: Any, job_id: str, book: upgrade_steps.StepLog) -> None:
    """The steps so far, once: the coordinator may be restarting from this very upgrade, and
    `upgrade-report` sends them all again before `done`."""
    try:
        say_steps(link, job_id, book.rows())
    except (MuleboxError, OSError):
        pass


def say_steps(link: Any, job_id: str, rows: list[dict[str, Any]]) -> None:
    """The steps, to the coordinator; to one before the gateway step (1.100.0), which refuses a
    batch holding a step it does not know, again without it."""
    try:
        call(link, action="step", job_id=job_id, steps=rows)
    except Refused:
        known = [row for row in rows if row["stage"] != GATEWAY]
        if len(known) == len(rows):
            raise
        call(link, action="step", job_id=job_id, steps=known)


def _find_offers(log: Path, held: tuple[int, ...] = ()) -> bool:
    """What the new version offers (toolchains, Docker), found while the upgrade still holds the
    machine, so a worker restart for a new offer stops no job (client/setup.py find_offers)."""
    with log.open("ab") as out:
        try:
            found = subprocess.run([_PROGRAM, "node-offers", "--write"], capture_output=True,
                                   timeout=OFFERS_TIMEOUT_S, check=True, pass_fds=held)
            if json.loads(found.stdout).get("added"):
                subprocess.run([_PROGRAM, "service", "restart", "worker"], stdout=out,
                               stderr=subprocess.STDOUT, timeout=OFFERS_TIMEOUT_S, check=True,
                               pass_fds=held)
                out.write(b"mulebox: new offers found; the worker restarted\n")
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            out.write(f"mulebox: finding offers failed: {exc}\n".encode())
            return False
    return True


def _spawn(bundle: Path, held: tuple[int, ...] = ()) -> subprocess.Popen[bytes]:
    return subprocess.Popen(["bash", str(bundle / "install.sh"), str(_wheel(bundle))],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, env={**os.environ, upgrade_steps.ENV: "1"},
                            pass_fds=held)


def _install(bundle: Path, log: Path, send: Any, book: upgrade_steps.StepLog,
             held: tuple[int, ...] = ()) -> bool:
    """Run the installer, its output into `log`; each step it marks kept in `book` and sent."""
    with log.open("wb") as out:
        try:
            proc = _spawn(bundle, held)
        except (MuleboxError, OSError) as exc:
            out.write(f"\nmulebox: the install stopped: {exc}\n".encode())
            return False
        killer = threading.Timer(INSTALL_TIMEOUT_S, proc.kill)
        killer.start()
        try:
            for raw in proc.stdout or ():
                out.write(raw)
                out.flush()
                mark = upgrade_steps.parse(raw.decode(errors="replace").strip())
                if mark:
                    book.mark(*mark)
                    send()
            passed = proc.wait() == 0
        finally:
            killer.cancel()
        if not passed:
            out.write(b"\nmulebox: the install stopped\n")
            if (step := book.open_step()) is not None:
                book.mark(step, "end", passed=False)
    return passed


def _report(args: argparse.Namespace) -> int:
    """Say how it went, again until the coordinator has it: it may be restarting from this
    very upgrade, and the row would otherwise wait for its lease to end."""
    node, link, _ = open_node()
    log = Path(args.log)
    text = log.read_text(errors="replace") if log.is_file() else ""
    job_id = check_job_id(args.job_id)
    body = {"action": "done", "job_id": job_id, "passed": args.passed and not args.failed,
            "log": Redactor(secret_values(node.job_env)).redact(text)}
    rows = upgrade_steps.StepLog(log.parent).rows()  # all of them again: some were lost
    until = time.monotonic() + REPORT_FOR_S
    while True:
        try:
            if rows:
                try:
                    say_steps(link, job_id, rows)
                except Refused:  # a coordinator before steps, or a row already ended
                    pass
                rows = []
            call(link, **body)
            return 0
        except (MuleboxError, OSError) as exc:
            if isinstance(exc, Refused) or time.monotonic() > until:
                print(f"mulebox: could not report the upgrade: {exc}", file=sys.stderr)
                return upgrade_left.REFUSED_EXIT if isinstance(exc, Refused) else 1
            time.sleep(ASK_EVERY_S)
