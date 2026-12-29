"""A click in the bar that opens the dashboard: `mulebox dashboard open --direct`, `--job <id>` and
`--latest-failure` (M31.2), `--ask <id>`, a question an agent gave its user (M36.5), and `--relay`, the
relay's switch on this machine's own page (M36.2).

A click must not leave a tunnel behind each time, as plain `dashboard open` keeps one until Ctrl-C.
So where the node serves its dashboard on the LAN (`mode = "lan"`), the browser gets that address
and the command ends; where a tunnel from an earlier click still answers on the local port, that one
is used. Only else is a tunnel opened, and kept, as `dashboard open` does.

Away from home this machine serves the page itself (dashboard/away/running.py). That server keeps to the
relay, so before it is opened the relay must have proved right: a node at home that was only slow to answer
is found again here, by Remote.call. The VPS is asked at the same time whether the relay runs: when it is
off the page opens at once at its switch, with no wait for a node nothing can reach."""

from __future__ import annotations

import queue
import threading
import webbrowser
from collections.abc import Callable
from typing import TextIO

from mulebox.client import node_here, relay_switch, relays, report, route, tunnel
from mulebox.client.bar.ask import Asker
from mulebox.client.bar.keep import Keep
from mulebox.client.bar.text import argument
from mulebox.client.remote import Remote, request
from mulebox.common import away_allow, dashboard_address
from mulebox.common import ssh
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

RELAY_ASK_S = 20.0  # a click waits no longer for the relay to answer
HOME_WAIT_S = 3.0  # and with the relay off, for the node to answer at home after all


class PageError(MuleboxError):
    error_code = "usage.invalid"


def latest_failure(config: ClientConfig) -> str | None:
    """This dev machine's newest failed job not seen yet, seen from now on; None when there is none."""
    keep = Keep(config.coordinator)
    facts, _, _ = keep.last()
    if facts is None:
        facts = Asker(config).ask()
        keep.write_last(facts, 0, facts.at)
    waiting = keep.pending(facts)
    if not waiting:
        return None
    keep.mark_ids([waiting[0]["job_id"]])  # the one opened; the next click opens the next
    return waiting[0]["job_id"]


def _with_route(url: str, job_id: str | None, ask_id: str | None = None) -> str:
    if ask_id:
        return f"{url}{away_allow.ASK_ROUTE}{ask_id}"
    return f"{url}{dashboard_address.JOB_ROUTE}{job_id}" if job_id else url


def _on_the_lan(url: object, probe: Callable[[str], bool]) -> str | None:
    """`url` when the browser can use it: http that answers, or https, whose certificate of the
    node's own only the browser can judge."""
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return None
    return url if url.startswith("https://") or probe(url) else None


def relay_off() -> bool:
    """Whether the VPS says that the relay is stopped, and that of this machine's backup too; False when one is
    not known here, or silent."""
    try:
        targets = [relays.vps(None, one) for one in relays.used_here()]
        return all(targets) and all(relay_switch.relay_state(str(one)) == "off" for one in targets)
    except MuleboxError:
        return False


def _asked_both(remote: Remote) -> tuple[bool, bool]:
    """Whether the relay is the way, and whether the VPS says that it is off, when nothing else is waited for."""
    if not (remote.route.relay and remote.route.auto):
        return remote.route.relay, False
    said: queue.Queue[tuple[str, object]] = queue.Queue()

    def ask(name: str, what: Callable[[], bool]) -> None:
        try:
            said.put((name, what()))
        except Exception as exc:  # noqa: BLE001 - raised again below, on the click's own thread
            said.put((name, exc))

    for name, what in (("way", lambda: _away(remote)), ("off", relay_off)):
        threading.Thread(target=ask, args=(name, what), daemon=True, name=name).start()
    off, wait_s = False, None
    while True:
        try:
            name, answer = said.get(timeout=wait_s)
        except queue.Empty:
            return True, True
        if name == "off" and answer is True:
            off, wait_s = True, HOME_WAIT_S  # a node at home that was only slow is found by then
        if name == "way":
            if isinstance(answer, Exception):
                raise answer
            return bool(answer), off and bool(answer)


def _away(remote: Remote) -> bool:
    """Whether the relay is the way, asked of it when it was only chosen because the node was slow."""
    if remote.route.relay and remote.route.auto:
        remote.call_timeout_s, usual = RELAY_ASK_S, remote.call_timeout_s
        try:
            remote.call(request(MessageType.QUEUE, limit=0))
        except ssh.RemoteTimeout:  # only read, so asking again at home repeats nothing
            if route.at_home_after_all(remote.target):
                remote.route = route.SSH
        except MuleboxError:
            pass  # neither way answers: the page says why
        finally:
            remote.call_timeout_s = usual
    return remote.route.relay


def open_page(config: ClientConfig, job_id: str | None, local_port: int, remote_port: int,
              out: TextIO, *, browser: bool = True, probe: Callable[[str], bool] = tunnel.healthy,
              opener: Callable[[str], object] = webbrowser.open, relay: bool = False,
              ask_id: str | None = None) -> int:
    if relay:
        if config.here:
            raise PageError("this is the node itself: turn remote access on or off on its dashboard "
                            "(`mulebox dashboard open`), and the relay from a dev machine")
        from mulebox.dashboard.away import running
        return running.open_page(config, None, out, browser=browser, opener=opener, relay=True)
    if ask_id is not None and not away_allow.ASK_ID.fullmatch(ask_id):
        raise PageError(f"{ask_id!r} is not a question's id")
    if job_id is not None and argument(job_id) is None:
        raise PageError(f"{job_id!r} is not a job id")
    remote = Remote(config)
    is_away, off = _asked_both(remote)
    if is_away:
        from mulebox.dashboard.away import running
        if off:
            report.status(out, "the relay is off, so its switch opens first"
                          + ("; run this again once it is connected" if ask_id or job_id else ""))
            return running.open_page(config, None, out, browser=browser, opener=opener, relay=True)
        return running.open_page(config, job_id, out, browser=browser, opener=opener, ask_id=ask_id)
    asked = (request(MessageType.STATUS, job_id=job_id) if job_id and not config.here
             else request(MessageType.QUEUE, limit=0))
    where = remote.call(asked).body.get("dashboard")
    url = _on_the_lan(where.get("url") if isinstance(where, dict) else None, probe)
    if config.here == "coordinator":
        local_port = node_here.dashboard_port(remote_port)
    local = f"http://127.0.0.1:{local_port}"
    if url is None and probe(local):
        url = local
    if url is None and config.here:
        raise PageError("no dashboard answers on this machine; `mulebox service status` says more"
                        if config.here == "coordinator" else
                        f"{config.coordinator} serves its dashboard only to itself; a node's key "
                        "opens no tunnel to it")
    if url is None:
        return tunnel.open_dashboard(config, local_port, remote_port, out, browser=browser,
                                     opener=lambda base: opener(_with_route(base, job_id, ask_id)))
    page = _with_route(url, job_id, ask_id)
    report.status(out, f"dashboard at {page}")
    if browser:
        opener(page)
    return 0
