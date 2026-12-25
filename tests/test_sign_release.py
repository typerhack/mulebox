"""tools/sign_release.py with no network: checksums, signed statements, sigstore's pins, the
manifest. gh and sigstore are stand-ins here; the real ones run at each release."""

import base64
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))  # its import of mac_try
_SPEC = importlib.util.spec_from_file_location(
    "sign_release", Path(__file__).parent.parent / "tools" / "sign_release.py")
sign_release = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sign_release)


COMMIT = "c" * 40


def _statement(version="1.86.0", target="x86_64-unknown-linux-musl", runner="github-hosted",
               commit=COMMIT, extra=()):
    subjects = [{"name": f"{p}-{version}-{target}", "digest": {"sha256": f"{i:x}" * 64}}
                for i, p in enumerate(sign_release.PROGRAMS, start=1)
                if p in sign_release.programs(target)]
    subjects.append({"name": f"mulebox-gateway-{version}-{target}.tar.gz",
                     "digest": {"sha256": "f" * 64}})
    return {"subject": subjects + list(extra), "predicate": {"buildDefinition": {
        "internalParameters": {"github": {"runner_environment": runner}},
        "resolvedDependencies": [{"digest": {"gitCommit": commit}}]}}}


def test_the_lead_archive_checksum_is_read_exactly():
    file = "mulebox-gateway-1.86.0-aarch64-apple-darwin.tar.gz"
    assert sign_release.archive_digest(f"{'a' * 64}  {file}\n", file) == "a" * 64
    for text in (f"{'a' * 64}  other.tar.gz", f"{'a' * 63}  {file}",
                 f"{'a' * 64}  {file}\n{'b' * 64}  {file}", ""):
        with pytest.raises(ValueError):
            sign_release.archive_digest(text, file)


def test_the_plain_binaries_come_from_the_signed_statement():
    digests = sign_release.plain_digests(_statement(), "1.86.0", "x86_64-unknown-linux-musl",
                                         COMMIT)
    assert digests == {p: f"{i:x}" * 64 for i, p in enumerate(sign_release.PROGRAMS, start=1)}


def test_a_mac_build_has_no_slices_service_and_needs_none():
    assert "mulebox-slices" in sign_release.programs("x86_64-unknown-linux-musl")
    assert "mulebox-slices" in sign_release.programs("aarch64-unknown-linux-musl")
    for target in ("aarch64-apple-darwin", "x86_64-apple-darwin"):
        assert "mulebox-slices" not in sign_release.programs(target)
        signed = _statement(version="1.86.0", target=target)
        digests = sign_release.plain_digests(signed, "1.86.0", target, COMMIT)
        assert set(digests) == set(sign_release.programs(target))


def test_a_linux_build_without_the_slices_service_is_refused():
    signed = _statement()
    signed["subject"] = [s for s in signed["subject"] if not s["name"].startswith("mulebox-slices")]
    with pytest.raises(ValueError, match="mulebox-slices"):
        sign_release.plain_digests(signed, "1.86.0", "x86_64-unknown-linux-musl", COMMIT)


@pytest.mark.parametrize("signed", [
    _statement(runner="self-hosted"),
    _statement(commit="d" * 40),
    _statement(version="1.85.0"),
    _statement(target="aarch64-apple-darwin"),
    _statement(extra=[{"name": "mulebox-link-1.86.0-x86_64-unknown-linux-musl",
                       "digest": {"sha256": "e" * 64}}]),
])
def test_a_statement_that_does_not_fit_is_refused(signed):
    with pytest.raises(ValueError):
        sign_release.plain_digests(signed, "1.86.0", "x86_64-unknown-linux-musl", COMMIT)


def test_only_an_in_toto_statement_is_read():
    body = base64.b64encode(json.dumps({"subject": []}).encode()).decode()
    assert sign_release.statement({"dsseEnvelope": {
        "payloadType": "application/vnd.in-toto+json", "payload": body}}) == {"subject": []}
    with pytest.raises(ValueError):
        sign_release.statement({"dsseEnvelope": {"payloadType": "text/plain", "payload": body}})


def test_sigstore_is_pinned_to_the_repository_workflow_tag_and_commit(tmp_path):
    argv = sign_release.verify_args(tmp_path / "b.json", "v1.86.0", COMMIT, "a" * 64)
    assert argv[:3] == ["sigstore", "verify", "github"] and argv[-1] == f"sha256:{'a' * 64}"
    pairs = dict(zip(argv[3:-1:2], argv[4:-1:2]))
    assert pairs == {
        "--bundle": str(tmp_path / "b.json"), "--repository": "typerhack/mulebox",
        "--ref": "refs/tags/v1.86.0", "--sha": COMMIT, "--trigger": "push",
        "--cert-identity": "https://github.com/typerhack/mulebox/.github/workflows/"
                           "binaries.yml@refs/tags/v1.86.0"}


def _attestations(monkeypatch, bundles, accepted):
    """gh api gives `bundles`; sigstore accepts the bundles whose index is in `accepted`."""
    raw = json.dumps({"attestations": [{"bundle": b} for b in bundles]})
    monkeypatch.setattr(sign_release, "_run", lambda *argv, cwd=None: raw)

    def sigstore(argv, **_):
        index = int(argv[argv.index("--bundle") + 1].rsplit("-", 1)[1].split(".")[0])
        return subprocess.CompletedProcess(argv, 0 if index in accepted else 1, "",
                                           "ERROR Certificate's GitHubWorkflowSHA does not match")
    monkeypatch.setattr(sign_release.subprocess, "run", sigstore)
    return raw


def _bundle(signed):
    return {"dsseEnvelope": {"payloadType": "application/vnd.in-toto+json",
                             "payload": base64.b64encode(json.dumps(signed).encode()).decode()}}


def test_a_digest_github_has_no_attestation_of_is_refused(monkeypatch, tmp_path):
    def gh(*argv, cwd=None):
        raise SystemExit("gh api: gh: Not Found (HTTP 404)")
    monkeypatch.setattr(sign_release, "_run", gh)
    with pytest.raises(SystemExit, match="none on GitHub"):
        sign_release.checked("v1.86.0", COMMIT, "a" * 64, tmp_path)


def test_a_digest_with_no_attestation_of_this_build_is_refused(monkeypatch, tmp_path):
    _attestations(monkeypatch, [], accepted=set())
    with pytest.raises(SystemExit, match="none on GitHub"):
        sign_release.checked("v1.86.0", COMMIT, "a" * 64, tmp_path)
    _attestations(monkeypatch, [_bundle(_statement())], accepted=set())
    with pytest.raises(SystemExit, match="does not match"):
        sign_release.checked("v1.86.0", COMMIT, "a" * 64, tmp_path)


def test_the_attestation_sigstore_accepts_is_the_one_read(monkeypatch, tmp_path):
    other = _statement(commit="d" * 40)
    raw = _attestations(monkeypatch, [_bundle(other), _bundle(_statement())], accepted={1})
    signed, size = sign_release.checked("v1.86.0", COMMIT, "a" * 64, tmp_path)
    assert signed == _statement() and size == len(raw)


def test_the_manifest_names_each_plain_binary_in_order():
    body = json.loads(sign_release.manifest("1.76.0", "a" * 40, [
        ("mulebox-link", "x86_64-apple-darwin", "b" * 64),
        ("mulebox-gateway", "x86_64-unknown-linux-musl", "a" * 64)]))
    assert body["tag"] == "v1.76.0" and body["format"] == 1
    assert [e["program"] for e in body["files"]] == ["mulebox-gateway", "mulebox-link"]
    assert body["files"][0]["sha256"] == "a" * 64
    with pytest.raises(ValueError):
        sign_release.manifest("1.76.0", "not a commit", [])
    with pytest.raises(ValueError):
        sign_release.manifest("1.76.0", "a" * 40, [("mulebox-link", "x", "A" * 64)])


def test_the_rust_tests_read_what_this_writes():
    fixture = (Path(__file__).parent.parent / "crates" / "mulebox-release" / "tests" / "data"
               / "manifest-from-python.json")
    assert fixture.read_bytes() == sign_release.manifest("1.76.0", "a" * 40, [
        ("mulebox-gateway", "x86_64-unknown-linux-musl", hashlib.sha256(b"gateway").hexdigest()),
        ("mulebox-gateway-upgrade", "x86_64-unknown-linux-musl",
         hashlib.sha256(b"upgrader").hexdigest()),
        ("mulebox", "py3-none-any", hashlib.sha256(b"wheel").hexdigest()),
        ("mulebox", "requirements", hashlib.sha256(b"lock").hexdigest())])


def test_the_targets_are_the_ones_binaries_yml_builds():
    from mulebox.common import rust_release
    assert set(sign_release.TARGETS) == set(rust_release.TARGETS.values())
    workflow = (Path(__file__).parent.parent / ".github" / "workflows" / "binaries.yml").read_text()
    for program in sign_release.PROGRAMS:
        assert program in workflow
    built = sum(len(sign_release.programs(t)) for t in sign_release.TARGETS)
    assert f'-eq {built}' in workflow
    # The Linux-only programs are added for Linux targets only: by the target, never the
    # runner's system, as the macOS targets are built on Linux too.
    linux_only = " ".join(p for p in sign_release.PROGRAMS if p in sign_release.LINUX_ONLY)
    assert f'if [ -z "${{{{ matrix.macos }}}}" ]; then bins="$bins {linux_only}"; fi' in workflow
    assert "RUNNER_OS" not in workflow and "runner.os" not in workflow
    # The plain binaries are attested under the names sign_release.py reads.
    assert 'cp "target/${{ matrix.target }}/release/$bin" "plain/$name"' in workflow
    assert "            plain/*\n" in workflow


def test_a_dropped_connection_is_tried_again_and_a_no_is_not(monkeypatch):
    said = ["gh api: unexpected EOF", "gh api: HTTP 502", None]

    def run(*argv, cwd=None):
        if (error := said.pop(0)) is not None:
            raise SystemExit(error)
        return "ok"

    monkeypatch.setattr(sign_release, "_run", run)
    assert sign_release.fetch("gh", "api", wait=0) == "ok"
    said[:] = ["gh api: Not Found (HTTP 404)", None]
    with pytest.raises(SystemExit, match="404"):
        sign_release.fetch("gh", "api", wait=0)
    said[:] = ["gh api: unexpected EOF"] * 4 + [None]
    with pytest.raises(SystemExit, match="EOF"):
        sign_release.fetch("gh", "api", wait=0)


def test_the_signature_goes_up_before_the_manifest_and_nothing_is_written_over(
        monkeypatch, tmp_path):
    sent, on_github = [], b"sig"

    def gh(*argv, cwd=None):
        assert "--clobber" not in argv or argv[2] == "download"
        if argv[2] == "download":
            (argv[argv.index("--dir") + 1] / "m.json.sig").write_bytes(on_github)
        else:
            sent.append(argv[4].name)

    monkeypatch.setattr(sign_release, "_run", gh)
    out, sig = tmp_path / "m.json", tmp_path / "m.json.sig"
    sig.write_bytes(b"sig")
    for n, there in enumerate((set(), {"m.json.sig"})):  # the second: left by a dropped try
        (work := tmp_path / str(n)).mkdir()
        sign_release.upload("v1.2.3", out, sig, there, work)
    assert sent == ["m.json.sig", "m.json", "m.json"]
    on_github = b"another's"
    (work := tmp_path / "2").mkdir()
    with pytest.raises(SystemExit, match="never changed"):
        sign_release.upload("v1.2.3", out, sig, {"m.json.sig"}, work)
    assert len(sent) == 3


def test_sigstore_out_of_reach_is_not_said_as_a_missing_attestation(monkeypatch):
    import urllib.error

    def refused(url, timeout):
        raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)

    monkeypatch.setattr(sign_release.urllib.request, "urlopen", refused)
    assert "HTTP 403" in sign_release.sigstore_refuses()
    assert "the release is not at fault" in sign_release.sigstore_refuses()
