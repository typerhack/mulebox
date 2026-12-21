"""A signed release, fetched and checked by the node itself, made into the same bundle a dev
machine sends (design.md, Upgrading the node from away, M27.20; the waiter: upgrade_fetch.py).

Only from the GitHub release of that exact tag, over https, redirects followed only to GitHub's
own hosts, each file capped in size. Checked in this order, nothing read before its check:
1. the manifest's signature, by this node's installed `mulebox-link verify-release` (keys
   compiled in), never a downloaded program;
2. the version asked, the manifest's version and tag, and the wheel's name and own version, one;
3. the wheel against the manifest's `mulebox`/`py3-none-any` digest, then the lock taken out of it
   against `mulebox`/`requirements`, then each gateway program against its own entry
   (rust_release.fetch checks its archive's `.sha256` first).
Any failure says which: `upgrade.not_signed` (no manifest yet), `upgrade.fetch_failed`,
`upgrade.check_failed` (never retried: a possible attack), `upgrade.unsupported`.
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import tempfile
import urllib.parse
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common import rust_release
from mulebox.common.errors import MuleboxError
from mulebox.common.rust_release import Asset, NoRelease, ReleaseError

HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
MANIFEST_MAX = 64 * 1024
SIG_MAX = 4 * 1024
WHEEL_MAX = 32 * 1024 * 1024
ARCHIVE_MAX = 64 * 1024 * 1024
FILE_MAX = 1024 * 1024  # one installer file taken out of the wheel
MACHINE = "mulebox/machine/"
INSTALLER = ("install.sh", "venv.sh", "requirements.lock", "node.toml.example")
UPGRADER = "mulebox-gateway-upgrade"

Get = Callable[[str, int], bytes]


class NotSigned(MuleboxError):
    error_code = "upgrade.not_signed"


class FetchFailed(MuleboxError):
    error_code = "upgrade.fetch_failed"


class CheckFailed(MuleboxError):
    error_code = "upgrade.check_failed"


class Unsupported(MuleboxError):
    error_code = "upgrade.unsupported"


def url(version: str, file: str) -> str:
    return f"{rust_release.REPOSITORY}/releases/download/v{version}/{file}"


class _GitHubOnly(rust_release._HttpsOnly):  # noqa: SLF001 (one module's https rule, narrowed)
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        host = urllib.parse.urlsplit(newurl).hostname or ""
        if host not in HOSTS:
            raise FetchFailed(f"a download was sent to {host}, which is not GitHub's")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(address: str, most: int) -> bytes:
    """The bytes at a GitHub release address, at most `most`; NoRelease for a 404."""
    import urllib.error
    import urllib.request

    opener = urllib.request.build_opener(_GitHubOnly())
    try:
        with opener.open(urllib.request.Request(address, headers={"User-Agent": "mulebox"}),
                         timeout=rust_release.TIMEOUT_S) as answer:
            body = answer.read(most + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise NoRelease(f"{address} does not exist") from None
        raise FetchFailed(f"{address}: HTTP {exc.code}") from None
    except (urllib.error.URLError, OSError) as exc:
        raise FetchFailed(f"{address} could not be downloaded: {exc}") from None
    if len(body) > most:
        raise FetchFailed(f"{address} is larger than {most // 1024} KB")
    return body


def verified(manifest: bytes, sig: bytes, link: Path) -> dict[str, Any]:
    """The manifest, once this node's own mulebox-link checked its signature."""
    if not link.is_file():
        raise Unsupported(f"{link} is missing, so this node cannot check a release; upgrade it "
                          "once at home with `mulebox setup`")
    with tempfile.TemporaryDirectory(prefix="mulebox-release-") as folder:
        paths = Path(folder, "manifest.json"), Path(folder, "manifest.sig")
        paths[0].write_bytes(manifest)
        paths[1].write_bytes(sig)
        done = subprocess.run([str(link), "verify-release", *map(str, paths)],
                              capture_output=True, text=True, timeout=30, check=False)
    if done.returncode != 0:
        raise CheckFailed(f"the release's manifest is not signed by a key this node trusts: "
                          f"{done.stderr.strip()[-300:]}")
    return json.loads(done.stdout)


def digest_of(manifest: dict[str, Any], program: str, target: str) -> str:
    found = [f["sha256"] for f in manifest["files"]
             if f["program"] == program and f["target"] == target]
    if len(found) != 1:
        raise CheckFailed(f"release {manifest['version']} names no {program} for {target}"
                          + (" (released before 1.156.0, which a node cannot upgrade to from "
                             "away)" if program == "mulebox" else ""))
    return found[0]


def _checked(body: bytes, wanted: str, what: str) -> bytes:
    if hashlib.sha256(body).hexdigest() != wanted:
        raise CheckFailed(f"{what} is not the one the signed manifest names")
    return body


def wheel_name(version: str) -> str:
    return f"mulebox-{version}-py3-none-any.whl"


def installer_files(wheel: bytes, version: str) -> dict[str, bytes]:
    """install.sh and its files out of a checked wheel, whose own version must be `version`."""
    try:
        with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
            meta = archive.read(f"mulebox-{version}.dist-info/METADATA").decode("utf-8", "replace")
            if f"\nVersion: {version}\n" not in meta:
                raise CheckFailed(f"the wheel does not say it is mulebox {version}")
            files = {}
            for name in INSTALLER:
                info = archive.getinfo(MACHINE + name)
                if info.file_size > FILE_MAX:
                    raise CheckFailed(f"the wheel's {name} is too large")
                files[name] = archive.read(info)
    except (KeyError, zipfile.BadZipFile) as exc:
        raise CheckFailed(f"the wheel does not hold mulebox {version}'s installer: {exc}") from None
    return files


def fetch(version: str, target: str | None, programs: list[str], link: Path,
          get: Get = download) -> dict[str, bytes]:
    """{bundle path: bytes} of release `version`: the wheel, the installer's files and, for each
    of `programs` the node's upgrader keeps, the gateway's `rust/` files."""
    try:
        manifest_bytes = get(url(version, f"mulebox-{version}-manifest.json"), MANIFEST_MAX)
        sig = get(url(version, f"mulebox-{version}-manifest.json.sig"), SIG_MAX)
    except NoRelease:
        raise NotSigned(f"release {version} has no signed manifest yet; it is signed by the "
                        "owner after it is built: wait for that, then ask again") from None
    manifest = verified(manifest_bytes, sig, link)
    if manifest.get("version") != version or manifest.get("tag") != f"v{version}":
        raise CheckFailed(f"the signed manifest is of {manifest.get('version')}, not {version}")
    try:
        wheel = _checked(get(url(version, wheel_name(version)), WHEEL_MAX),
                         digest_of(manifest, "mulebox", "py3-none-any"), "the wheel")
        files = installer_files(wheel, version)
        _checked(files["requirements.lock"], digest_of(manifest, "mulebox", "requirements"),
                 "the dependency lock")
        bundle = {wheel_name(version): wheel, **files}
        if programs and target is not None:
            bundle["rust/manifest.json"], bundle["rust/manifest.sig"] = manifest_bytes, sig
            for name in (*programs, UPGRADER):
                body = rust_release.fetch(Asset(name, version, target),
                                          lambda address: get(address, ARCHIVE_MAX))
                bundle[f"rust/{name}"] = _checked(body, digest_of(manifest, name, target), name)
    except NoRelease as exc:
        raise FetchFailed(f"release {version} lacks a file: {exc}") from None
    except ReleaseError as exc:
        raise CheckFailed(str(exc)) from None
    return bundle


def write(folder: Path, bundle: dict[str, bytes]) -> None:
    """The bundle's files into `folder` (made by the caller, under the node's roots)."""
    for name, body in bundle.items():
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(body)
        if name.endswith(".sh"):
            path.chmod(0o755)
