"""The worker's client of mulebox-slices, against a fake service on a Unix socket."""

from __future__ import annotations

import json
import os
import shutil
import socket
import tempfile
import threading
from pathlib import Path

import pytest

from mulebox.common import error_codes
from mulebox.worker.slices_client import (OWN_CODES, SlicesClient, SlicesError,
                                          SlicesUnavailable, refusal)


class FakeService:
    """Answers each line with `answer(request, fds)`; `drop_after` closes a connection after
    that many requests, as a restarted service would."""

    def __init__(self, answer=None, drop_after: int | None = None) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="mbs", dir="/tmp"))  # a socket path is short
        self.path = self.folder / "socket"
        self.requests: list[dict] = []
        self.files: list[list[bytes]] = []
        self.connections = 0
        self.answer = answer or (lambda request, fds: {"ok": True})
        self.drop_after = drop_after
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(self.path))
        self.server.listen(4)
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self._talk, args=(conn,), daemon=True).start()

    def _talk(self, conn: socket.socket) -> None:
        buffer, served = b"", 0
        with conn:
            while True:
                try:
                    data, fds, _, _ = socket.recv_fds(conn, 65536, 8)
                except OSError:
                    return
                if not data:
                    return
                read = []
                for fd in fds:
                    with os.fdopen(fd, "rb", closefd=True) as f:
                        try:
                            read.append(f.read())
                        except OSError:
                            read.append(b"")
                if fds:
                    self.files.append(read)
                buffer += data
                while b"\n" in buffer:
                    line, _, buffer = buffer.partition(b"\n")
                    request = json.loads(line)
                    self.requests.append(request)
                    reply = self.answer(request, read)
                    if reply is None:
                        continue  # no answer: the client times out
                    conn.sendall(json.dumps(reply).encode() + b"\n")
                    served += 1
                    if self.drop_after is not None and served >= self.drop_after:
                        self.drop_after = None
                        return

    def close(self) -> None:
        self.server.close()
        shutil.rmtree(self.folder, ignore_errors=True)


@pytest.fixture
def service():
    made: list[FakeService] = []

    def make(**kwargs) -> FakeService:
        made.append(FakeService(**kwargs))
        return made[-1]

    yield make
    for one in made:
        one.close()


def test_each_request_is_one_line_with_its_version(service):
    fake = service(answer=lambda r, fds: {"ok": True, "version": "1.2.3", "protocols": [1]})
    client = SlicesClient(fake.path, timeout_s=2)
    assert client.hello()["protocols"] == [1]
    client.open("01JFZ8D4X2K3M4N5P6Q7R8S9TV")
    client.level("01JFZ8D4X2K3M4N5P6Q7R8S9TV", True)
    client.share(50)
    client.freeze("01JFZ8D4X2K3M4N5P6Q7R8S9TV", False)
    client.close("01JFZ8D4X2K3M4N5P6Q7R8S9TV")
    assert [r["op"] for r in fake.requests] == ["hello", "open", "level", "share", "freeze",
                                                "close"]
    assert all(r["v"] == 1 for r in fake.requests)
    assert fake.requests[1]["level"] == "normal" and fake.requests[2]["level"] == "boosted"
    assert fake.requests[3] == {"v": 1, "op": "share", "weight": 50}
    assert fake.connections == 1  # one connection kept


def test_start_passes_the_three_files_with_its_line(service, tmp_path):
    fake = service(answer=lambda r, fds: {"ok": True, "unit": "mulebox-job-X.service"})
    env, log = tmp_path / "env", tmp_path / "out.log"
    env.write_bytes(b"A=1\0")
    log.write_bytes(b"")
    client = SlicesClient(fake.path, timeout_s=2)
    with open(env, "rb") as e, open(log, "rb") as o:
        answer = client.start("01JFZ8D4X2K3M4N5P6Q7R8S9TV", "job", ["bash", "-c", "echo $HOME %h"],
                              "/srv/work", None, (e.fileno(), o.fileno(), o.fileno()))
    assert answer["unit"] == "mulebox-job-X.service"
    request = fake.requests[0]
    assert request["argv"] == ["bash", "-c", "echo $HOME %h"]  # as it is: nothing doubled
    assert request["runtime_s"] is None and request["kind"] == "job"
    assert len(fake.files) == 1 and fake.files[0][0] == b"A=1\0" and len(fake.files[0]) == 3


def test_a_refusal_keeps_the_services_code_where_the_owner_can_act(service):
    fake = service(answer=lambda r, fds: {"ok": False, "code": "slices.too_many", "message": "x"})
    with pytest.raises(SlicesError) as caught:
        SlicesClient(fake.path, timeout_s=2).open("01JFZ8D4X2K3M4N5P6Q7R8S9TV")
    assert caught.value.error_code == "slices.too_many"
    assert caught.value.service_code == "slices.too_many"


def test_any_other_refusal_is_one_mulebox_should_not_have_sent():
    error = refusal({"ok": False, "code": "slices.bad_slot", "message": "a slot is a ULID"})
    assert error.error_code == "slices.refused" and "slices.bad_slot" in str(error)
    assert refusal({"code": "slices.rate_limited"}).error_code == "slices.busy"


def test_every_code_it_gives_is_in_the_table():
    known = {code.name for code in error_codes._ALL}
    assert {*OWN_CODES, "slices.refused", "slices.unavailable"} <= known


def test_a_lost_connection_is_made_again_once(service):
    fake = service(drop_after=1)
    client = SlicesClient(fake.path, timeout_s=2)
    client.hello()
    client.list()  # the first connection was closed after the hello
    assert fake.connections == 2
    assert [r["op"] for r in fake.requests] == ["hello", "list"]


def test_no_socket_is_unavailable(tmp_path):
    with pytest.raises(SlicesUnavailable) as caught:
        SlicesClient(tmp_path / "none", timeout_s=1).hello()
    assert caught.value.error_code == "slices.unavailable"


def test_no_answer_in_time_is_unavailable_and_not_asked_twice(service):
    fake = service(answer=lambda r, fds: None)
    with pytest.raises(SlicesUnavailable, match="no answer"):
        SlicesClient(fake.path, timeout_s=0.3).hello()
    assert len(fake.requests) == 1


def test_list_gives_the_units(service):
    units = [{"unit": "mulebox-X.slice", "slot": "X", "active": "active", "sub": "active"}, 3]
    fake = service(answer=lambda r, fds: {"ok": True, "units": units})
    assert SlicesClient(fake.path, timeout_s=2).list() == units[:1]
