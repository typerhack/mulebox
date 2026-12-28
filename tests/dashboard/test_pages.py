"""What `/` serves: the React build when there is one, a 503 page that says how to get one
otherwise, all under the same guards. The classic page is gone, and so are its routes."""

import asyncio
import gzip
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
from aiohttp.test_utils import TestClient, TestServer

from mulebox.dashboard import login, pages
from mulebox.dashboard.server import CSP, build_app
from tests.dashboard.conftest import NOW, fake_app

WEB = Path(__file__).resolve().parents[2] / "web"


@pytest.fixture
def serve(data, hub, tmp_path):
    def run(fn, built):
        folder = fake_app(tmp_path / "app") if built else tmp_path / "app"

        async def main():
            app = build_app(data, hub, clock=lambda: NOW, start_hub=False, app_dir=folder)
            async with TestClient(TestServer(app)) as client:
                return await fn(client)
        return asyncio.run(main())
    return run


async def fetch(client, path, **options):
    reply = await client.get(path, **options)
    return reply.status, await reply.text(), reply.headers


def test_without_a_build_the_page_says_how_to_build_it_and_the_api_works(serve):
    async def go(client):
        return [await fetch(client, path) for path in ("/", "/api/queue", "/healthz", "/app/index.html")]
    root, api, health, app = serve(go, built=False)
    assert root[0] == 503 and "text/html" in root[2]["Content-Type"]
    assert "npm run build" in root[1] and "web/" in root[1] and "release" in root[1]
    assert root[2]["Content-Security-Policy"] == CSP and root[2]["Cache-Control"] == "no-store"
    assert "<script" not in root[1] and "style" not in root[1]
    assert api[0] == 200 and health[0] == 200
    assert app[0] == 404


def test_with_a_build_the_react_app_is_the_page(serve):
    async def go(client):
        return [await fetch(client, path) for path in ("/", "/app/assets/index-abc.js", "/app/assets/none.js")]
    root, script, missing = serve(go, built=True)
    assert root[0] == 200 and "react" in root[1]
    assert script[0] == 200 and "javascript" in script[2]["Content-Type"]
    assert missing[0] == 404


def test_a_browser_gets_the_compressed_copy_it_takes_and_keeps_a_file_named_by_its_hash(serve, tmp_path):
    folder = fake_app(tmp_path / "app")
    script = folder / "assets" / "index-abc.js"
    plain = script.read_bytes()
    (folder / "assets" / "index-abc.js.gz").write_bytes(gzip.compress(plain))
    (folder / "assets" / "index-abc.js.br").write_bytes(b"brotli")

    async def go(client):
        out = {}
        for takes in ("gzip, deflate, br", "gzip, deflate", "identity"):
            async with client.get("/app/assets/index-abc.js", headers={"Accept-Encoding": takes},
                                  auto_decompress=False) as reply:
                out[takes] = (await reply.read(), reply.headers)
        return out, (await fetch(client, "/app/assets/none.js"))[2]
    sent, missing = serve(go, built=True)
    for takes, encoding, body in (("gzip, deflate, br", "br", b"brotli"), ("gzip, deflate", "gzip", None),
                                  ("identity", None, plain)):
        got, headers = sent[takes]
        assert headers.get("Content-Encoding") == encoding, takes
        assert (gzip.decompress(got) if body is None else got) == (plain if body is None else body)
        assert "javascript" in headers["Content-Type"] and "immutable" in headers["Cache-Control"]
    assert missing["Cache-Control"] == "no-cache"  # a file not there yet is asked for again


@pytest.mark.parametrize("built", [False, True])
def test_the_classic_routes_are_gone(serve, built):
    async def go(client):
        return [(await fetch(client, path))[0] for path in ("/classic/", "/static/style.css", "/static/app.js")]
    assert serve(go, built=built) == [404, 404, 404]


@pytest.mark.parametrize("built", [False, True])
def test_every_page_and_file_keeps_the_guards(serve, built):
    paths = ["/"] + (["/app/assets/index-abc.js", "/app/login.css"] if built else [])

    async def go(client):
        good = [await fetch(client, path) for path in paths]
        bad = [await fetch(client, path, headers={"Host": "evil.example"}) for path in paths]
        return good, bad
    good, bad = serve(go, built=built)
    for path, (status, _, headers) in zip(paths, good):
        assert status == (200 if built else 503)
        assert headers["Content-Security-Policy"] == CSP
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Referrer-Policy"] == "no-referrer"
        assert headers["X-Frame-Options"] == "DENY"
        kept = "private, max-age=31536000, immutable" if path.startswith("/app/assets/") else "no-cache"
        assert headers["Cache-Control"] == (kept if built else "no-store")
    assert [status for status, _, _ in bad] == [421] * len(paths)


def test_the_policy_lets_the_bundled_fonts_load_and_nothing_from_elsewhere():
    assert "font-src 'self'" in CSP and "default-src 'none'" in CSP
    assert "unsafe" not in CSP and "data:" not in CSP and "http" not in CSP


def test_the_app_folder_is_the_one_in_the_package(tmp_path):
    assert pages.APP_DIR == Path(pages.__file__).with_name("app")
    assert not pages.has_app(tmp_path / "app") and not pages.has_app(None)


def test_a_way_out_of_the_app_folder_is_refused(serve, tmp_path):
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")

    async def go(client):
        return await fetch(client, "/app/%2e%2e/secret.txt")
    assert serve(go, built=True)[0] in (403, 404)


def test_only_the_sign_in_page_and_what_it_loads_are_public():
    assert login.is_public("/login") and login.is_public("/app/login.css")
    assert login.is_public("/app/theme.js")
    assert login.is_public("/app/fonts/geist-latin-wght-normal.woff2")
    assert login.is_public("/app/icons/c.svg")
    for path in ("/", "/app/index.html", "/app/login.html", "/app/assets/index-abc.js",
                 "/app/fonts/../index.html", "/app/fontsx/a", "/app/icons/../index.html", "/api/queue", "/static/style.css"):
        assert not login.is_public(path), path


@pytest.mark.skipif(not (WEB / "login.html").is_file(), reason="no web/ beside the package")
def test_the_sign_in_source_works_under_the_policy_and_keeps_its_contract():
    page = (WEB / "login.html").read_text(encoding="utf-8")
    assert login.MARKER in page and 'action="/login"' in page and 'name="password"' in page
    # One script, a file of ours: the policy allows no inline code.
    assert re.findall(r"<script[^>]*>", page) == ['<script src="/theme.js">']
    assert "<!--marks-->" in page and "/icons/e.svg" in page
    assert "style=" not in page and not re.search(r"\son\w+=", page)
    assert "http://" not in page and "https://" not in page
    assert 'href="/src/login/login.css"' in page
    config = (WEB / "vite.config.ts").read_text(encoding="utf-8")
    assert '"login.css"' in config and '"fonts/[name][extname]"' in config  # PUBLIC_PATHS' names


@pytest.mark.skipif(not (WEB / "public" / "icons").is_dir(), reason="no web/ beside the package")
def test_every_tab_icon_is_well_formed_and_has_a_home_screen_copy():
    # A browser shows no icon at all for an SVG that is not well-formed XML, such as one with
    # `--` inside a comment (1.57.0 shipped four).
    icons = WEB / "public" / "icons"
    marks = sorted(path.stem for path in icons.glob("*.svg"))
    assert marks == ["a", "b", "c", "d", "e"]
    for mark in marks:
        root = ElementTree.parse(icons / f"{mark}.svg").getroot()
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert (icons / f"{mark}-180.png").read_bytes().startswith(b"\x89PNG")
