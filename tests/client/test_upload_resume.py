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

    def send_file_from(self, argv, path, offset):
        self.calls.append(argv)
        sent = path.read_bytes()[offset:]
        if offset != self.have:
            return Message(MessageType.STATUS_OK, "r", {"job_id": "job-1", "state": "uploading", "resume_at": self.have})
        if self.drops and self.drops[0] < offset + len(sent):
            self.have = self.drops.pop(0)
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
        def send_file_from(self, argv, path, offset):
            raise RelayRefused("not open from away", error_code="remote.not_allowed")

    node = Old(b"")
    assert upload_resume.send(node, "job-1", snapshot, "ab" * 32).body["whole"]
    assert node.calls[-1][1] == "rpc-upload"


def test_it_gives_up_after_too_many_drops(snapshot):
    node = Node(snapshot.read_bytes(), drops=list(range(1000, 100_000, 1000)))
    with pytest.raises(ssh.SSHUnavailable):
        upload_resume.send(node, "job-1", snapshot, "ab" * 32, sleep=lambda s: None)
    assert len(node.calls) < 2 * upload_resume.TRIES + 1
