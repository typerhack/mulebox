"""`mulebox fetch` through the relay that resumes after a drop (client/download_resume.py), with a
stand-in node: a script that answers as coordinator/files.send_from does and drops where told."""

import hashlib
import sys
import textwrap

import pytest

from mulebox.client import download_resume
from mulebox.common.errors import MuleboxError
from mulebox.common.relay_call import RelayRefused

PACK = bytes(range(256)) * 4000  # about 1 MB

NODE = textwrap.dedent("""
    import json, sys
    pack, drops_file, offset = open(sys.argv[1], "rb").read(), sys.argv[2], int(sys.argv[3])
    drops = [int(d) for d in open(drops_file).read().split()]
    head = {"size": len(pack), "sha256": sys.argv[4]}
    out = sys.stdout.buffer
    out.write(json.dumps(head).encode() + b"\\n")
    end = len(pack)
    if drops:
        end = drops[0]
        open(drops_file, "w").write(" ".join(map(str, drops[1:])))
    out.write(pack[offset:end])
    out.flush()
    if end < len(pack):
        sys.stderr.write("mulebox-link: the session broke\\n")
        sys.exit(3)
""")


class Route:
    def __init__(self, tmp_path, drops=(), refuse=None, sha=None, stall=False, die=False):
        self.pack = tmp_path / "pack.bin"
        self.pack.write_bytes(PACK)
        self.drops = tmp_path / "drops"
        self.drops.write_text(" ".join(map(str, drops)))
        self.script = tmp_path / "node.py"
        self.script.write_text(NODE)
        self.sha = sha or hashlib.sha256(PACK).hexdigest()
        self.refuse, self.stall, self.die, self.calls = refuse, stall, die, []

    def command(self, argv):
        self.calls.append(argv)
        if self.refuse:
            return [sys.executable, "-c",
                    f"import sys; sys.stderr.write('mulebox-link: no [{self.refuse}]\\n'); sys.exit(4)"]
        if self.die and len(self.calls) == 1:  # sends a little, then ends with no word
            return [sys.executable, "-c", textwrap.dedent(f"""
                import json, os, signal, sys
                out = sys.stdout.buffer
                out.write(json.dumps({{"size": {len(PACK)}, "sha256": "{self.sha}"}}).encode() + b"\\n")
                out.write(open({str(self.pack)!r}, "rb").read()[:1000])
                out.flush()
                os.kill(os.getpid(), signal.SIGKILL)
            """)]
        if self.stall and len(self.calls) == 1:  # sends a little, then nothing more
            return [sys.executable, "-c", textwrap.dedent(f"""
                import json, sys, time
                out = sys.stdout.buffer
                out.write(json.dumps({{"size": {len(PACK)}, "sha256": "{self.sha}"}}).encode() + b"\\n")
                out.write(open({str(self.pack)!r}, "rb").read()[:1000])
                out.flush()
                time.sleep(60)
            """)]
        return [sys.executable, str(self.script), str(self.pack), str(self.drops), argv[-1], self.sha]


class Remote:
    program = "mulebox"

    def __init__(self, route):
        self.route, self.whole = route, []

    def download_whole(self, job_id, dest):
        self.whole.append(job_id)
        dest.write_bytes(b"the old way")


def _fetch(tmp_path, **kw):
    remote = Remote(Route(tmp_path, **kw))
    dest = tmp_path / "out" / "files.tar.gz"
    dest.parent.mkdir()
    download_resume.fetch(remote, "job-1", dest, sleep=lambda s: None)
    return remote, dest


def test_a_download_that_drops_goes_on_where_it_stopped(tmp_path):
    remote, dest = _fetch(tmp_path, drops=[300_000, 700_000])
    assert dest.read_bytes() == PACK
    assert [c[-1] for c in remote.route.calls] == ["0", "300000", "700000"]


def test_a_download_with_no_drop_is_one_call(tmp_path):
    remote, dest = _fetch(tmp_path)
    assert dest.read_bytes() == PACK and len(remote.route.calls) == 1


def test_bytes_that_do_not_match_the_named_sha256_are_removed(tmp_path):
    with pytest.raises(download_resume.DownloadError, match="sha256"):
        _fetch(tmp_path, sha="0" * 64)
    assert not (tmp_path / "out" / "files.tar.gz").exists()


def test_too_many_drops_give_up_and_leave_nothing(tmp_path):
    with pytest.raises(download_resume.DownloadError, match="dropped"):
        _fetch(tmp_path, drops=[1000 * (i + 1) for i in range(10)])
    assert not (tmp_path / "out" / "files.tar.gz").exists()


def test_a_gateway_without_it_gets_the_old_download(tmp_path):
    remote, dest = _fetch(tmp_path, refuse="remote.not_allowed")
    assert remote.whole == ["job-1"] and dest.read_bytes() == b"the old way"


def test_any_other_refusal_is_said(tmp_path):
    with pytest.raises(RelayRefused):
        _fetch(tmp_path, refuse="remote.limit")


def test_a_node_error_is_said_as_no_files(tmp_path):
    route = Route(tmp_path)
    route.command = lambda argv: [sys.executable, "-c",
                                  "import sys; sys.stderr.write('mulebox: error not_found: job job-1 has no kept files\\n'); sys.exit(4)"]
    dest = tmp_path / "files.tar.gz"
    with pytest.raises(MuleboxError) as found:
        download_resume.fetch(Remote(route), "job-1", dest, sleep=lambda s: None)
    assert found.value.error_code == "job.no_files" and "no kept files" in str(found.value)


def test_a_stream_that_stalls_is_ended_and_resumed(tmp_path, monkeypatch):
    monkeypatch.setattr(download_resume, "STALL_S", 0.5)
    monkeypatch.setattr(download_resume, "_LOOK_S", 0.05)
    remote, dest = _fetch(tmp_path, stall=True)
    assert dest.read_bytes() == PACK
    assert [argv[-1] for argv in remote.route.calls] == ["0", "1000"]


def test_a_link_ended_by_a_signal_is_a_drop_not_the_nodes_answer(tmp_path):
    remote, dest = _fetch(tmp_path, die=True)
    assert dest.read_bytes() == PACK
    assert [argv[-1] for argv in remote.route.calls] == ["0", "1000"]
