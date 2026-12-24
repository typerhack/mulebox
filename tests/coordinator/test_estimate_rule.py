"""The line played by time (estimate_time.py) against the claim's rule written out plainly: at each
moment, the first row in line that may start does, then the line is read again from its start."""

import random

from mulebox.common import job_size
from mulebox.common.job_size import Budget
from mulebox.coordinator import groups
from mulebox.coordinator.estimate_parts import Folder, Light, Node, Slot
from mulebox.coordinator.start_estimate import by_time


def may_run(row, node):
    return row["pinned_worker"] in (None, node.name) and set(row["needs"]) <= node.offers


def next_start(nodes, waiting, folders, light, whole, at):
    """(row, node, slot) of the first row that may start at `at`, or None; slot None: beside them.
    `whole`: until when a boosted job or an upgrade has each node."""
    def open_at(until):
        return until is not None and until <= at
    def free(node):
        return [s for s in node.slots if s.free_at is not None and s.free_at <= at]
    upgrading = set()
    kept = set()  # nodes that keep their room for a row ahead
    for place, row in enumerate(waiting):
        mine = [n for n in nodes if may_run(row, n)]
        if row["kind"] == "upgrade":
            node = mine[0]
            if len(free(node)) == len(node.slots) and open_at(light.free[node.name][0]) and not any(
                    may_run(ahead, node) for ahead in waiting[:place]):
                return row, node, node.slots[0]
            kept.add(node.name)
            upgrading.add(node.name)
            continue
        folder = groups.held_by(row, folders)
        if folder and (folder.free_at is None or folder.free_at > at):
            continue
        for name in light.able.get(row["job_id"], ()):
            if open_at(light.free[name][0]) and open_at(whole[name]) and name not in upgrading:
                return row, next(n for n in nodes if n.name == name), None
        short = set()
        for node in mine:
            if node.name in kept or not free(node) or (
                    node.budget and not node.budget.holds(row["size"])):
                continue
            busy = [s.size for s in node.slots if s.free_at is None or s.free_at > at]
            if node.budget is None or job_size.fits(node.budget, busy, row["size"]):
                return row, node, free(node)[0]
            short.add(node.name)
        kept |= short
    return None


def plainly(nodes, rows, lengths, folders, light):
    nodes, waiting, folders = [n.copy() for n in nodes], list(rows), dict(folders)
    light, whole = light.copy(), {n.name: 0.0 for n in nodes}
    out, at = {}, 0.0
    while True:
        ends = [s.free_at for n in nodes for s in n.slots] + [f.free_at for f in folders.values()]
        ends += [free for free, _ in light.free.values()] + list(whole.values())
        moments = sorted({at, *(e for e in ends if e is not None and e >= at)})
        found = next(((t, hit) for t in moments
                      if (hit := next_start(nodes, waiting, folders, light, whole, t))), None)
        if found is None:
            return out
        at, (row, node, slot) = found
        waiting.remove(row)
        out[row["job_id"]] = at
        end = None if lengths[row["job_id"]] is None else at + lengths[row["job_id"]]
        if row["kind"] == "upgrade" or row["boost"]:
            whole[node.name] = end
        if slot is None:
            light.free[node.name] = (end, "job")
        for each in node.slots if row["kind"] == "upgrade" or row["boost"] else [slot] if slot else []:
            each.free_at = (None if end is None or each.free_at is None
                            else max(each.free_at, end))
        if slot is not None:
            slot.size = row["size"]
        if row["kind"] == "job":
            folders[groups.folder_key(row)] = Folder("job", end)


def scene(pick):
    sized, nodes, rows, lengths = pick.random() < 0.5, [], [], {}
    for name in ("n1", "n2", "n3")[:pick.randint(1, 3)]:
        count = pick.randint(1, 3)
        nodes.append(Node(name, frozenset(["linux", "x"][:pick.randint(1, 2)]), [
            Slot(pick.choice([0, 0, pick.randint(1, 300), None]), "run", (
                pick.choice([None, {"cores": pick.choice([1.0, 3.0, 5.0])}]) if sized else None))
            for _ in range(count)], budget=Budget(8.0, 16e9, count) if sized else None))
    for number in range(pick.randint(1, 12)):
        kind = pick.choices(["job", "runner", "upgrade"], [8, 2, 0.5])[0]
        rows.append({
            "job_id": f"j{number}", "kind": kind, "project": "example-app",
            "needs": ["x"] if kind == "job" and pick.random() < 0.2 else [],
            "branch": pick.choice("abcd"), "boost": pick.random() < 0.05,
            "pinned_worker": (pick.choice(nodes).name if kind != "job" or pick.random() < 0.3
                              else None),
            "size": ({"cores": pick.choice([1.0, 2.0, 6.0])}
                     if sized and kind != "upgrade" and pick.random() < 0.5 else None)})
        lengths[f"j{number}"] = None if pick.random() < 0.1 else pick.randint(1, 200)
    folders = {("example-app", branch, None): Folder("run", pick.choice([None, pick.randint(1, 300)]))
               for branch in "ab" if pick.random() < 0.4}
    ends = {n.name: pick.choice([0, 0, pick.randint(1, 300), None]) for n in nodes}
    light = Light({name: (end, None if end == 0 else "beside") for name, end in ends.items()})
    for one in rows:
        mine = [n.name for n in nodes if may_run(one, n)]
        if one["kind"] != "upgrade" and mine and pick.random() < 0.2:
            light.able[one["job_id"]] = mine
    return nodes, rows, lengths, folders, light


def test_the_line_played_by_time_is_the_claim_s_rule():
    for seed in range(600):
        nodes, rows, lengths, folders, light = scene(random.Random(seed))
        guesses = by_time(nodes, rows, lengths, 0.0, folders=folders, light=light)
        assert {k: g.start for k, g in guesses.items() if g.start is not None} == plainly(
            nodes, rows, lengths, folders, light), f"scene {seed}"
        assert all(g.start is not None or g.unknown_ahead or g.why_none
                   for g in guesses.values()), f"scene {seed}"


def test_what_starts_now_has_room_beside_the_overdue_jobs():
    """A start of now with no `late` needs nothing that runs past its time to end first."""
    said = 0
    for seed in range(600):
        pick = random.Random(seed)
        nodes, rows, lengths, folders, light = scene(pick)
        for slot in (s for n in nodes for s in n.slots if s.free_at == 0 and pick.random() < 0.6):
            slot.late = "overdue"
        guesses = by_time(nodes, rows, lengths, 0.0, folders=folders, light=light)
        for node in nodes:
            now = [r for r in rows if (g := guesses[r["job_id"]]).start == 0 and g.node == node.name
                   and g.end != 0 and not g.late and not g.after]
            busy = [s.size for s in node.slots if s.late or s.free_at != 0]
            assert not now or len(busy) + len(now) <= len(node.slots), f"scene {seed}"
            assert not now or node.budget is None or not busy or job_size.fits(
                node.budget, busy + [r["size"] for r in now[1:]], now[0]["size"]), f"scene {seed}"
            said += len(now)
    assert said > 100
