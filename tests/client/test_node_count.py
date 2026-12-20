"""The client telling the node what of a fetch arrived (client/node_count.py `telling`)."""

import io
import time


def test_a_fetch_tells_the_node_what_arrived_while_it_moves_and_at_its_end(monkeypatch):
    from mulebox.client import node_count
    from mulebox.client.transfer_progress import Progress

    monkeypatch.setattr(node_count, "FIRST_S", 0.01)
    monkeypatch.setattr(node_count, "POLL_S", 0.01)
    told = []

    class Remote:
        def call(self, message):
            told.append(dict(message.body))

    progress = Progress("download", 1000, out=io.StringIO(), tty=False)
    with node_count.telling(Remote(), "job-1", progress):
        progress.at(400)
        time.sleep(0.05)
        progress.at(1000)
    assert told and all(body["job_id"] == "job-1" and body["seen"]["kind"] == "download" for body in told)
    assert told[-1]["seen"]["bytes"] == 1000


def test_telling_a_node_that_cannot_hear_it_gives_up_quietly(monkeypatch):
    from mulebox.client import node_count
    from mulebox.client.transfer_progress import Progress

    monkeypatch.setattr(node_count, "FIRST_S", 0.0)
    monkeypatch.setattr(node_count, "POLL_S", 0.0)
    calls = []

    class Deaf:
        def call(self, message):
            calls.append(message)
            raise RuntimeError("no")

    with node_count.telling(Deaf(), "job-1", Progress("download", 10, out=io.StringIO(), tty=False)):
        time.sleep(0.05)
    assert len(calls) == node_count.MISSES
