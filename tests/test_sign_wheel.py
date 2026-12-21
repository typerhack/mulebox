"""tools/sign_wheel.py with no network: the wheel's digest from PyPI, GitHub and the attestation,
all three one; the lock read exactly and every file in it one PyPI has (M27.20)."""

import hashlib
import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "sign_wheel", Path(__file__).parent.parent / "tools" / "sign_wheel.py")
sign_wheel = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sign_wheel)

COMMIT = "c" * 40
WHEEL = "mulebox-1.156.0-py3-none-any.whl"
DIGEST = "d" * 64
LOCK = (b"pyyaml==6.0.3 \\\n    --hash=sha256:" + b"1" * 64 + b" \\\n    --hash=sha256:"
        + b"2" * 64 + b"\n    # via mulebox\ntyping-extensions==4.16.0 ; python_full_version < '3.13'"
        b" \\\n    --hash=sha256:" + b"3" * 64 + b"\n")


def _pypi(path):
    files = {"mulebox/1.156.0": [(WHEEL, DIGEST), ("mulebox-1.156.0.tar.gz", "e" * 64)],
             "pyyaml/6.0.3": [("a.whl", "1" * 64), ("b.whl", "2" * 64), ("c.whl", "4" * 64)],
             "typing-extensions/4.16.0": [("t.whl", "3" * 64)]}[path]
    return {"urls": [{"filename": f, "digests": {"sha256": d}} for f, d in files]}


def _statement(name=WHEEL, digest=DIGEST, runner="github-hosted", commit=COMMIT):
    return {"subject": [{"name": name, "digest": {"sha256": digest}}],
            "predicate": {"buildDefinition": {
                "internalParameters": {"github": {"runner_environment": runner}},
                "resolvedDependencies": [{"digest": {"gitCommit": commit}}]}}}


ASSETS = [{"name": WHEEL, "digest": f"sha256:{DIGEST}"}, {"name": "other", "digest": None}]


def test_the_entries_name_the_wheel_and_the_lock():
    asked = []
    got = sign_wheel.entries("v1.156.0", COMMIT, ASSETS, LOCK,
                             lambda *a: asked.append(a) or _statement(), _pypi)
    assert got == [("mulebox", "py3-none-any", DIGEST),
                   ("mulebox", "requirements", hashlib.sha256(LOCK).hexdigest())]
    assert asked == [("v1.156.0", COMMIT, DIGEST)]  # the attestation of PyPI's digest


def test_a_wheel_on_github_that_is_not_pypi_s_is_refused():
    swapped = [{"name": WHEEL, "digest": f"sha256:{'f' * 64}"}]
    with pytest.raises(ValueError, match="not the bytes PyPI has"):
        sign_wheel.entries("v1.156.0", COMMIT, swapped, LOCK, lambda *a: _statement(), _pypi)


def test_a_release_without_the_wheel_is_refused():
    with pytest.raises(ValueError, match="0 files named"):
        sign_wheel.entries("v1.156.0", COMMIT, ASSETS[1:], LOCK, lambda *a: _statement(), _pypi)


@pytest.mark.parametrize("signed", [_statement(name="other.whl"), _statement(digest="0" * 64),
                                    _statement(runner="self-hosted"), _statement(commit="b" * 40)])
def test_an_attestation_that_does_not_fit_is_refused(signed):
    with pytest.raises(ValueError):
        sign_wheel.attested_wheel(signed, WHEEL, DIGEST, COMMIT)


def test_the_lock_is_read_pin_by_pin():
    pins = sign_wheel.lock_pins(LOCK.decode())
    assert pins == {("pyyaml", "6.0.3"): {"1" * 64, "2" * 64},
                    ("typing-extensions", "4.16.0"): {"3" * 64}}
    for text in ("", "pyyaml==6.0.3\n", "pyyaml>=6 --hash=sha256:" + "1" * 64):
        with pytest.raises(ValueError):
            sign_wheel.lock_pins(text)


def test_a_lock_naming_a_file_pypi_does_not_have_is_refused():
    foreign = LOCK.replace(b"2" * 64, b"9" * 64)
    with pytest.raises(ValueError, match="PyPI does not have"):
        sign_wheel.entries("v1.156.0", COMMIT, ASSETS, foreign, lambda *a: _statement(), _pypi)


def test_the_repository_s_lock_reads():
    lock = Path(__file__).parent.parent / sign_wheel.LOCK
    assert ("aiohttp", "3.14.5") in sign_wheel.lock_pins(lock.read_text())
