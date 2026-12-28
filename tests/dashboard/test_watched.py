"""What a page shows is told on its open stream (mulebox/dashboard/watched.py)."""

import asyncio
import json

import pytest

from mulebox.dashboard import keys, watched


class Stream:
    """`/api/events` as a page reads it."""

    def __init__(self, client):
        self.client, self.turn = client, 0

    async def __aenter__(self):
        self.reply = await self.client.get("/api/events")
        self.key = (await self.event("hello"))["key"]
        return self

    async def __aexit__(self, *_):
        self.reply.close()

    async def event(self, kind):
        async def read():
            while True:
                name = data = None
                while line := (await self.reply.content.readline()).decode().rstrip("\n"):
                    field, _, value = line.partition(": ")
                    name, data = (value, data) if field == "event" else (name, value if field == "data" else data)
                if name == kind:
                    return json.loads(data)
        return await asyncio.wait_for(read(), 5)

    async def show(self, *paths, **more):
        self.turn += 1
        body = {"key": self.key, "turn": self.turn, "paths": list(paths), **more}
        return (await self.client.post("/api/watched", json=body)).status


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(watched, "EVERY", tuple((path, 0.02) for path, _ in watched.EVERY))


def test_a_job_is_told_as_get_answers_it_and_again_only_when_it_changed(call, run_job, finish_job, monkeypatch):
    job_id, state = run_job()
    finish_job(state)
    read = []
    was = watched.answer
    async def counted(request, address):
        read.append(address)
        return await was(request, address)
    monkeypatch.setattr(watched, "answer", counted)

    async def go(client):
        async with Stream(client) as page:
            path = f"/api/jobs/{job_id}"
            assert await page.show(path) == 200
            told = await page.event("told")
            assert told == {"path": path, "body": await (await client.get(path)).json()}
            while len(read) < 5:  # read again and again, and nothing said
                await asyncio.sleep(0.01)
            assert client.app[keys.HUB].bus.subscriber_count == 1
            running, _ = run_job()
            await page.show(path, f"/api/jobs/{running}")
            assert (await page.event("told"))["body"]["state"] == "running"
    call(go)


def test_a_refusal_is_told_too_and_what_is_no_longer_shown_is_not_read(call, run_job):
    async def go(client):
        async with Stream(client) as page:
            await page.show("/api/jobs/job-01ARZ3NDEKTSV4RRFFQ69G5FAV")
            assert await page.event("told") == {"path": "/api/jobs/job-01ARZ3NDEKTSV4RRFFQ69G5FAV",
                                                "status": 404, "text": "no such job"}
            open_page = client.app[watched.OPEN][page.key]
            await page.show("/api/storage")
            assert list(open_page._tasks) == ["/api/storage"]
            open_page.show(["/api/asks"], page.turn, [])  # an older list that comes late
            assert list(open_page._tasks) == ["/api/storage"]
            await page.show()
            assert not open_page._tasks
        while client.app[watched.OPEN]:
            await asyncio.sleep(0.01)
    call(go)


@pytest.mark.parametrize("body", [
    {}, {"paths": ["/api/events"]}, {"paths": ["/api/jobs/j-1/log"]}, {"paths": ["/login"]}, {"paths": "x"},
    {"paths": [3]}, {"paths": ["/api/storage"] * 1001}, {"again": ["/login"]}, {"turn": "1"}, {"key": 5}])
def test_only_what_a_page_shows_can_be_watched(call, body):
    async def go(client):
        async with Stream(client) as page:
            wrong = {"key": page.key, "turn": 1, "paths": [], **body} if body else []
            assert (await client.post("/api/watched", json=wrong)).status == 400
            assert (await client.post("/api/watched", json={"key": "other", "turn": 1, "paths": []})).status == 404
            assert (await client.post("/api/watched", json={"key": page.key, "turn": 1, "paths": []},
                                      headers={"Sec-Fetch-Site": "cross-site"})).status == 403
    call(go)


@pytest.mark.parametrize("path", [
    "/api/asks?history=50", "/api/remote", "/api/retired", "/api/light", "/api/mirrors", "/api/placement",
    "/api/password", "/api/two-factor", "/api/bar-icon", "/api/queue/rules", "/api/storage", "/api/stats?from=0",
    "/api/usage?all=1", "/api/metrics"])
def test_every_page_is_told_what_get_answers(call, path):
    async def go(client):
        async with Stream(client) as page:
            await page.show(path)
            told, reply = await page.event("told"), await client.get(path)
            if reply.status == 200:
                assert watched.mark({"body": told["body"]}) == watched.mark({"body": await reply.json()})
            else:
                assert told["status"] == reply.status
    call(go)


def test_what_a_page_read_by_itself_is_told_again_though_unchanged_even_by_a_late_list(call):
    async def go(client):
        async with Stream(client) as page:
            await page.show("/api/storage")
            first = await page.event("told")
            await page.show("/api/storage", turn=0, again=["/api/storage", "/api/asks"])
            assert (await page.event("told"))["path"] == first["path"]
            open_page = client.app[watched.OPEN][page.key]
            open_page._sub.dropped = True  # too slow: nothing more is read, though its stream still writes
            await asyncio.wait_for(open_page._tasks["/api/storage"], 5)
    call(go)


def test_a_time_is_no_change_and_of_a_graph_only_the_new_readings_go():
    assert watched.mark({"body": {"now": 1, "a": 2}}) == watched.mark({"body": {"now": 5, "a": 2}})
    assert watched.mark({"body": {"now": 1}}) != watched.mark({"body": {"now": 61}})  # "1m ago"
    said = lambda *times: {"body": {"last_seen": times[-1], "history": [{"t": t} for t in times]}}  # noqa: E731
    path = "/api/metrics?machine=build-2"
    assert watched.grown(path, said(1, 2, 3), said(2, 3, 4)) == {
        "more": {"last_seen": 4, "history": [{"t": 4}]}, "from": 2}
    assert watched.grown(path, said(1, 2), said(8, 9)) == said(8, 9)
    assert watched.grown(path, None, said(1)) == said(1)
    assert watched.grown("/api/storage", said(1), said(1, 2)) == said(1, 2)


def test_a_page_not_signed_in_can_watch_nothing(lan):
    async def go(http, url):
        assert (await http.get(f"{url}/api/events")).status == 401
        assert (await http.post(f"{url}/api/watched", json={"key": "x", "turn": 1, "paths": []})).status == 401
    lan(go, None)
