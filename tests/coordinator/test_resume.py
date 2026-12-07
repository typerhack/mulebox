"""Uploads that resume after a drop (coordinator/resume.py)."""

import io
import os

import pytest

from mulebox.coordinator import resume
from mulebox.coordinator.errors import BadRequest, TooLarge

from .helpers import snapshot, submit

DATA, SHA = snapshot(b"0123456789" * 1000)
SIZE = str(len(DATA))


def _send(store, staging, job, data, offset, size=SIZE, sha=SHA):
    return resume.accept(store, staging, job, sha, size, str(offset), io.BytesIO(data), 1001.0)


def _at(job, have):
    return {"job_id": job, "state": "uploading", "resume_at": have}


def _part(staging, job):
    return staging.uploads_dir / resume.part_name(job, SHA)


def test_a_whole_snapshot_in_one_stream_queues_the_job(store, staging):
    job = submit(store, staging)
    body = _send(store, staging, job, DATA, 0)
    assert body["state"] == "queued"
    assert staging.upload_path(job).read_bytes() == DATA
    assert not _part(staging, job).exists()


def test_a_stream_that_ends_early_is_kept_and_the_rest_resumes(store, staging):
    job = submit(store, staging)
    assert _send(store, staging, job, DATA[:3000], 0) == _at(job, 3000)
    assert _part(staging, job).stat().st_size == 3000
    # A retry from 0, or the question with nothing sent, is told where to go on.
    assert _send(store, staging, job, DATA, 0) == _at(job, 3000)
    assert _send(store, staging, job, b"", len(DATA)) == _at(job, 3000)
    assert _send(store, staging, job, DATA[3000:], 3000)["state"] == "queued"
    assert staging.upload_path(job).read_bytes() == DATA


def test_all_bytes_there_but_the_reply_lost_is_taken_on_the_question(store, staging):
    job = submit(store, staging)
    _part(staging, job).parent.mkdir(parents=True, exist_ok=True)
    _part(staging, job).write_bytes(DATA)
    assert _send(store, staging, job, b"", len(DATA))["state"] == "queued"


def test_bytes_that_do_not_match_are_dropped_and_sent_again(store, staging):
    job = submit(store, staging)
    with pytest.raises(BadRequest):
        _send(store, staging, job, b"x" * len(DATA), 0)
    assert _part(staging, job).stat().st_size == 0
    assert _send(store, staging, job, DATA, 0)["state"] == "queued"


def test_no_more_than_the_named_size_and_no_odd_words(store, staging):
    job = submit(store, staging)
    with pytest.raises(TooLarge):
        _send(store, staging, job, DATA + b"!", 0)
    for size, offset in (("-1", 0), ("1e9", 0), (str(1 << 40), 0)):
        with pytest.raises(BadRequest):
            _send(store, staging, job, b"", offset, size=size)
    with pytest.raises(BadRequest):
        _send(store, staging, job, b"", 0, sha="ab")


def test_a_partial_longer_than_the_snapshot_starts_again(store, staging):
    job = submit(store, staging)
    _part(staging, job).parent.mkdir(parents=True, exist_ok=True)
    _part(staging, job).write_bytes(DATA + DATA)
    assert _send(store, staging, job, DATA, 0)["state"] == "queued"


def test_recovery_removes_it_with_the_jobs_other_temporary_uploads(store, staging):
    job = submit(store, staging)
    _send(store, staging, job, DATA[:10], 0)
    assert (job, True) in staging.upload_entries()
    staging.remove_upload_entry(job, True)
    assert not os.path.exists(_part(staging, job))


def test_one_partial_per_job_whatever_snapshots_a_device_names(store, staging):
    job = submit(store, staging)
    other, other_sha = snapshot(b"another snapshot" * 100)
    _send(store, staging, job, other[:100], 0, size=str(len(other)), sha=other_sha)
    _send(store, staging, job, DATA[:100], 0)
    parts = [p.name for p in staging.uploads_dir.iterdir() if "resume-" in p.name
             and "lock" not in p.name]
    assert parts == [resume.part_name(job, SHA)]


def test_a_repeat_after_the_reply_was_lost_gets_the_jobs_status(store, staging):
    job = submit(store, staging)
    assert _send(store, staging, job, DATA, 0)["state"] == "queued"
    assert _send(store, staging, job, b"", len(DATA))["state"] == "queued"


def test_ending_the_job_removes_its_partial(store, staging):
    job = submit(store, staging)
    _send(store, staging, job, DATA[:100], 0)
    staging.remove_upload(job)
    assert not _part(staging, job).exists()
