"""What a job's log says after a long apt download (worker/fetch_note.py)."""

from mulebox.worker.logtail import LogTailer


def tail(tmp_path, clock, lines):
    log = tmp_path / "out.log"
    tailer = LogTailer(log, "job-1", "att-1", lambda *a, **k: None, clock=lambda: clock[0])
    for at, line in lines:
        clock[0] = at
        with open(log, "a", encoding="utf-8") as out:
            out.write(line + "\n")
        tailer.read_new()
    return b"".join(piece for _, piece in tailer._queue).decode()


def run(at, seconds, took="5min 0s"):
    return [(at, "Need to get 76.8 MB of archives."),
            (at + 1, "Get:1 http://deb.example/debian main amd64 a amd64 1 [76.8 MB]"),
            (at + seconds, f"Fetched 76.8 MB in {took} (256 kB/s)")]


def test_a_long_apt_download_is_named_once_with_where_the_fix_is(tmp_path):
    text = tail(tmp_path, [0.0], run(0, 1) + run(400, 300))
    assert text.count("mulebox: apt took 5 min to download 76.8 MB") == 1
    assert "`mulebox guide downloads`" in text


def test_a_short_one_says_nothing(tmp_path):
    assert "mulebox:" not in tail(tmp_path, [0.0], run(0, 200, "20s"))


def test_another_long_download_names_the_download_step(tmp_path):
    text = tail(tmp_path, [0.0], [(0, "Downloading Chromium 141.0.7390.37 (playwright build v1194) from https://cdn.example"),
                                  (1, "|                    |   0% of 173.7 MiB"), (150, "|■■■■■■■■■■■■■■■■■■■■| 100% of 173.7 MiB")])
    assert text.count("`download:` line in .mulebox.yml") == 1 and "apt" not in text
