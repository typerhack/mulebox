"""Where the relay's parts live on the VPS. Every path is absolute as the VPS sees it; `Layout`
puts them under another folder for the tests."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

USER = "mulebox-relay"
SERVICE = "mulebox-relay.service"
BINARY = "/usr/local/bin/mulebox-relay"
COMMAND = "/usr/local/bin/mulebox"  # a link to the owner's mulebox, for sudo (command_link.py)
ETC = "/etc/mulebox-relay"
SETTINGS = f"{ETC}/relay.json"
INSTALLED = f"{ETC}/installed.json"
CLOUDFLARE = f"{ETC}/cloudflare-ips.conf"
TLS = f"{ETC}/tls"
STATE = "/var/lib/mulebox-relay"
ACME = "/var/lib/mulebox-relay-acme"
STATUS = "/run/mulebox-relay/status.json"
UNTIL_FILE = "until"
NODES_FILE = "nodes"  # there while nodes in other places need the relay: no end time stops it
UNTIL = f"{STATE}/{UNTIL_FILE}"  # when away mode's relay stops by itself (crates/mulebox-relay until.rs)
UNIT = f"/etc/systemd/system/{SERVICE}"
# nginx reads these folders in name order, and with no `default_server` the first block loaded for
# a port answers every name no site claims (a visit by the VPS's address): `zz-` keeps the relay's
# block after the owner's sites, so it never becomes that default (tests/relay/test_paths.py).
NGINX_FILE = "zz-mulebox-relay.conf"
NGINX_AVAILABLE = f"/etc/nginx/sites-available/{NGINX_FILE}"
NGINX_ENABLED = f"/etc/nginx/sites-enabled/{NGINX_FILE}"
NGINX_CONFD = f"/etc/nginx/conf.d/{NGINX_FILE}"
LETSENCRYPT = "/etc/letsencrypt/live"
CADDYFILE = "/etc/caddy/Caddyfile"
CADDY_SITE = "/etc/caddy/mulebox-relay.caddy"
PORT = 8478
# Every text file install writes says so, and uninstall and a later install take a file at
# one of these paths as theirs only when it does.
MARK = "written by mulebox relay install"
HEADER = f"{MARK}; `mulebox relay uninstall` removes it"


@dataclass(frozen=True)
class Layout:
    """The machine's folders, from `root` (`/` on the VPS)."""

    root: Path = Path("/")

    def at(self, path: str) -> Path:
        return self.root / path.lstrip("/")
