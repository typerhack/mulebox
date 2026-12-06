"""What `mulebox relay plan` finds on the VPS before it proposes anything, all read-only and
without root: the system, the web servers and their layout, what listens on 80 and 443 and on
the relay's port, other sites serving the relay's name, where the name points in DNS (this VPS,
the CDN, elsewhere, nowhere), the certificate, and an earlier install."""

from __future__ import annotations

import ipaddress
import json
import re
from typing import Any

from mulebox.relay import certs, paths, webserver
from mulebox.relay.system import System


def facts(system: System, name: str, wanted_web: str | None, cdn_ranges: list[str],
          cert_file: str | None) -> dict[str, Any]:
    servers = webserver.found(system)
    chosen, why = webserver.choose(servers, wanted_web)
    web = webserver.layout(system, chosen) if chosen else None
    return {
        "system": system.kind(), "os": _os(system), "arch": system.machine(),
        "systemd": system.has_systemd(),
        "web_servers": servers, "web": chosen, "web_refused": why,
        "site_file": web.site_file if web else None,
        "caddyfile": system.layout.at(paths.CADDYFILE).is_file(),
        "name_owners": webserver.name_owners(system, web, name) if web else [],
        "listening": listeners(system),
        "dns": dns(system, name, cdn_ranges),
        "certificate": certs.state(system, name, cert_file, chosen),
        "installed": installed(system),
    }


def _os(system: System) -> str:
    try:
        text = system.layout.at("/etc/os-release").read_text()
    except OSError:
        return system.kind()
    found = re.search(r'^PRETTY_NAME="?([^"\n]+)"?', text, re.M)
    return found.group(1) if found else system.kind()


def listeners(system: System) -> list[dict[str, str]]:
    """TCP listeners on 80, 443 and the relay's port, with their program where `ss` says it
    (it says so only to root)."""
    done = system.run(["ss", "-Hltnp"], changes=False)
    found = []
    for line in done.out.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        local = parts[3]
        port = local.rsplit(":", 1)[-1]
        if port in ("80", "443", str(paths.PORT)):
            program = re.search(r'users:\(\("([^"]+)"', line)
            found.append({"address": local, "port": port,
                          "program": program.group(1) if program else ""})
    return found


def dns(system: System, name: str, cdn_ranges: list[str]) -> dict[str, Any]:
    """Where `name` points: `vps` (this machine's own address), `cdn`, `elsewhere` or `none`."""
    addresses = system.resolve(name)
    own = set(system.own_addresses())
    nets = [ipaddress.ip_network(n) for n in cdn_ranges]
    kinds = set()
    for text in addresses:
        address = ipaddress.ip_address(text)
        kinds.add("vps" if text in own else "cdn" if any(address in n for n in nets)
                  else "elsewhere")
    points = "none" if not addresses else "cdn" if kinds == {"cdn"} else \
        "vps" if kinds == {"vps"} else "elsewhere" if kinds == {"elsewhere"} else "mixed"
    return {"addresses": addresses, "points": points, "own": sorted(own)}


def installed(system: System) -> dict[str, Any] | None:
    try:
        return json.loads(system.layout.at(paths.INSTALLED).read_text())
    except (OSError, ValueError):
        return None
