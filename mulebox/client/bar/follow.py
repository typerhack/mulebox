"""`mulebox status --bar --follow`: asks or listens, and prints a line when what it says changed
(M31.2; design.md, mulebox in the desktop's bar, How fresh).

Against a node that can, it holds the node's `queue_watch`, at home and through the relay, and hears a
change within a second or two. Only a node or gateway too old for that is asked instead: every BUSY_S
while anything runs or waits, every IDLE_S when idle.
A missed try is followed by the next after SOON_S. LOST_S without a word from the node is `unreachable`,
however many tries that was, so a cut shows within a minute and a restart of the node's service does not
(M31.12); from then on it is tried every RETRY_S. With facts from before a sleep or an earlier run it is
the third miss, so they do not linger.

After a sleep nothing held or half-read is trusted: the line printed first says the facts are old,
then the node is asked anew. Printed again each minute, as the words age ("3m ago"), and when
another run marked failures seen or asked the node itself (keep.py). It ends when its reader goes.
"""

from __future__ import annotations

import json
import os
import queue
import select
import socket
import time
from collections.abc import Callable
from typing import Any, TextIO

from mulebox.client import route
from mulebox.client.bar import menu, notices, pictures, status, waybar, words
from mulebox.client.bar.ask import Asker, Facts
from mulebox.client.bar.keep import Keep
from mulebox.client.bar.status import Tries
from mulebox.client.bar.stream import Stream
from mulebox.common.errors import MuleboxError

BUSY_S, IDLE_S, RETRY_S = 5.0, 30.0, 30.0
SOON_S = 5.0
LOST_S = 45.0  # this long without a word from the node, and a try that failed: no connection
TICK_S = 1.0
MINUTE_S = 60.0
YOUNG_S = 10.0  # while a job's own seconds are shown ("40s so far")
SLEPT_S = 15.0  # a tick this much late: the machine slept
SILENT_S = 40.0  # the node speaks every 30 s; a stream quiet this long is dead
SHORT_S, NO_STREAM_S = 5.0, 300.0  # a stream that ends at once is not opened again for a while
SAVE_S = 30.0
READ_S = 300.0  # a failure just seen stays in the menu, as opening it is what marks it
ANSWER_S = 120.0  # how long a cancel's answer is said


def reader_gone(out: TextIO) -> bool:
    """Whether nobody reads `out` any more: a pipe's other end closed."""
    try:
        poll = select.poll()
        poll.register(out.fileno(), select.POLLOUT)
        return any(what & (select.POLLHUP | select.POLLERR) for _, what in poll.poll(0))
    except (OSError, ValueError, AttributeError):
        return False


def offline() -> bool:
    """Whether this machine has no way out at all; nothing is sent (a UDP socket only picks its route)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
        return False
    except OSError:
        return True


class Bar:
    """What is known, and how it is printed."""

    def __init__(self, asker: Asker, keep: Keep, *, with_menu: bool = False,
                 for_waybar: bool = False, here: str | None = None, clock: Callable[[], float] = time.time) -> None:
        self.asker, self.keep, self.clock = asker, keep, clock
        self.with_menu, self.for_waybar, self.here = with_menu, for_waybar, here
        self.facts, self.missed, tried = keep.last()
        self.tried_at = tried or 0.0
        self.suspect, self.next_s, self.error, self.why = False, None, None, None
        self.since = clock()  # it runs, and was awake, from then on
        self.asks = False  # it asks a node that can stream: its gateway refused, or the stream broke
        self.saved_at, self.stamp = 0.0, keep.stamp()
        self.waited: dict[str, dict[str, Any]] = {}  # the failures not seen when last looked at
        self.read: dict[str, tuple[float, dict[str, Any]]] = {}  # those seen since, until when

    def ask(self) -> bool:
        """One try; whether the node answered."""
        began = self.clock()
        try:
            facts = self.asker.ask()
        except (MuleboxError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            self.missed, self.tried_at = self.missed + 1, self.clock()
            self.error = getattr(exc, "error_code", None) or "node.protocol"
            self.why = words.why_lost(self.error, offline())
            self._save()
            return False
        if self.clock() - began > 60:  # it slept with the answer on its way: how old is it?
            self.suspect = True
            self.asker.afresh()
            return False
        self.heard(facts)
        return True

    def heard(self, facts: Facts) -> None:
        news = self.missed or self.facts is None or (
            {**facts.kept(), "at": 0} != {**self.facts.kept(), "at": 0})
        self.facts, self.missed, self.tried_at = facts, 0, facts.at
        self.suspect, self.error = False, None
        if news or self.clock() - self.saved_at >= SAVE_S:
            self._save()

    def _save(self) -> None:
        self.keep.write_last(self.facts, self.missed, self.tried_at)
        self.saved_at, self.stamp = self.clock(), self.keep.stamp()

    def others(self) -> bool:
        """Take what another run wrote: failures seen, or a newer answer. Whether it wrote any."""
        now = self.keep.stamp()
        if now == self.stamp:
            return False
        self.stamp = now
        facts, missed, tried = self.keep.last()
        if facts is not None and missed == 0 and (self.facts is None or facts.at > self.facts.at):
            self.facts, self.missed, self.tried_at = facts, 0, tried or facts.at
            self.suspect, self.error = False, None
        return True

    @property
    def busy(self) -> bool:
        return self.facts is not None and bool(self.facts.running or self.facts.waiting)

    @property
    def young(self) -> bool:
        """Whether a job with no usual time is in its first minute, and its facts are of now."""
        now = self.clock()
        return self.facts is not None and not (self.missed or self.suspect) and any(
            job["started_at"] and not job["usual_s"] and now - job["started_at"] < MINUTE_S + YOUNG_S
            for job in self.facts.running)

    @property
    def lost(self) -> bool:
        """No connection: long enough without a word, if this run was there to hear one."""
        if self.facts is None:
            return True
        now = self.clock()
        if now - self.facts.at < LOST_S or not self.missed:
            return False
        return self.missed >= status.MISSES or now - self.since >= LOST_S

    def said(self) -> tuple[dict[str, Any], tuple]:
        """The object to print, and what makes it worth printing again at once."""
        now = self.clock()
        tries = Tries(self.tried_at, self.missed, self.suspect, self.next_s,
                      route.paired_with(self.asker.target), self.error, self.here, self.lost, self.why)
        pending = self.keep.pending(self.facts)
        found = status.build(self.facts, self.keep.seen(self.facts), tries, self.asker.target,
                             pending)
        drifts = {"at", "next_start_s"} | (set() if found["old"] else {"tried_at"})
        line = [{**job, "start_s": None} for job in found["waiting"]]  # they drift too
        key = json.dumps({**{k: v for k, v in found.items() if k not in drifts}, "waiting": line}, sort_keys=True)
        if self.for_waybar:
            return waybar.of(found, tries, now), (key,)
        if self.with_menu:
            read = self._just_read(found, now)
            answer = self.keep.answer()
            answer = answer if 0 <= now - answer.get("at", 0) < ANSWER_S else {}
            streamed = self.facts is not None and self.facts.watch and not self.asks
            found["title"], found["label"] = words.title(found, now), words.label(found)
            found["upgrade"] = pictures.upgrade(found, now)
            found["menu"] = menu.rows_of(found, tries, now, read=read, answer=answer.get("text"))
            found["seen_run"] = menu.opening_run(found, read, streamed=streamed)
            found["notices"] = self._notices(found, pending, answer)
            return found, (key, json.dumps([found["notices"], answer, found["upgrade"], [n["job_id"] for n in read]]))
        return found, (key,)

    def _just_read(self, found: dict[str, Any], now: float) -> list[dict[str, Any]]:
        """The failures seen in the last READ_S: a row that went as its menu opened could be
        neither read nor clicked."""
        waits = {n["job_id"]: n for n in found["needs_you"] if n["kind"] == "failed"}
        seen = self.keep.seen(self.facts)
        self.read.update({i: (now + READ_S, need) for i, need in self.waited.items()
                          if i not in waits and i in seen})
        self.waited = waits
        self.read = {i: said for i, said in self.read.items() if now < said[0]}
        return [need for _, need in self.read.values()]

    def _notices(self, found: dict[str, Any], pending: list[dict[str, Any]],
                 answer: dict[str, Any]) -> list[dict[str, Any]]:
        """Never from old facts: what they say may have been answered since. The answer to a click
        is told also while notifications are off."""
        out = notices.answered(answer, self.keep)
        if self.facts is None or found["old"] or not notices.wanted():
            return out
        needs = status.needs_of(self.facts, pending)
        return out + notices.of(needs, [need["text"] for need in found["needs_you"]], self.keep,
                                home=found["route"]["via"] != "relay")


class Slept(Exception):
    """The dev machine slept since the last tick."""


class Gone(Exception):
    """Nobody reads the output any more."""


class Follower:
    def __init__(self, bar: Bar, out: TextIO, *, open_stream: Callable[..., Stream] = Stream,
                 sleep: Callable[[float], None] = time.sleep,
                 gone: Callable[[TextIO], bool] = reader_gone) -> None:
        self.bar, self.out, self.clock = bar, out, bar.clock
        self.open_stream, self.sleep, self.gone = open_stream, sleep, gone
        self.printed: tuple | None = None
        self.printed_at = self.ticked_at = self.clock()
        self.no_stream_until = 0.0

    def show(self) -> None:
        said, key = self.bar.said()
        lasts = YOUNG_S if self.bar.with_menu and self.bar.young else MINUTE_S
        if key == self.printed and self.clock() - self.printed_at < lasts:
            return
        try:
            self.out.write(json.dumps(said, ensure_ascii=False) + "\n")
            self.out.flush()
        except (BrokenPipeError, ConnectionResetError):
            raise Gone from None
        self.printed, self.printed_at = key, self.clock()

    def tick(self) -> None:
        """Between any two waits: the reader, this machine's sleep, the other runs, the minute."""
        if self.gone(self.out):
            raise Gone
        now = self.clock()
        late, self.ticked_at = now - self.ticked_at, now
        if late > SLEPT_S or late < -SLEPT_S:
            raise Slept
        self.bar.others()
        self.show()

    def run(self) -> int:
        try:
            wait = 0.0
            if self.bar.facts is not None:  # an answer takes a second or more: until then, as old
                self.bar.suspect, self.bar.missed = True, 0  # an earlier run's misses say nothing of now
                self.show()
            while True:
                try:
                    self._rest(wait)
                    wait = self._round()
                except Slept:
                    self.bar.suspect, self.bar.next_s, self.bar.since = True, None, self.clock()
                    self.bar.asker.afresh()
                    self.show()
                    wait = 0.0 if self._answers() else self._retry_s()
        except Gone:
            _quiet(self.out)
            return 0

    def _rest(self, seconds: float) -> None:
        """Another run's answer met meanwhile is shown (tick), and changes nothing of when this one
        asks: two that hurried each other would ask every second."""
        ends = self.clock() + seconds
        while (left := ends - self.clock()) > 0:
            self.sleep(min(TICK_S, left))
            self.tick()

    def _answers(self) -> bool:
        found = self.bar.ask()
        self.ticked_at = self.clock()  # a slow answer is not a sleep; Bar.ask looks for that itself
        self.bar.next_s = None if found else self._retry_s()
        self.show()
        return found

    def _retry_s(self) -> float:
        return RETRY_S if self.bar.lost else SOON_S

    def _round(self) -> float:
        """One try, then the stream for as long as it holds; the seconds until the next."""
        if not self._answers():
            return 0.0 if self.bar.suspect and not self.bar.missed else self._retry_s()
        facts = self.bar.facts
        self.bar.asks = self.clock() < self.no_stream_until
        if facts.watch and self.clock() >= self.no_stream_until:
            self._listen()
            return 0.0 if self.clock() >= self.no_stream_until else BUSY_S
        return BUSY_S if self.bar.busy else IDLE_S

    def _listen(self) -> None:
        began = last = self.clock()
        try:
            stream = self.open_stream(self.bar.asker.remote(), self.bar.asker.watch_request())
        except (MuleboxError, OSError):
            self.no_stream_until = self.clock() + NO_STREAM_S
            return
        try:
            while self.clock() - last < SILENT_S:
                try:
                    body = stream.next(TICK_S)
                except queue.Empty:
                    self.tick()
                    continue
                self.tick()  # before the reply is believed: it may be from before a sleep
                if body is None:
                    break
                last = self.clock()
                self.bar.heard(self.bar.asker.told(body))
                self.show()
        finally:
            stream.close()
        if self.clock() - began < SHORT_S:
            self.no_stream_until = self.clock() + NO_STREAM_S


def _quiet(out: TextIO) -> None:
    """Python flushes stdout as it ends; with the reader gone that would print an error."""
    try:
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, out.fileno())
        os.close(null)
    except (OSError, ValueError, AttributeError):
        pass
