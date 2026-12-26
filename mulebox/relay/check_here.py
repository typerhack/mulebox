"""The VPS's half of `mulebox relay check` (`--here`, no root): what install left, whether the
relay runs, and, while it runs, a request sent through the relay's public name that the relay
must count, with the client's address as the web server passed it on. Not reaching the relay
means the web server or the CDN sends the name elsewhere (with Cloudflare: SSL/TLS mode Flexible
sends it to port 80); an address of the loopback or of the CDN means the real address is lost."""

from __future__ import annotations

import ipaddress
import json
import time
from collections.abc import Callable

from mulebox.relay import binary, cloudflare, docker, inspect, paths, webserver
from mulebox.relay.check import Result, _answer
from mulebox.relay.probe import Probe
from mulebox.relay.system import System, has_user

WAIT_S = 8  # the relay writes its status every 5 s


def here(system: System, probe: Probe | None = None,
         sleep: Callable[[float], None] = time.sleep,
         fetch_ips: cloudflare.Fetch | None = None) -> list[Result]:
    record = inspect.installed(system)
    if not record:
        return [Result("installed", False, "the relay is not installed on this VPS",
                       "`mulebox relay plan`, then the owner runs `sudo mulebox relay install`",
                       "relay.not_installed")]
    name = record["name"]
    found = [Result("installed", True, f"for {name}, {record.get('web')}, cdn "
                    f"{record.get('cdn')}, mulebox {record.get('version')}")]
    found += _docker(system, record) if record.get("docker") else _program(system)
    web = webserver.layout(system, record.get("web") or webserver.NGINX)
    found += [] if web.kind == webserver.OTHER else _site(system, web)
    state = system.run(["systemctl", "is-active", paths.SERVICE], changes=False).out.strip()
    if state != "active":
        found.append(Result("relay", None, f"the relay is {state or 'off'}: the way to it is "
                            "checked only while it is on",
                            "for the owner: `sudo mulebox relay on`, then check again (`sudo "
                            "mulebox relay off` after, if it should stay off)"))
        return found
    found.append(Result("relay", True, "the relay is on"))
    found += _through(system, name, record.get("cdn") == "cloudflare", probe or Probe(), sleep,
                      fetch_ips, web.kind == webserver.OTHER)
    return found


def _site(system: System, web: webserver.Web) -> list[Result]:
    site = system.layout.at(web.site_file)
    ours = site.is_file() and paths.MARK in site.read_text(errors="replace")
    active = system.run(["systemctl", "is-active", web.kind], changes=False).out.strip()
    return [Result("site", ours, f"the site in {web.site_file}",
                   "`sudo mulebox relay install` again", "relay.failed"),
            Result("web-server", active == "active", f"{web.kind} is {active or 'unknown'}",
                   f"for the owner: `sudo systemctl start {web.kind}`", "relay.web_server")]


def _program(system: System) -> list[Result]:
    said = binary.found(system)
    return [Result("user", has_user(system), f"the system user {paths.USER}",
                   "`sudo mulebox relay install` again", "relay.failed"),
            Result("program", bool(said), said or f"no relay program at {paths.BINARY}",
                   "`sudo mulebox relay install` again", "relay.failed")]


def _docker(system: System, record: dict) -> list[Result]:
    """The image and the volume, as far as Docker answers this user (root, or its group)."""
    path, image = record.get("docker_path") or docker.DOCKERS[0], record.get("image") or ""
    here = docker.image_id(system, path, image)
    volume = docker.has_volume(system, path)
    if docker.UNKNOWN in (here, volume):
        return [Result("image", None, "Docker answers root only: the image and the volume are "
                       "not checked", "`sudo mulebox relay check --here` checks them too")]
    again = "`sudo mulebox relay install --docker` again"
    return [Result("image", here is not None, f"the image {image}", again, "relay.docker"),
            Result("volume", volume is True, f"the homes' volume {docker.VOLUME}", again,
                   "relay.docker")]


def _through(system, name, cdn, probe, sleep, fetch_ips, other=False) -> list[Result]:
    before = _status(system)
    answer = probe.relay(name)
    if answer.status != 404:
        return [_answer("through", "the relay's address from this VPS", answer)]
    after = before
    for _ in range(WAIT_S):
        sleep(1)
        after = _status(system)
        if after.get("refused", 0) > before.get("refused", 0):
            break
    if after.get("refused", 0) <= before.get("refused", 0):
        fix = ("in Cloudflare: SSL/TLS mode Full (strict); Flexible sends requests to port 80"
               if cdn else "your web server passes the relay's path to it: `mulebox relay plan "
               "--print --web-server other` says how" if other else "`sudo nginx -t` or `caddy validate`, and the site file of install")
        return [Result("through", False, "a request through the public name did not reach the "
                       "relay", "for the owner: " + fix, "relay.check")]
    seen = after.get("last_refused_from") or ""
    return [Result("through", True, "a request through the public name reached the relay"),
            _address(system, seen, cdn, fetch_ips, other)]


def _address(system: System, seen: str, cdn: bool, fetch_ips, other: bool = False) -> Result:
    again = ("your web server sets X-Real-IP to the client's address" if other
             else "`sudo mulebox relay install` again (its site passes X-Real-IP)")
    try:
        address = ipaddress.ip_address(seen)
    except ValueError:
        return Result("address", False, f"the relay saw no client address ({seen!r})",
                      again, "relay.check")
    if address.is_loopback:
        return Result("address", False, "the relay saw the loopback, not the client's address",
                      again, "relay.check")
    if cdn:
        try:
            nets = [ipaddress.ip_network(n) for n in cloudflare.published(fetch_ips)]
        except Exception:  # noqa: BLE001 - the check goes on without the ranges
            nets = []
        if any(address in n for n in nets):
            return Result("address", False, f"the relay saw Cloudflare's address {seen}: its "
                          "ranges are not trusted for CF-Connecting-IP",
                          "`sudo mulebox relay cloudflare-ips`", "relay.check")
    return Result("address", True, f"the relay saw the client as {seen} (this VPS's own "
                  "request, as the web server passed it on)")


def _status(system: System) -> dict:
    try:
        return json.loads(system.layout.at(paths.STATUS).read_text())
    except (OSError, ValueError):
        return {}
