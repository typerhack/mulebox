"""Progress of a transfer through the relay (client/transfer_progress.py, M27.21)."""

import io
import json

from mulebox.client import json_end
from mulebox.client.transfer_progress import Progress


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def progress(kind="download", total=4_000_000, tty=False, as_json=False):
    out, clock = io.StringIO(), Clock()
    return Progress(kind, total, out=out, clock=clock, tty=tty, as_json=as_json), out, clock


def test_a_transfer_that_ends_quickly_says_nothing():
    p, out, clock = progress()
    p.at(1_000_000)
    clock.now += 1.0
    p.at(4_000_000)
    p.finish()
    assert out.getvalue() == ""


def test_without_a_terminal_a_line_every_ten_seconds_with_speed_and_time_left():
    p, out, clock = progress()
    for _ in range(12):  # 100 KB a second
        clock.now += 1.0
        p.advance(100_000)
    lines = out.getvalue().splitlines()
    assert lines == ["mulebox: fetching the files: 200.0 KB of 4.0 MB (5%), 100.0 KB/s, "
                     "about 38s left",
                     "mulebox: fetching the files: 1.2 MB of 4.0 MB (30%), 100.0 KB/s, "
                     "about 28s left"]
    p.finish()
    assert out.getvalue().splitlines()[-1] == ("mulebox: fetching the files: 1.2 MB of 4.0 MB "
                                               "(30%), done in 12s")


def test_at_a_terminal_one_line_is_rewritten_and_ended_before_other_words():
    p, out, clock = progress("upload", 2_000_000, tty=True)
    for _ in range(6):
        clock.now += 0.5
        p.advance(100_000)
    shown = out.getvalue()
    assert shown.count("\r\033[K") == 3 and "\n" not in shown
    assert "sending the snapshot: 600.0 KB of 2.0 MB (30%)" in shown
    p.pause()  # the caller prints that the connection dropped
    assert out.getvalue().endswith("\n")


def test_a_resume_starts_the_speed_again():
    p, out, clock = progress()
    for _ in range(5):
        clock.now += 1.0
        p.advance(500_000)  # fast before the drop
    clock.now += 30.0
    p.at(2_500_000, resumed=True)
    assert p.speed() is None and p.resumes == 1
    clock.now += 2.0
    p.at(2_520_000)
    assert round(p.speed()) == 10_000
    assert "resumed" not in out.getvalue()  # the caller says it in its own words


def test_a_download_learns_its_size_from_the_head():
    p, out, clock = progress(total=None)
    clock.now += 3.0
    p.at(50_000)
    assert out.getvalue() == "mulebox: fetching the files: 50.0 KB, 16.7 KB/s\n"  # no time left
    p.sized(100_000)
    assert "of 100.0 KB (50%)" in p.words()


def test_with_json_events_on_stderr_and_the_transfers_in_the_end_object():
    end = io.StringIO()
    with json_end.collecting(end) as finish:
        p, out, clock = progress("delta", 1_000_000, as_json=True)
        for _ in range(3):
            clock.now += 1.0
            p.advance(100_000)
        clock.now += 5.0
        p.at(500_000, resumed=True)
        p.at(1_000_000)
        p.finish()
    finish(0)
    events = [json.loads(line) for line in out.getvalue().splitlines()]
    assert events[0] == {"event": "transfer", "kind": "delta", "state": "moving",
                         "bytes": 200_000, "total": 1_000_000, "bytes_s": 100_000,
                         "left_s": 8, "resumes": 0}
    assert [e["state"] for e in events] == ["moving", "resumed", "done"]
    said = json.loads(end.getvalue())
    assert said["transfers"] == [{"kind": "delta", "bytes": 1_000_000, "total": 1_000_000,
                                  "resumes": 1, "seconds": 8.0}]


def test_a_file_through_the_counting_pipe_arrives_whole_and_counted(tmp_path):
    from mulebox.client import sshio

    source = tmp_path / "snapshot"
    source.write_bytes(b"x" * 300_000)
    p, _, _ = progress("upload", 300_000)
    result = sshio.run_with_file("build-1", ["mulebox"], source, offset=100_000,
                                 command=["sh", "-c", "wc -c"], progress=p)
    assert result.exit_code == 0 and result.stdout.strip() == b"200000"
    assert p.done == 200_000


def test_an_upload_all_with_the_link_says_the_node_is_still_taking_it_in():
    p, out, clock = progress("upload", 1_000_000)
    clock.now += 3.0
    p.at(1_000_000)
    p.handed()
    assert out.getvalue().splitlines()[-1] == ("mulebox: sending the snapshot: all 1.0 MB handed "
                                               "to the link; the node is still taking it in")


def test_the_counting_pipe_says_handed_when_the_node_is_slow_to_answer(tmp_path, monkeypatch):
    from mulebox.client import sshio, transfer_progress

    monkeypatch.setattr(transfer_progress, "QUIET_S", 0.05)
    source = tmp_path / "snapshot"
    source.write_bytes(b"x" * 1000)
    p, out, _ = progress("upload", 1000)
    sshio.run_with_file("build-1", ["mulebox"], source, progress=p,
                        command=["sh", "-c", "cat > /dev/null; sleep 0.3; echo ok"])
    assert "handed to the link" in out.getvalue()
