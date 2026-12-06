"""The relay's site for Caddy (site.py): one site block for the relay's own name, in a file of its
own that the Caddyfile imports, touching no other site. Caddy gets and renews its certificate by
itself unless one is given. Every request answers an empty 404 but the relay's one address, which
goes to the relay on the loopback; the relay's own 404 and Caddy's 502 while the relay is stopped
become that same 404 (`handle_errors`). The CDN's header is trusted only on connections from the
CDN's own ranges (`remote_ip`, the direct peer), so this needs no change to Caddy's global
options, which other sites share."""

from __future__ import annotations

from mulebox.relay import paths
from mulebox.relay.site import BODY_MAX, CDN_HEADER, DIAL_TIMEOUT_S, WIRE_PATH, Site


def render(site: Site, cert: str | None = None, key: str | None = None) -> str:
    """The site file; `cert` and `key` are the files Caddy reads, else its own certificate."""
    lines = [f"# mulebox relay for {site.name}: {paths.HEADER}, and its import line.",
             "# Every request answers an empty 404 but the relay's own connection, which goes",
             "# to the relay on the loopback.",
             "",
             f"http://{site.name} {{",
             "\terror 404",
             "\thandle_errors {",
             "\t\trespond 404",
             "\t}",
             "}",
             "",
             f"{site.name} {{"]
    if cert and key:
        lines.append(f"\ttls {cert} {key}")
    if site.cdn_ranges:
        ranges = " ".join(site.cdn_ranges)
        lines += [f"\t@relay_cdn {{", f"\t\tpath {WIRE_PATH}", f"\t\tremote_ip {ranges}", "\t}",
                  f"\t@relay_direct {{", f"\t\tpath {WIRE_PATH}", f"\t\tnot remote_ip {ranges}",
                  "\t}",
                  "\t# the client's address from the CDN's header, on the CDN's own "
                  "connections only",
                  "\thandle @relay_cdn {", *_proxy(site, f"{{http.request.header.{CDN_HEADER}}}"),
                  "\t}",
                  "\thandle @relay_direct {", *_proxy(site, "{remote_host}"), "\t}"]
    else:
        lines += [f"\t@relay path {WIRE_PATH}",
                  "\thandle @relay {", *_proxy(site, "{remote_host}"), "\t}"]
    lines += ["\thandle {",
              "\t\terror 404",
              "\t}",
              "\t# the relay's own 404, Caddy's 502 while the relay is stopped, and any other",
              "\t# error: the same empty 404; the relay's 429 and 503 pass as they are",
              "\thandle_errors {",
              "\t\trespond 404",
              "\t}",
              "}"]
    return "\n".join(lines) + "\n"


def _proxy(site: Site, client: str) -> list[str]:
    return ["\t\trequest_body {",
            f"\t\t\tmax_size {BODY_MAX.upper()}B",
            "\t\t}",
            f"\t\treverse_proxy {site.upstream} {{",
            f"\t\t\theader_up X-Real-IP {client}",
            "\t\t\ttransport http {",
            f"\t\t\t\tdial_timeout {DIAL_TIMEOUT_S}s",
            "\t\t\t}",
            "\t\t\t@gone status 404",
            "\t\t\thandle_response @gone {",
            "\t\t\t\terror 404",
            "\t\t\t}",
            "\t\t}"]
