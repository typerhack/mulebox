"""The mockup's cases as Facts (docs/design-system/m31/tray-2.html, option B), for the bar's tests."""

import time

from mulebox.client.bar.ask import Facts
from mulebox.client.bar.status import Tries

NOW = time.mktime((2026, 12, 24, 14, 2, 0, 0, 0, -1))
MIN, HOUR = 60, 3600


def running(job_id, project, job, minutes, usual, node="build-1", branch="main", count=None):
    return {"job_id": job_id, "project": project, "job": job, "branch": branch, "node": node,
            "started_at": NOW - minutes * MIN, "usual_s": usual and usual * MIN, "mine": True,
            "count": count, "may_cancel": True}


def finished(job_id, project, job, outcome, ago_s, exit_code=0, branch="main"):
    return {"job_id": job_id, "project": project, "job": job, "branch": branch, "outcome": outcome,
            "finished_at": NOW - ago_s, "exit_code": exit_code}


def node(name, slots, busy, paused=False, online=True):
    return {"name": name, "id": name, "online": online, "slots": slots, "busy": busy, "paused": paused,
            "off": None}


MINE = [finished("j-1", "example-app", "lint", "passed", 12 * MIN),
        finished("j-2", "example-app", "check", "failed", HOUR, 1),
        finished("j-3", "example-api", "test", "passed", 2 * HOUR)]
CHECK = running("j-7", "example-app", "check", 4, 9)
TEST = running("j-8", "example-api", "test", 1, 3, branch="fix-login",
               count={"source": "counter", "runner": "playwright", "done": 212, "total": 480})


def waiting(job_id, job, branch, start_s):
    return {"job_id": job_id, "project": "example-app", "job": job, "branch": branch, "mine": True, "node": None,
            "upgrade": False, "start_s": start_s}


WAITING = [waiting("w-1", "check", "fix-a", 300.0), waiting("w-2", "test", "fix-b", 720.0),
           waiting("w-3", "lint", "fix-c", None)]
PAUSE = {"kind": "paused", "what": "node", "node": "mac-1", "id": "mac-1", "by": "alice", "why": "macOS update",
         "at": NOW - 20 * MIN}
ASK = {"kind": "ask", "what": "space", "node": "build-1", "value": "30GB",
       "project": "example-app", "at": NOW - 5 * MIN}


def facts(**changed):
    base = {"target": "build-1", "at": NOW, "via": "lan", "node_version": "1.185.0",
            "running": [CHECK, TEST], "waiting": 3, "queued": WAITING, "next_start_s": 300.0, "finished": MINE,
            "nodes": [node("build-1", 2, 2), node("mac-1", 1, 0)],
            "dashboard": "http://192.168.1.50:8090", "watch": True}
    return Facts(**{**base, **changed})


BUSY = facts()
IDLE = facts(running=[], waiting=0, queued=[], next_start_s=None, finished=MINE[:2],
             nodes=[node("build-1", 2, 0), node("mac-1", 1, 0)])
NEEDS = facts(running=[TEST], waiting=0, queued=[], next_start_s=None, needs=[ASK, PAUSE],
              finished=[finished("j-9", "example-app", "check", "failed", 3 * MIN, 1)],
              nodes=[node("build-1", 2, 1), node("mac-1", 1, 0, paused=True)])
AWAY = facts(via="relay", running=[CHECK], waiting=1, queued=[{**WAITING[0], "start_s": 360.0}], next_start_s=360.0, finished=MINE[:2],
             nodes=[node("build-1", 2, None)], dashboard=None, away_until=NOW + 448 * MIN,
             projects=["example-app", "example-api"])
FRESH = Tries(tried_at=NOW)
LOST = Tries(tried_at=NOW + 9 * MIN, missed=3, next_s=30.0, paired=True, error="remote.away_off",
             why="It does not answer on this network, and away mode is off")
