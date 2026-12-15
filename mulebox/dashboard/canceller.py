"""How the dashboard reaches the coordinator for what it writes: `cancel`, a job's controls
(`job_control`) and pausing a machine (`machine`).

The same requests `mulebox cancel`, `mulebox pause` and `mulebox machine pause` send, to the
same `mulebox rpc`, started here instead of over ssh. So every rule stays in one place (`coordinator.api.cancel`), and this process keeps
its store read-only: the write happens in a process of its own, gone after one request.
No aiohttp here.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from mulebox.client.remote import CoordinatorError, read_reply, request
from mulebox.common.protocol import Message, MessageType, encode

TIMEOUT_S = 30.0


def rpc_command(config_path: Path | None) -> tuple[str, ...]:
    """This installation's `mulebox rpc`, with the node.toml the dashboard itself was given,
    saying it is the dashboard, so what it does is recorded as such (coordinator/steer_log.py)."""
    node = ("--node-config", str(config_path)) if config_path else ()
    return (sys.executable, "-m", "mulebox.cli", "rpc", "--from-dashboard", *node)


class Canceller:
    def __init__(self, config_path: Path | None = None, *, timeout_s: float = TIMEOUT_S,
                 command: tuple[str, ...] | None = None) -> None:
        self.command = command or rpc_command(config_path)
        self.timeout_s = timeout_s

    async def cancel(self, job_id: str) -> Message:
        """The `status_ok` reply. A failure raises CoordinatorError, with `code` when it is
        the coordinator's own answer. Cancelling twice is harmless, so a caller may retry."""
        return await self.send(request(MessageType.CANCEL, job_id=job_id))

    async def control(self, job_id: str, action: str, **said: object) -> Message:
        """`job_control` (coordinator/job_control.py); its `status_ok` reply. `said`: the `by`
        and `why` of a pause (pause_notes.py)."""
        return await self.send(request(MessageType.JOB_CONTROL, job_id=job_id, action=action,
                                       **said))

    async def release(self, job_id: str) -> Message:
        """Let go of a hold, as `mulebox release` does (coordinator/node_hold.py)."""
        return await self.send(request(MessageType.HOLD, action="release", job_id=job_id))

    async def project(self, project: str, action: str) -> Message:
        """`project_pause` resume of one project (coordinator/project_pause.py)."""
        return await self.send(request(MessageType.PROJECT_PAUSE, action=action, projects=[project]))

    async def machine(self, worker: str, action: str, **said: object) -> Message:
        """`machine` drain or resume (coordinator/machine_api.py); its `machine_ok` reply."""
        return await self.send(request(MessageType.MACHINE, worker=worker, action=action,
                                       **said))

    async def node_settings(self, worker: str, **change: object) -> Message:
        """`node_settings` with `slots`, `priority` or `cancel` (coordinator/node_settings.py);
        its `node_settings_ok` reply."""
        return await self.send(request(MessageType.NODE_SETTINGS, worker=worker, **change))

    async def gate(self, body: dict) -> Message:
        """Smart or standard CI for a project or the node default (`mulebox gate`)."""
        return await self.send(request(MessageType.GATE, **body))

    async def queue_rules(self, body: dict) -> Message:
        """`queue_rules` (coordinator/line_rules.py); its `queue_rules_ok` reply."""
        return await self.send(request(MessageType.QUEUE_RULES, **body))

    async def send(self, msg: Message) -> Message:
        """One request through a `mulebox rpc` of its own; its reply, or CoordinatorError."""
        process = await asyncio.create_subprocess_exec(
            *self.command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(encode(msg)), self.timeout_s)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise CoordinatorError("the coordinator did not answer in time", "timeout") from None
        reply = read_reply(stdout, msg)
        if reply is None:
            raise CoordinatorError(f"mulebox rpc gave no reply (exit {process.returncode})")
        return reply
