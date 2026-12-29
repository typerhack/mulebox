"""Carrying out a plan, step by step, each change remembered with what was there before. If any
step fails, every change made is put back in reverse order, the web server's configuration is
checked again and, if a reload had already happened, reloaded, so the web server is left as it
was; the error then says so. Steps of the kinds in FINAL run only after everything else passed, as
they cannot be put back."""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from mulebox.relay import certs, decoy
from mulebox.relay.errors import RelayError
from mulebox.relay.plan import Plan, Step
from mulebox.relay.system import System

Say = Callable[[str], None]
FINAL = ("purge", "userdel", "later")  # cannot be put back: run once all else passed
Program = Callable[[], bytes]


@dataclass
class Before:
    path: Path
    exists: bool
    link: str | None = None
    body: bytes = b""
    mode: int = 0


def run(plan: Plan, system: System, say: Say, program: Program | None = None,
        web_check: tuple[str, ...] = (), web_reload: tuple[str, ...] = ()) -> None:
    """Does every step of `plan`; on a failure puts all back and raises."""
    done: list[tuple[Step, object]] = []
    final = [s for s in plan.steps if s.kind in FINAL]
    try:
        for step in plan.steps:
            if step in final:
                continue
            done.append((step, _do(step, system, program)))
            say(f"done: {step.say().splitlines()[0]}")
    except BaseException as exc:
        note = _roll_back(done, system, web_check, web_reload)
        if isinstance(exc, RelayError):
            raise RelayError(f"{exc}\n{note}", error_code=exc.error_code, fix=exc.fix) from None
        raise RelayError(f"{type(exc).__name__}: {exc}\n{note}") from None
    for step in final:
        _final(step, system)
        say(f"done: {step.say()}")


def _do(step: Step, system: System, program: Program | None) -> object:
    here = system.layout.at(step.path) if step.path else None
    if step.kind == "user":
        command(system, ("useradd", "--system", "--user-group", "--home-dir", "/nonexistent",
                          "--no-create-home", "--shell", "/usr/sbin/nologin", step.path))
        return None
    if step.kind == "folder":
        made = not here.is_dir()
        old = None if made else here.stat().st_mode & 0o777
        here.mkdir(parents=True, exist_ok=True)
        os.chmod(here, step.mode)
        _own(system, here, step.owner, step.group)
        return (made, old)
    if step.kind in ("command", "check", "reload"):
        command(system, step.argv, check=step.kind == "check")
        return None
    if step.kind == "decoy":
        return decoy.make(step, system)
    before = snapshot(here)
    if step.kind == "copy":
        body = certs.pem_text(step.text).encode()
        if not (here.is_file() and here.read_bytes() == body
                and here.stat().st_mode & 0o777 == step.mode):
            write(here, body, step.mode)
        _own(system, here, "", step.group)
    elif step.kind in ("write", "program"):
        body = step.text.encode() if step.kind == "write" else (program or _no_program)()
        write(here, body, step.mode)
        _own(system, here, "", step.group)
    elif step.kind == "link":
        if here.is_symlink() or here.exists():
            here.unlink()
        here.parent.mkdir(parents=True, exist_ok=True)
        here.symlink_to(step.text)
    elif step.kind == "line":
        text = here.read_text() if here.is_file() else ""
        write(here, (text if not text or text.endswith("\n") else text + "\n")
               + step.text + "\n", before.mode or 0o644)
    elif step.kind == "unline":
        kept = [ln for ln in here.read_text().splitlines(keepends=True)
                if ln.strip() != step.text]
        write(here, "".join(kept), before.mode or 0o644)
    elif step.kind == "remove":
        if here.is_symlink() or here.exists():
            here.unlink()
    return before


def _no_program() -> bytes:
    raise RelayError("the relay's program was not given to install")


def command(system: System, argv, check: bool = False) -> None:
    done = system.run(list(argv))
    if done.code != 0:
        said = (done.err or done.out).strip()[-1500:]
        raise RelayError(f"`{' '.join(argv)}` failed{': ' + said if said else ''}",
                         error_code="relay.web_check" if check else "relay.failed")


def write(here: Path, body: bytes | str, mode: int) -> None:
    body = body.encode() if isinstance(body, str) else body
    here.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{here.name}.", dir=here.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(body)
            os.fchmod(out.fileno(), mode)  # by path it could be led elsewhere, in a folder not root's
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, here)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def _own(system: System, here: Path, owner: str, group: str) -> None:
    if (owner or group) and system.layout.root == Path("/"):
        shutil.chown(here, owner or "root", group or owner or "root")


def snapshot(here: Path) -> Before:
    if here.is_symlink():
        return Before(here, True, link=os.readlink(here))
    if here.is_file():
        return Before(here, True, body=here.read_bytes(), mode=here.stat().st_mode & 0o777)
    return Before(here, False)


def _restore(before: Before) -> None:
    here = before.path
    if here.is_symlink() or here.is_file():
        here.unlink()
    if before.link is not None:
        here.symlink_to(before.link)
    elif before.exists:
        write(here, before.body, before.mode)


def _roll_back(done, system: System, web_check, web_reload) -> str:
    failed = []
    for step, before in reversed(done):
        try:
            if isinstance(before, Before):
                _restore(before)
            elif step.kind == "folder" and before[0]:
                here = system.layout.at(step.path)
                if here.is_dir() and not any(here.iterdir()):
                    here.rmdir()
            elif step.kind == "folder" and before[1] is not None:
                os.chmod(system.layout.at(step.path), before[1])
            elif step.kind == "user":
                system.run(["userdel", step.path])
            elif step.kind == "command" and step.undo:
                system.run(list(step.undo))
        except OSError as exc:
            failed.append(f"{step.path or ' '.join(step.argv)}: {exc}")
    note = "every change made was put back"
    if failed:
        note = "put back, except: " + "; ".join(failed)
    if any(s.kind == "reload" for s, _ in done) or any(s.web for s, _ in done):
        if web_check and system.run(list(web_check)).code == 0:
            if any(s.kind == "reload" for s, _ in done):
                system.run(list(web_reload))
            note += f"; `{' '.join(web_check)}` passes again"
        elif web_check:
            note += f"; `{' '.join(web_check)}` fails now: look at it before anything else"
    return note


def _final(step: Step, system: System) -> None:
    here = system.layout.at(step.path) if step.path else None
    if step.kind == "purge" and here is not None and here.exists():
        shutil.rmtree(here) if here.is_dir() else here.unlink()
    elif step.kind == "userdel":
        system.run(["userdel", step.path])
    elif step.kind == "later":
        system.run(list(step.argv))
