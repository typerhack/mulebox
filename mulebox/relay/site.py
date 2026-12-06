"""One description of the relay's site, from which both web servers' configurations are made
(nginx.py, caddy.py), so the two cannot drift: the name, the relay's loopback port, the
certificate, the CDN's ranges, and the limits both apply. Whatever the server, the site answers a
404 to everything but the relay's one address, also while the relay is stopped; passes the
WebSocket upgrade on; and gives the relay the client's address, from the CDN's header only on the
CDN's own connections (docs/design.md, The relay)."""

from __future__ import annotations

from dataclasses import dataclass, field

from mulebox.relay import paths

WIRE_PATH = "/mulebox/relay"  # crates/mulebox-relay/src/wire.rs, PATH
CDN_HEADER = "CF-Connecting-IP"
BODY_MAX = "1k"          # an upgrade has no body
DIAL_TIMEOUT_S = 5       # the relay is on the loopback: it answers at once or not at all
IDLE_TIMEOUT_S = 120     # above the relay's own idle limit (60 s) and its pings (20 s)


@dataclass(frozen=True)
class Site:
    name: str
    port: int = paths.PORT
    cert: str | None = None       # a certificate given (both servers); None: nginx with certbot's
    key: str | None = None        # (paths in `acme_cert`), Caddy with its own
    cdn_ranges: tuple[str, ...] = field(default_factory=tuple)  # trusted for CDN_HEADER
    acme: bool = False            # nginx: serve certbot's challenge (Caddy does it by itself)
    secure: bool = True           # nginx: the 443 server too (False while certbot fetches one)
    ipv6: bool = True             # nginx: listen on IPv6 too

    @property
    def upstream(self) -> str:
        return f"127.0.0.1:{self.port}"
