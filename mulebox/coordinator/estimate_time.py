"""The line played by time, for what people are told of a waiting job's start (start_estimate.py;
design.md, When a waiting job starts).

At each moment something ends, the waiting rows are gone through in line order and every one that
could start then does, as the claim does it (queue.py): a row whose project folder (groups.py) is
held by a job running then is passed over and keeps nothing; a row whose size does not fit yet keeps
its node's room from the rows behind it; an upgrade waits for every row ahead of it on its node and
keeps the ones behind it waiting. A waiting row reserves no folder: of two jobs of one branch, the
one that can start first does. A light row may take its node's light place, never during an upgrade
or beside a boosted job (light_place.py), and an upgrade waits for the job in it. A job past its
usual length keeps its slot and its cores as long as it is now: what starts by its end says `late`.

Rows alike (the same nodes, size and light places) are kept together in line order, one queue for
each folder, so a moment looks at the first of each kind only, and at none once no node has a slot or
place left for a row that waits. What no known time starts is said by estimate_left.py.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from heapq import heapify, heappop, heappush

from mulebox.coordinator import groups
from mulebox.coordinator.estimate_left import Alike, Lane, Waiting, sent, unknown
from mulebox.coordinator.estimate_parts import (Folders, Guess, Held, Light, Node, Plan, fits,
                                                free_now, nodes_for)
from mulebox.coordinator.estimate_play import NO_NODE, Placing, Row


def by_time(nodes: list[Node], rows: list[Row], lengths: dict[str, float | None], now: float,
            on_hold: Held = frozenset(), paused: Held = frozenset(),
            folders: Folders | None = None, light: Light | None = None) -> dict[str, Guess]:
    """Each waiting row's start and end, on copies of `nodes`. `folders`: those the running jobs
    hold (estimate_folder.py); `light`: the light places and who may take one."""
    line = Placing([n.copy() for n in nodes], lengths, now, light.copy() if light else None)
    line.folders = dict(folders or {})
    _Clock(line, line.playable(rows, on_hold, paused)).run()
    return line.out


@dataclass
class _Moment:
    """One look through the line."""
    at: float
    closed: set[str] = field(default_factory=set)  # nodes that keep their room for a row ahead
    keeping: set[groups.FolderKey | None] = field(default_factory=set)  # the folders of those rows
    upgrading: set[str] = field(default_factory=set)  # nodes with an upgrade ahead


class _Clock:
    def __init__(self, line: Placing, rows: list[Row]) -> None:
        self.line, self.nodes = line, {n.name: n for n in line.nodes}
        self.waiting: dict[int, Waiting] = {}  # by place in line
        self.lanes: dict[Lane, list[int]] = defaultdict(list)
        self.heads: dict[Alike, list[tuple[int, int, Lane]]] = defaultdict(list)
        self.order: list[tuple[int, int, Alike]] = []  # the kinds, by their first row to look at
        self.wanted: Counter[str] = Counter()  # rows waiting that a node's slots could take
        self.wanted_beside: Counter[str] = Counter()  # and its light place
        self.parked: dict[groups.FolderKey, set[Lane]] = defaultdict(set)  # their folder is held
        self.arrivals: list[tuple[float, int]] = []
        self.releases: list[tuple[float, int, groups.FolderKey]] = []
        self.count = 0  # breaks ties in the heaps
        self._read(rows)
        self.times = [line.now, *(at for at, _ in self.arrivals),
                      *(s.free_at for n in line.nodes for s in n.slots if s.free_at is not None),
                      *(at for at, _ in line.light.free.values() if at is not None)]
        for key, folder in line.folders.items():
            self._release_at(folder.free_at, key)
        heapify(self.times)

    def _read(self, rows: list[Row]) -> None:
        went = sent(self.line, rows)
        for rank, row in enumerate(rows):
            fit = nodes_for(row, self.line.nodes)
            if not fit:
                self.line.out[row["job_id"]].why_none = NO_NODE
                continue
            allowed, since = went.get(row["job_id"], ([n.name for n in fit], self.line.now))
            size = row.get("size") or None
            allowed = [n for n in allowed
                       if (budget := self.nodes[n].budget) is None or budget.holds(size)]
            alike = (rank if row["kind"] == "upgrade" else None, tuple(allowed),
                     tuple(sorted((size or {}).items())),
                     tuple(self.line.light.able.get(row["job_id"], ())))
            lane = (alike, groups.folder_key(row) if row["kind"] == "job" else None)
            self.waiting[rank] = Waiting(row, [n.name for n in fit], lane, since)
            self.arrivals.append((since, rank))
            self.wanted.update(allowed)
            self.wanted_beside.update(alike[3])
        heapify(self.arrivals)

    # Time.

    def run(self) -> None:
        last = float("-inf")
        while self.times and self.waiting:
            at = heappop(self.times)
            if at < last:
                continue
            last = at
            while self.releases and self.releases[0][0] <= at:
                for lane in self.parked.pop(heappop(self.releases)[2], ()):
                    self._show(lane)
            while self.arrivals and self.arrivals[0][0] <= at:
                rank = heappop(self.arrivals)[1]
                lane = self.waiting[rank].lane
                heappush(self.lanes[lane], rank)
                if self.lanes[lane][0] == rank:
                    self._show(lane)
            while self._look(_Moment(at)):
                pass
        unknown(self.line, self.waiting)

    def _release_at(self, at: float | None, key: groups.FolderKey) -> None:
        if at is not None:
            self.count += 1
            heappush(self.releases, (at, self.count, key))
            heappush(self.times, at)

    def _show(self, lane: Lane) -> None:
        """The first row of the lane is one to look at."""
        if self.lanes[lane]:
            self.count += 1
            heappush(self.heads[lane[0]], (self.lanes[lane][0], self.count, lane))
            heappush(self.order, (self.lanes[lane][0], self.count, lane[0]))

    def _first(self, alike: Alike, at: float) -> int | None:
        """The first row of its kind whose folder nobody runs in."""
        heads = self.heads[alike]
        while heads:
            rank, _, lane = heads[0]
            if self.lanes[lane] and self.lanes[lane][0] == rank:
                folder = self.line.folders.get(lane[1]) if lane[1] is not None else None
                if folder is None or (folder.free_at is not None and folder.free_at <= at):
                    return rank
                assert lane[1] is not None
                self.parked[lane[1]].add(lane)
            heappop(heads)
        return None

    def _look(self, moment: _Moment) -> bool:
        """Every row that can start now does, in line order. True to look again: a job that
        started took the folder of a row a node kept its room for, which keeps none now."""
        failed: dict[Alike, tuple[int, int, Alike]] = {}  # kinds that cannot start now
        again = False
        while self.order and not again and self._room(moment):
            entry = rank, count, alike = heappop(self.order)
            if alike in failed or (found := self._first(alike, moment.at)) is None:
                continue
            if found != rank:
                heappush(self.order, (found, count, alike))
                continue
            key = self.waiting[rank].lane[1]
            if not self._start(rank, moment):
                failed[alike] = entry
                continue
            again = key is not None and key in moment.keeping
            if (found := self._first(alike, moment.at)) is not None:
                heappush(self.order, (found, count, alike))
        for entry in failed.values():
            heappush(self.order, entry)
        return again

    def _room(self, moment: _Moment) -> bool:
        """Whether any node still has a slot, or a light place, for a row that waits."""
        return any((self.wanted[name] and name not in moment.closed
                    and free_now(node, moment.at, self.line.now)[0])
                   or (self.wanted_beside[name] and self._place(name, moment))
                   for name, node in self.nodes.items())

    # One row.

    def _start(self, rank: int, moment: _Moment) -> bool:
        waiting = self.waiting[rank]
        if waiting.row["kind"] == "upgrade":
            plan, short = self._upgrade(rank, moment), []
        else:
            plan, short = self._beside(waiting, moment), []
            if plan is None or plan.late:  # a slot really free goes before an overdue job's place
                beside, (plan, short) = plan, self._slot(waiting, moment)
                plan = beside if plan is None or (beside and plan.late) else plan
        if plan is None:
            moment.closed.update(short)
            if short:
                moment.keeping.add(waiting.lane[1])
            return False
        key = waiting.lane[1]
        if key is not None:
            folder = self.line.folders.get(key)
            if folder is not None and folder.free_at == moment.at:
                plan.after = folder.job_id
        self.line.put(waiting.row, plan)
        del self.waiting[rank]
        self.wanted.subtract(waiting.lane[0][1])
        self.wanted_beside.subtract(waiting.lane[0][3])
        heappop(self.lanes[waiting.lane])
        end = self.line.out[waiting.row["job_id"]].end
        if key is not None:
            self.parked[key].add(waiting.lane)
            self._release_at(end, key)
        else:
            self._show(waiting.lane)
            if end is not None:
                heappush(self.times, end)
        return True

    def _upgrade(self, rank: int, moment: _Moment) -> Plan | None:
        """An upgrade starts on a node that runs nothing, with nothing ahead of it there."""
        name = self.waiting[rank].names[0]
        node = self.nodes[name]
        free, late = free_now(node, moment.at, self.line.now)
        place, by = self.line.light.free.get(name, (moment.at, None))
        if (len(free) == len(node.slots) and place is not None and place <= moment.at
                and not self._ahead(rank, name)):
            overdue = [s.late for s in late] + ([by] if moment.at <= self.line.now else [])
            return Plan(moment.at, [], node, node.slots[0],
                        late=next((job for job in overdue if job), None))
        moment.closed.add(name)
        moment.upgrading.add(name)
        return None

    def _ahead(self, rank: int, name: str) -> bool:
        for other, waiting in self.waiting.items():  # in line order
            if other >= rank:
                return False
            if name in waiting.names:
                return True
        return False

    def _place(self, name: str, moment: _Moment) -> Plan | None:
        """The node's light place, when it is free and no upgrade or boosted job has the node."""
        node, (free, by) = self.nodes[name], self.line.light.free[name]
        whole = node.whole
        if (free is None or free > moment.at or name in moment.upgrading
                or whole.free_at is None or whole.free_at > moment.at):
            return None
        late = (by or whole.late) if moment.at <= self.line.now else None
        return Plan(moment.at, [], node, place=name, late=late)

    def _beside(self, waiting: Waiting, moment: _Moment) -> Plan | None:
        """A light job takes a light place, also with a slot free."""
        found = [plan for name in waiting.lane[0][3] if (plan := self._place(name, moment))]
        return min(found, key=lambda plan: plan.late is not None, default=None)

    def _slot(self, waiting: Waiting, moment: _Moment) -> tuple[Plan | None, list[str]]:
        """The slot it takes, one really free first; or None and the nodes that keep their room."""
        size = waiting.row.get("size") or None
        folder = groups.held_by(waiting.row, self.line.folders)
        ending = folder.job_id if folder is not None and folder.late else None
        overdue, short = None, []
        for name in waiting.lane[0][1]:
            node = self.nodes[name]
            free, late = free_now(node, moment.at, self.line.now, ending)
            if name in moment.closed or not free:
                continue
            if not fits(node, size, free):
                short.append(name)
                continue
            # A row whose folder's job is overdue gets that one's slot.
            real = sorted((s for s in free if s not in late), key=lambda s: s.late != ending)
            if real and fits(node, size, real):
                return Plan(moment.at, [], node, real[0]), []
            overdue = overdue or Plan(moment.at, [], node, (real or free)[0],
                                      late=late[0].late)
        return overdue, [] if overdue else short
