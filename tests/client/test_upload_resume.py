"""A snapshot through the relay that resumes after a drop (client/upload_resume.py)."""

import pytest

from mulebox.client import upload_resume
from mulebox.common import ssh
from mulebox.common.protocol import Message, MessageType
from mulebox.common.relay_call import RelayRefused


class Node:
    """Takes bytes as coordinator/resume.py does; drops the connection at the offsets in `drops`
    (after taking the bytes up to it)."""

    def __init__(self, data: bytes, drops=()):
        self.data, self.have, self.drops, self.calls = data, 0, list(drops), []
        self.program = "mulebox"

    def send_file_from(self, argv, path, offset, progress=None):
        self.calls.append(argv)
        sent = path.read_bytes()[offset:]
        if offset != self.have:
            return Message(MessageType.STATUS_OK, "r", {"job_id": "job-1", "state": "uploading", "resume_at": self.have})
        if self.drops and self.drops[0] < offset + len(sent):
            self.have = self.drops.pop(0)
            if progress is not None:
                progress.advance(self.have - offset)
            raise ssh.SSHUnavailable("the session broke", error_code="remote.session")
        self.have = offset + len(sent)
        return Message(MessageType.STATUS_OK, "r", {"job_id": "job-1", "state": "queued"})

    def send_file(self, argv, path):
        self.calls.append(argv)
        return Message(MessageType.STATUS_OK, "r", {"job_id": "job-1", "state": "queued", "whole": True})


@pytest.fixture
def snapshot(tmp_path):
    path = tmp_path / "snapshot.tar.gz"
    path.write_bytes(bytes(range(256)) * 400)
    return path


def test_drops_resume_where_the_node_stands(snapshot, capsys):
    node = Node(snapshot.read_bytes(), drops=[30_000, 70_000])
    waits = []
    reply = upload_resume.send(node, "job-1", snapshot, "ab" * 32, sleep=waits.append)
    assert reply.body == {"job_id": "job-1", "state": "queued"}
    offsets = [int(argv[-1]) for argv in node.calls]
    size = snapshot.stat().st_size
    assert offsets == [0, size, 30_000, size, 70_000]
    assert waits == [2.0, 4.0]
    assert "resuming the upload at" in capsys.readouterr().err


def test_a_gateway_from_before_resuming_gets_the_whole_file(snapshot):
    class Old(Node):
        def send_file_from(self, argv, path, offset, progress=None):
            raise RelayRefused("not open from away", error_code="remote.not_allowed")

    node = Old(b"")
    assert upload_resume.send(node, "job-1", snapshot, "ab" * 32).body["whole"]
    assert node.calls[-1][1] == "rpc-upload"


def test_a_node_still_reading_the_dropped_stream_is_asked_again_not_sent_all(snapshot, capsys):
    class Busy(Node):
        busy = 2  # the node refuses twice while the old stream has not ended

        def send_file_from(self, argv, path, offset, progress=None):
            if offset == path.stat().st_size and self.busy:
                self.calls.append(argv)
                self.busy -= 1
                raise RelayRefused("another stream is sending this job's upload now",
                                   error_code="request.conflict")
            return super().send_file_from(argv, path, offset, progress)

    node = Busy(snapshot.read_bytes(), drops=[30_000])
    waits = []
    reply = upload_resume.send(node, "job-1", snapshot, "ab" * 32, sleep=waits.append)
    assert reply.body == {"job_id": "job-1", "state": "queued"}
    size = snapshot.stat().st_size
    assert [int(argv[-1]) for argv in node.calls] == [0, size, size, size, 30_000]
    assert waits == [2.0, 4.0, 8.0]
    assert "still reads the stream that dropped" in capsys.readouterr().err
    assert all(argv[1] != "rpc-upload" for argv in node.calls)


def test_it_gives_up_after_too_many_drops(snapshot):
    node = Node(snapshot.read_bytes(), drops=list(range(1000, 100_000, 1000)))
    with pytest.raises(ssh.SSHUnavailable):
        upload_resume.send(node, "job-1", snapshot, "ab" * 32, sleep=lambda s: None)
    assert len(node.calls) < 2 * upload_resume.TRIES + 1


def test_a_delta_resumes_as_its_own_stream(snapshot):
    node = Node(snapshot.read_bytes(), drops=[30_000])
    reply = upload_resume.send(node, "job-1", snapshot, "ab" * 32, sleep=lambda s: None,
                               digest="cd" * 32)
    assert reply.body["state"] == "queued"
    assert {c[1] for c in node.calls} == {"rpc-upload-delta-resume"}
    assert node.calls[0][2:5] == ["job-1", "ab" * 32, "cd" * 32]


def test_a_gateway_without_delta_resume_gets_the_old_delta(snapshot):
    class Old(Node):
        def send_file_from(self, argv, path, offset, progress=None):
            raise RelayRefused("no", error_code="remote.not_allowed")
    node = Old(snapshot.read_bytes())
    reply = upload_resume.send(node, "job-1", snapshot, "ab" * 32, sleep=lambda s: None,
                               digest="cd" * 32)
    assert reply.body.get("whole") and node.calls[-1][1:] == ["rpc-upload-delta", "job-1", "ab" * 32, "cd" * 32]


def test_the_upload_counts_its_bytes_and_its_resumes(snapshot, monkeypatch):
    seen = []
    real = upload_resume.Progress

    def kept(*args, **kwargs):
        seen.append(real(*args, **kwargs, as_json=False, tty=False))
        return seen[-1]

    monkeypatch.setattr(upload_resume, "Progress", kept)
    upload_resume.send(Node(snapshot.read_bytes(), drops=[30_000]), "job-1", snapshot, "ab" * 32,
                       sleep=lambda s: None)
    assert seen[0].kind == "upload" and seen[0].done == snapshot.stat().st_size
    assert seen[0].resumes == 1
