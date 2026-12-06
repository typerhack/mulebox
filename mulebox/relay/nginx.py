"""The relay's site for nginx (site.py): one server block for the relay's own name, in a file of
its own, touching no other site. Everything answers nginx's usual 404 page but the relay's one
address, which nginx passes to the relay on the loopback; the relay's own 404 and nginx's 502
while the relay is stopped become that same page, so nothing tells a wrong path, a wrong token and
a stopped relay apart from any missing page on the VPS. The CDN's ranges go in an include file,
which `mulebox relay cloudflare-ips` rewrites alone."""

from __future__ import annotations

from mulebox.relay import paths
from mulebox.relay.site import BODY_MAX, CDN_HEADER, DIAL_TIMEOUT_S, IDLE_TIMEOUT_S, WIRE_PATH, Site


def render(site: Site, cert: str | None = None, key: str | None = None) -> str:
    """The server block; `cert` and `key` are the files nginx reads (given, or certbot's)."""
    head = [f"# mulebox relay for {site.name}: {paths.HEADER}.",
            "# Every request answers a 404 but the relay's own connection, which goes to the",
            "# relay on the loopback.",
            ""]
    secure = site.secure and cert and key
    return "\n".join(head + _plain(site) + (["", *_secure(site, cert, key)] if secure else [])) \
        + "\n"


def cdn_include(networks: list[str] | tuple[str, ...]) -> str:
    """The include with the CDN's ranges (no date in it: the same ranges give the same file)."""
    lines = [f"# {paths.HEADER}. The CDN's published ranges",
             "# (https://www.cloudflare.com/ips/); `mulebox relay cloudflare-ips` fetches them",
             "# again.",
             *(f"set_real_ip_from {n};" for n in networks),
             f"real_ip_header {CDN_HEADER};", "real_ip_recursive off;"]
    return "\n".join(lines) + "\n"


def _listen(site: Site, port: str) -> list[str]:
    return [f"    listen {port};", *([f"    listen [::]:{port};"] if site.ipv6 else [])]


def _plain(site: Site) -> list[str]:
    lines = ["server {", *_listen(site, "80"), f"    server_name {site.name};",
             "    server_tokens off;", "    access_log off;"]
    return lines + _acme(site) + ["    location / { return 404; }", "}"]


def _acme(site: Site) -> list[str]:
    """certbot's challenge, on both ports: a CDN that sends plain HTTP on to HTTPS (such as
    Cloudflare's Always Use HTTPS) would otherwise stop its renewals."""
    if not site.acme:
        return []
    return ["    location ^~ /.well-known/acme-challenge/ {", f"        root {paths.ACME};", "    }"]


def _secure(site: Site, cert: str | None, key: str | None) -> list[str]:
    lines = ["server {", *_listen(site, "443 ssl"), f"    server_name {site.name};",
             f"    ssl_certificate {cert};", f"    ssl_certificate_key {key};",
             "    ssl_protocols TLSv1.2 TLSv1.3;", "    server_tokens off;", "    access_log off;",
             f"    client_max_body_size {BODY_MAX};"]
    if site.cdn_ranges:
        lines += ["    # the client's address from the CDN's header, on the CDN's own connections "
                  "only", f"    include {paths.CLOUDFLARE};"]
    lines += _acme(site)
    lines += [f"    location = {WIRE_PATH} {{",
              f"        proxy_pass http://{site.upstream};",
              "        proxy_http_version 1.1;",
              "        proxy_set_header Upgrade $http_upgrade;",
              '        proxy_set_header Connection "upgrade";',
              "        proxy_set_header Host $host;",
              "        proxy_set_header X-Real-IP $remote_addr;",
              '        proxy_set_header X-Forwarded-For "";',
              "        proxy_buffering off;",
              "        proxy_request_buffering off;",
              f"        proxy_connect_timeout {DIAL_TIMEOUT_S}s;",
              f"        proxy_read_timeout {IDLE_TIMEOUT_S}s;",
              f"        proxy_send_timeout {IDLE_TIMEOUT_S}s;",
              "        # the relay's own 404, and nginx's 502 and 504 while the relay is stopped",
              "        # or not answering, all become nginx's usual 404 page; its 429 and 503,",
              "        # for a valid token only, pass as they are",
              "        proxy_intercept_errors on;",
              "        error_page 404 502 504 = @gone;",
              "    }",
              "    location @gone { return 404; }",
              "    location / { return 404; }",
              "}"]
    return lines
