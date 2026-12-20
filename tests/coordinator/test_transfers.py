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


def test_a_counter_writes_at_most_every_second_with_its_speed_and_its_end(store):
    clock = Clock()
    counter = transfers.Counter(store, "job-1", "upload", "alice-laptop", 4000, 0, clock)
    clock.now += 0.4
    counter.at(1000)
    with store.read() as conn:
        assert transfers.live(conn, clock.now)["job-1"]["bytes"] == 0  # not yet written
    clock.now += 1.6
    counter.at(2000)
    with store.read() as conn:
        row = transfers.live(conn, clock.now + 3)["job-1"]
    assert row == {"kind": "upload", "device": "alice-laptop", "bytes": 2000, "total": 4000,
                   "bytes_s": 1000, "started_at": 1000.0, "updated_at": 1002.0, "resumes": 0,
                   "state": "moving", "quiet_s": 3.0}
    counter.at(4000)
    counter.end()
    with store.read() as conn:
        assert transfers.live(conn, clock.now)["job-1"]["state"] == "done"
        assert transfers.live(conn, clock.now + transfers.ENDED_S + 1) == {}


def test_a_stream_that_ends_short_is_dropped_and_stays_in_sight_until_it_resumes(store):
    clock = Clock()
    counter = transfers.Counter(store, "job-1", "download", "alice-laptop", 4000, 0, clock)
    clock.now += 2
    counter.at(1500)
    counter.end()
    with store.read() as conn:
        row = transfers.live(conn, clock.now + 120)["job-1"]
        assert (row["state"], row["quiet_s"]) == ("dropped", 120.0)
        assert transfers.live(conn, clock.now + transfers.KEPT_S + 1) == {}
    clock.now += 30
    transfers.Counter(store, "job-1", "download", "alice-laptop", 4000, 1500, clock)
    with store.read() as conn:
        row = transfers.live(conn, clock.now)["job-1"]
        assert (row["resumes"], row["bytes"], row["state"], row["started_at"]) == (
            1, 1500, "moving", 1000.0)


def test_a_job_sent_through_the_relay_says_so_for_good(store):
    with store.write() as conn:
        transfers.mark_sent(conn, "job-1", "alice-laptop")
    with store.read() as conn:
        assert transfers.status_field(conn, "job-1", 0.0) == {"via_relay": "alice-laptop"}
        assert transfers.status_field(conn, "job-2", 0.0) == {}
        assert transfers.sent_through(conn, ["job-1", "job-2"]) == {"job-1": "alice-laptop"}
        rows = [{"job_id": "job-1"}, {"job_id": "job-2"}]
        transfers.mark_rows(conn, rows)
    assert rows == [{"job_id": "job-1", "via_relay": "alice-laptop"}, {"job_id": "job-2"}]


def test_an_upload_through_the_relay_is_counted_with_its_device(store, staging):
    job = submit(store, staging)
    resume.accept(store, staging, job, SHA, str(len(DATA)), "0", io.BytesIO(DATA[:3000]),
                  1001.0, device="alice-laptop")
    with store.read() as conn:
        said = transfers.status_field(conn, job, time.time())["transfer"]
    assert (said["kind"], said["device"], said["bytes"], said["total"], said["state"]) == (
        "upload", "alice-laptop", 3000, len(DATA), "dropped")
    resume.accept(store, staging, job, SHA, str(len(DATA)), "3000", io.BytesIO(DATA[3000:]),
                  1002.0, device="alice-laptop")
    with store.read() as conn:
        said = transfers.status_field(conn, job, time.time())["transfer"]
    assert (said["bytes"], said["state"], said["resumes"]) == (len(DATA), "done", 1)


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


def test_a_fetch_is_counted_where_it_arrives(store):
    clock = Clock()
    counter = transfers.Counter(store, "job-1", "download", "alice-laptop", 4000, 0, clock)
    clock.now += 2
    counter.at(4000)
    counter.end()  # the node wrote it all into the buffers
    with store.write() as conn:
        transfers.seen(conn, "job-1", "alice-laptop", {"kind": "download", "bytes": 300, "bytes_s": 120.0}, clock.now)
        transfers.seen(conn, "job-1", "mallory", {"kind": "download", "bytes": 3999}, clock.now)  # not its fetch
        transfers.seen(conn, "job-1", "alice-laptop", {"kind": "download", "bytes": 9999}, clock.now)  # past the whole
    with store.read() as conn:
        row = transfers.live(conn, clock.now + 20)["job-1"]
    assert (row["bytes"], row["bytes_s"], row["state"], row["quiet_s"]) == (300, 120, "moving", 20.0)
    with store.write() as conn:
        transfers.seen(conn, "job-1", "alice-laptop", {"kind": "download", "bytes": 4000}, clock.now + 30)
    with store.read() as conn:
        assert transfers.live(conn, clock.now + 31)["job-1"]["state"] == "done"
        assert transfers.live(conn, clock.now + 30 + transfers.ENDED_S + 1) == {}
