"""The VPS's web server, nginx or Caddy: which one runs, where the relay's site goes in its
configuration, how it is checked and reloaded, and whether another site already serves the
relay's name. mulebox never installs a web server: it adds one site to the one that is there."""

from __future__ import annotations

import re
from dataclasses import dataclass

from mulebox.relay import caddy, nginx, paths
from mulebox.relay.site import Site
from mulebox.relay.system import System

NGINX, CADDY = "nginx", "caddy"
KINDS = (NGINX, CADDY)
OTHER = "other"  # the owner's own to configure (other.py): no site is written
CADDY_IMPORT = f"import {paths.CADDY_SITE}"


@dataclass(frozen=True)
class Web:
    kind: str
    site_file: str
    link: str | None = None      # nginx's sites-enabled link
    import_into: str | None = None  # Caddy: the Caddyfile that imports the site file

    @property
    def check(self) -> list[str]:
        if self.kind == OTHER:
            return []
        if self.kind == NGINX:
            return ["nginx", "-t"]
        return ["caddy", "validate", "--config", paths.CADDYFILE, "--adapter", "caddyfile"]

    @property
    def reload(self) -> list[str]:
        return [] if self.kind == OTHER else ["systemctl", "reload", self.kind]

    def render(self, site: Site, cert: str | None, key: str | None) -> str:
        return (nginx if self.kind == NGINX else caddy).render(site, cert, key)

    def files(self) -> list[str]:
        return [f for f in (self.site_file, self.link) if f]


def layout(system: System, kind: str) -> Web:
    if kind == OTHER:
        return Web(OTHER, "")
    if kind == CADDY:
        return Web(CADDY, paths.CADDY_SITE, import_into=paths.CADDYFILE)
    if system.layout.at("/etc/nginx/sites-enabled").is_dir():
        return Web(NGINX, paths.NGINX_AVAILABLE, link=paths.NGINX_ENABLED)
    return Web(NGINX, paths.NGINX_CONFD)


def found(system: System) -> dict[str, dict[str, bool]]:
    """Each web server: installed, and running now."""
    return {kind: {"installed": system.has(kind),
                   "active": system.run(["systemctl", "is-active", kind],
                                        changes=False).out.strip() == "active"}
            for kind in KINDS}


def choose(servers: dict[str, dict[str, bool]], wanted: str | None) -> tuple[str | None, str]:
    """The web server to use, or None and why not."""
    if wanted == OTHER:
        return OTHER, ""
    if wanted:
        if not servers[wanted]["installed"]:
            return None, f"{wanted} is not installed on this VPS"
        return wanted, ""
    running = [k for k in KINDS if servers[k]["active"]]
    if len(running) == 1:
        return running[0], ""
    if running:
        return None, "both nginx and Caddy are running: say which serves 80 and 443"
    return None, ("no web server is running (nginx or Caddy); mulebox installs none: start "
                  "yours, or name it; `--web-server other` for one of another kind")


def name_owners(system: System, web: Web, name: str) -> list[str]:
    """Files of the web server, not the relay's own, that already serve `name`."""
    owners: list[str] = []
    if web.kind == OTHER:
        return owners
    for path in _config_files(system, web):
        if path in web.files():
            continue
        try:
            text = system.layout.at(path).read_text(errors="replace")
        except OSError:
            continue
        names = _nginx_names(text) if web.kind == NGINX else _caddy_names(text)
        if name in names:
            owners.append(path)
    return owners


def _config_files(system: System, web: Web) -> list[str]:
    folders = (["/etc/nginx/sites-enabled", "/etc/nginx/conf.d"] if web.kind == NGINX
               else ["/etc/caddy", "/etc/caddy/conf.d", "/etc/caddy/sites-enabled"])
    files = ["/etc/nginx/nginx.conf"] if web.kind == NGINX else [paths.CADDYFILE]
    for folder in folders:
        here = system.layout.at(folder)
        if here.is_dir():
            files += sorted(f"{folder}/{p.name}" for p in here.iterdir()
                            if p.is_file() and p.name != "Caddyfile")
    return files


def _nginx_names(text: str) -> set[str]:
    text = re.sub(r"#[^\n]*", "", text)
    return {n.lower() for found in re.findall(r"\bserver_name\s+([^;]+);", text)
            for n in found.split()}


def _caddy_names(text: str) -> set[str]:
    """The site addresses at the top level of a Caddyfile, without scheme or port."""
    names, depth = set(), 0
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if depth == 0 and line.endswith("{") and line != "{":
            for address in re.split(r"[,\s]+", line[:-1].strip()):
                host = re.sub(r"^[a-z]+://", "", address).split("/", 1)[0]
                names.add(host.rsplit(":", 1)[0].lower() if host.count(":") == 1 else host)
        depth += line.count("{") - line.count("}")
    return names
