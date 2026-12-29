"""The screens the dashboard's server answers with by itself (dashboard/screens.py)."""

import asyncio
import base64
import hashlib
import re
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

from mulebox.common import off_mark
from mulebox.dashboard import logo_api, screens, standing
from mulebox.dashboard.server import CSP, build_app
from tests.dashboard.conftest import NOW, fake_app

PAGE = {"Accept": "text/html,*/*"}
STYLE = "body{margin:0}"
SERVED = Path(__file__).resolve().parents[2] / "web" / "src" / "features" / "screens" / "served.tsx"


@pytest.fixture
def visit(data, hub, tmp_path):
    """`visit(path, ...)` -> status, text, headers, from a server with the front end's build."""
    folder = fake_app(tmp_path / "app")
    (folder / "screens").mkdir()
    for name in screens.SCREENS:
        (folder / "screens" / f"{name}.html").write_text(f"<style>{STYLE}</style><h1>{name}</h1>", encoding="utf-8")

    def run(path, headers=PAGE, app_dir=folder):
        async def main():
            app = build_app(data, hub, clock=lambda: NOW, start_hub=False, app_dir=app_dir)
            async with TestClient(TestServer(app)) as client:
                reply = await client.get(path, headers=headers)
                return reply.status, await reply.text(), reply.headers
        return asyncio.run(main())
    return run


def test_an_unknown_page_is_a_screen_whose_own_stylesheet_alone_is_allowed(visit):
    status, text, headers = visit("/nothing")
    assert status == 404 and "<h1>missing</h1>" in text and headers["Cache-Control"] == "no-store"
    digest = base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()
    assert headers["Content-Security-Policy"] == CSP.replace("style-src 'self'", f"style-src 'self' 'sha256-{digest}'")
    assert visit("/")[2]["Content-Security-Policy"] == CSP


@pytest.mark.parametrize("path,headers", [("/api/nothing", PAGE), ("/nothing", {"Accept": "*/*"})])
def test_the_api_and_files_keep_their_short_answers(visit, path, headers):
    status, text, _ = visit(path, headers)
    assert status == 404 and "<h1>" not in text


def test_another_host_is_still_refused_as_before(visit):
    status, text, _ = visit("/nothing", {**PAGE, "Host": "evil.example"})
    assert status == 421 and "<h1>" not in text


@pytest.mark.parametrize("state,name,status", [(None, "broken", 500), ("updating", "updating", 503), ("off", "off", 503)])
def test_a_page_that_fails_says_what_is_known_and_no_detail(visit, monkeypatch, state, name, status):
    def fails(*_):
        raise RuntimeError("/home/alice/secret")
    monkeypatch.setattr(logo_api, "marked", fails)
    monkeypatch.setattr(standing, "standing", lambda data: state)
    got, text, _ = visit("/")
    assert got == status and f"<h1>{name}</h1>" in text and "alice" not in text


def test_without_a_build_the_same_is_said_plainly(visit, tmp_path):
    status, text, headers = visit("/nothing", app_dir=tmp_path / "none")
    assert status == 404 and "Nothing at this address" in text and headers["Content-Security-Policy"] == CSP


def test_why_nothing_shows_is_an_upgrade_that_installs_or_the_mark_of_off(data, monkeypatch):
    upgrade = {"kind": "upgrade", "target": "build-1", "state": "running"}
    assert standing.installs([upgrade], "build-1")
    for other in ({"state": "queued"}, {"target": "build-2"}, {"kind": "restart"}):
        assert not standing.installs([{**upgrade, **other}], "build-1")
    assert not standing.installs([{**upgrade, "target": None}], None)
    monkeypatch.setattr(off_mark, "read", lambda: None)
    assert standing.standing(data) is None
    monkeypatch.setattr(off_mark, "read", lambda: {"at": 1.0})
    assert standing.standing(data) == "off"


@pytest.mark.skipif(not SERVED.is_file(), reason="no web/ beside the package")
def test_the_front_end_makes_every_screen_the_server_names_and_the_package_ships_them():
    assert '"app/screens/*"' in (SERVED.parents[4] / "pyproject.toml").read_text(encoding="utf-8")
    text = SERVED.read_text(encoding="utf-8").partition("export const SERVED")[2]
    made = set(re.findall(r'^  "?([a-z-]+)"?: \{$', text, re.MULTILINE))
    assert made == set(screens.SCREENS)
    for name, screen in screens.SCREENS.items():
        assert f'title: "{screen.title}"' in text, name
