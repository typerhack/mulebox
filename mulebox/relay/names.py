"""The relay's name: a domain of the owner's (a subdomain of its own, such as m.example.com), or,
for an owner with no domain, one made from the VPS's public IPv4 address under sslip.io
(203-0-113-7.sslip.io), which answers with that address and which Let's Encrypt certifies. The name
is a convenience: what protects remote access is mulebox's own mutual TLS with pinned keys inside
(docs/design.md, Remote access through a relay, Encryption)."""

from __future__ import annotations

import ipaddress
import re
import socket

from mulebox.relay.errors import RelayError

SSLIP = "sslip.io"
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
NAME_FIX = ("give the relay's own name, `--name m.example.com`, or for a name under sslip.io "
            "the VPS's public IPv4 address, `--ip 203.0.113.7`")


def check_domain(name: str) -> str:
    """`name` lowercased, if it is a domain name of at least two labels."""
    name = name.strip().lower().rstrip(".")
    labels = name.split(".")
    if len(name) > 253 or len(labels) < 2 or not all(_LABEL.fullmatch(p) for p in labels):
        raise RelayError(f"{name!r} is not a domain name", error_code="relay.name", fix=NAME_FIX)
    if labels[-1].isdigit():
        raise RelayError(f"{name!r} is an address, not a name", error_code="relay.name",
                         fix=NAME_FIX)
    return name


def from_ip(text: str) -> str:
    """The sslip.io name of a public IPv4 address."""
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        raise RelayError(f"{text!r} is not an IP address", error_code="relay.name",
                         fix=NAME_FIX) from None
    if address.version != 4 or any(address in net for net in _NOT_PUBLIC):
        raise RelayError(f"{address} is not a public IPv4 address", error_code="relay.name",
                         fix=NAME_FIX)
    return f"{str(address).replace('.', '-')}.{SSLIP}"


# Addresses no VPS is reached at from the internet: private, shared (carrier NAT), loopback,
# link-local, multicast and reserved. (Python's `is_global` also refuses the documentation
# ranges, which the docs and tests use as examples.)
_NOT_PUBLIC = tuple(ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
    "192.168.0.0/16", "224.0.0.0/4", "240.0.0.0/4"))


def own_ipv4() -> str | None:
    """This machine's address on its default route, when it is a public one. Nothing is sent: a
    UDP socket only picks the address it would send from."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            found = probe.getsockname()[0]
    except OSError:
        return None
    address = ipaddress.ip_address(found)
    return None if any(address in net for net in _NOT_PUBLIC) else found


def choose(name: str | None, ip: str | None, detect=own_ipv4) -> tuple[str, bool]:
    """The relay's name, and whether it is an sslip.io one made from the address."""
    if name:
        return check_domain(name), False
    if ip:
        return from_ip(ip), True
    found = detect()
    if found is None:
        raise RelayError("no name was given, and this VPS's own address is not a public one "
                         "(it may sit behind its provider's NAT)", error_code="relay.name",
                         fix=NAME_FIX)
    return from_ip(found), True
