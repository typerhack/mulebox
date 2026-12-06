"""Cloudflare's published address ranges, for nginx's real_ip module: behind Cloudflare's proxy
the client's address arrives in `CF-Connecting-IP`, which is trusted only on a connection from one
of these ranges, else the direct peer's address counts (docs/relay.md).
Cloudflare changes them rarely; `mulebox relay cloudflare-ips` fetches them again."""

from __future__ import annotations

import ipaddress
import urllib.request
from collections.abc import Callable

from mulebox.relay.errors import RelayError

SOURCES = ("https://www.cloudflare.com/ips-v4", "https://www.cloudflare.com/ips-v6")
Fetch = Callable[[str], str]


def fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "mulebox"})
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            return answer.read(1_000_000).decode("ascii", "replace")
    except OSError as exc:
        raise RelayError(f"{url} could not be fetched: {exc}", error_code="relay.failed",
                         fix="try again; or give the ranges in a file with `--cloudflare-ips "
                         "<file>`, one per line, from https://www.cloudflare.com/ips/") from None


def ranges(text: str) -> list[str]:
    """The networks in `text`, one per line; refused when any line is not one, or none is."""
    found = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        try:
            found.append(str(ipaddress.ip_network(line, strict=True)))
        except ValueError:
            raise RelayError(f"{line!r} is not an address range", error_code="relay.failed",
                             fix="give Cloudflare's ranges, one per line") from None
    if not found:
        raise RelayError("no address range was found", error_code="relay.failed",
                         fix="give Cloudflare's ranges, one per line")
    return found


def published(get: Fetch | None = None) -> list[str]:
    get = get or fetch
    return list(dict.fromkeys(ranges("\n".join(get(url) for url in SOURCES))))
