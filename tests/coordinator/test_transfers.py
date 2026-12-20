"""Transfers through the relay as the node counts them (coordinator/transfers.py, M27.21)."""

import io
import time

from mulebox.coordinator import resume, transfers

from .helpers import snapshot, submit

DATA, SHA = snapshot(b"0123456789" * 1000)


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def test_a_counter_writes_at_most_every_second_and_at_its_end(store):
    clock = Clock()
    counter = transfers.Counter(store, "job-1", "upload", "alice-laptop", 4000, 0, clock)
    clock.now += 0.4
    counter.at(1000)
    with store.read() as conn:
        assert transfers.live(conn, clock.now)["job-1"]["bytes"] == 0  # not yet written
    clock.now += 0.7
    counter.at(2000)
    with store.read() as conn:
        row = transfers.live(conn, clock.now)["job-1"]
    assert row == {"kind": "upload", "device": "alice-laptop", "bytes": 2000, "total": 4000,
                   "started_at": 1000.0, "updated_at": 1001.1, "resumes": 0, "state": "moving"}
    counter.at(4000)
    counter.end()
    with store.read() as conn:
        assert transfers.live(conn, clock.now)["job-1"]["state"] == "done"
        assert transfers.live(conn, clock.now + transfers.ENDED_S + 1) == {}


def test_a_stream_that_starts_past_zero_counts_a_resume_and_a_silent_one_is_not_live(store):
    clock = Clock()
    transfers.Counter(store, "job-1", "download", "alice-laptop", 4000, 0, clock)
    clock.now += 5
    transfers.Counter(store, "job-1", "download", "alice-laptop", 4000, 1500, clock)
    with store.read() as conn:
        row = transfers.live(conn, clock.now)["job-1"]
        assert (row["resumes"], row["bytes"], row["started_at"]) == (1, 1500, 1000.0)
        assert transfers.live(conn, clock.now + transfers.FRESH_S + 1) == {}  # a dead stream
        assert transfers.status_field(conn, "job-2", clock.now) == {}


def test_an_upload_through_the_relay_is_counted_with_its_device(store, staging):
    job = submit(store, staging)
    resume.accept(store, staging, job, SHA, str(len(DATA)), "0", io.BytesIO(DATA[:3000]),
                  1001.0, device="alice-laptop")
    with store.read() as conn:
        said = transfers.status_field(conn, job, time.time())["transfer"]
    assert (said["kind"], said["device"], said["bytes"], said["total"], said["state"]) == (
        "upload", "alice-laptop", 3000, len(DATA), "done")


def test_a_slow_upload_is_counted_as_its_bytes_come_not_a_megabyte_at_a_time():
    class Trickle(io.RawIOBase):  # the relay's frames: a little at a time
        def __init__(self, data):
            self.data = data

        def readable(self):
            return True

        def readinto(self, buffer):
            size = min(len(buffer), len(self.data), 1000)
            buffer[:size] = self.data[:size]
            self.data = self.data[size:]
            return size

    import os
    import tempfile

    seen = []
    with tempfile.TemporaryFile() as part:
        resume._append(part.fileno(), io.BufferedReader(Trickle(DATA), 64 * 1024), 0,
                       len(DATA), seen.append)
        assert os.fstat(part.fileno()).st_size == len(DATA)
    assert len(seen) >= len(DATA) // 1000 and seen[-1] == len(DATA)
