"""The documentation screenshots, from the dashboard's stand-in data (web/dev, `npm run dev`).

Starts the stand-in with Vite, drives headless Chrome over the DevTools protocol (aiohttp is
already a dependency) and writes PNGs to docs/images/. Every name in them is made up by
web/dev/fixtures.ts, so no real machine, project or address can reach a picture. The pictures are
listed in shots.py. Run from a
checkout with web/node_modules installed:

    .venv/bin/python tools/screenshots.py            # every shot
    .venv/bin/python tools/screenshots.py queue-dark # only the named ones
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import aiohttp

import terminal_page
from shots import SHOTS, Shot

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
SCALE = 1.5


def shrink(path: Path) -> None:
    """256 colors, a third of the size with no difference to see; as it is without ImageMagick."""
    if magick := shutil.which("magick"):
        subprocess.run([magick, str(path), "-dither", "None", "-colors", "256",
                        "-define", "png:compression-level=9", f"PNG8:{path}"], check=True)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_vite(env: dict[str, str]) -> tuple[subprocess.Popen, str]:
    port = free_port()
    proc = subprocess.Popen(["npx", "vite", "--host", "127.0.0.1", "--port", str(port), "--strictPort"], cwd=ROOT / "web",
                            env={**os.environ, **env}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/app/"
    for _ in range(60):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return proc, url
        except OSError:
            time.sleep(0.25)
    proc.terminate()
    raise SystemExit("the stand-in did not start; is web/node_modules installed?")


class Page:
    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        self.ws, self.next_id = ws, 0

    async def send(self, method: str, **params):
        self.next_id += 1
        await self.ws.send_json({"id": self.next_id, "method": method, "params": params})
        async for msg in self.ws:
            body = json.loads(msg.data)
            if body.get("id") == self.next_id:
                if "error" in body:
                    raise RuntimeError(f"{method}: {body['error']}")
                return body.get("result", {})
        raise RuntimeError("the browser closed the connection")

    async def eval(self, expression: str):
        result = await self.send("Runtime.evaluate", expression=expression, awaitPromise=True,
                                 returnByValue=True)
        return result.get("result", {}).get("value")


async def job_route(base: str, which: str) -> str:
    """`#/job/<id>` of the first running job of a kind (agent or runner) in the stand-in."""
    kind = {"running-agent": "job", "running-runner": "runner"}[which]
    async with aiohttp.ClientSession() as http, http.get(base.split("/app/")[0] + "/api/queue") as reply:
        queue = await reply.json()
    row = next(r for r in queue["running"] if r.get("kind", "job") == kind)
    return f"#/job/{row['job_id']}"


async def take(page: Page, shot: Shot, base: str | None) -> None:
    mobile = shot.width < 520
    await page.send("Emulation.setDeviceMetricsOverride", width=shot.width, height=shot.height,
                    deviceScaleFactor=SCALE, mobile=mobile)
    await page.send("Emulation.setEmulatedMedia",
                    features=[{"name": "prefers-color-scheme", "value": shot.theme}])
    if shot.route.startswith("file:"):
        await page.send("Page.navigate", url=(ROOT / "docs" / shot.route[5:]).as_uri())
        await asyncio.sleep(1)
    elif shot.route.startswith("text:"):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "terminal.html"
            file.write_text(terminal_page.html(shot.route[5:], shot.theme), encoding="utf-8")
            await page.send("Page.navigate", url=file.as_uri())
            await asyncio.sleep(1)
        height = await page.eval("Math.ceil(document.body.getBoundingClientRect().height)")
        await page.send("Emulation.setDeviceMetricsOverride", width=shot.width, height=height,
                        deviceScaleFactor=SCALE, mobile=False)
    elif shot.route.startswith("page:"):
        await page.send("Page.navigate", url=base + shot.route[5:])
        await asyncio.sleep(1)  # the page keeps this browser's theme, so not the last shot's
        await page.eval(f"localStorage.clear(); localStorage.setItem('mulebox-theme', {json.dumps(shot.theme)});")
        await page.send("Page.reload", ignoreCache=True)
    else:
        route = await job_route(base, shot.route[4:]) if shot.route.startswith("job:") else shot.route
        await page.send("Page.navigate", url=base)
        await asyncio.sleep(1)
        stored = {"mulebox-theme": shot.theme, **shot.prefs}
        await page.eval("localStorage.clear();" + "".join(
            f"localStorage.setItem({json.dumps(k)}, {json.dumps(v)});" for k, v in stored.items()))
        await page.send("Page.reload", ignoreCache=True)  # the stored theme and views apply on load
        await asyncio.sleep(1.5)
        await page.eval(f"location.hash = {json.dumps(route)}")
    await asyncio.sleep(shot.wait)
    if shot.script:
        await page.eval(shot.script)
        await asyncio.sleep(1)
    part = {"clip": {"x": 0, "y": shot.clip[0], "width": shot.width, "height": shot.clip[1], "scale": 1}} if shot.clip else {}
    image = await page.send("Page.captureScreenshot", format="png", **part)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{shot.name}.png").write_bytes(base64.b64decode(image["data"]))
    shrink(OUT / f"{shot.name}.png")
    print(f"docs/images/{shot.name}.png")


async def main(names: list[str]) -> None:
    shots = [s for s in SHOTS if not names or s.name in names]
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}",
                                   f"--user-data-dir={profile}", "--hide-scrollbars", "--no-first-run",
                                   "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        servers: dict[str, tuple[subprocess.Popen, str]] = {}
        try:
            async with aiohttp.ClientSession() as http:
                for _ in range(40):
                    try:
                        async with http.get(f"http://127.0.0.1:{port}/json/list") as reply:
                            target = next(t for t in await reply.json() if t["type"] == "page")
                        break
                    except (aiohttp.ClientError, StopIteration):
                        await asyncio.sleep(0.25)
                else:
                    raise SystemExit(f"Chrome did not start ({CHROME}); set CHROME to its path")
                async with http.ws_connect(target["webSocketDebuggerUrl"], max_msg_size=0) as ws:
                    page = Page(ws)
                    for shot in shots:
                        base = None
                        if not shot.route.startswith(("file:", "text:")):
                            key = json.dumps(shot.env, sort_keys=True)
                            if key not in servers:
                                servers[key] = start_vite(shot.env)
                            base = servers[key][1]
                        await take(page, shot, base)
        finally:
            for proc, _ in servers.values():
                proc.terminate()
            chrome.terminate()
            chrome.wait(10)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
