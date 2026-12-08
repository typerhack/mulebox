"""A walled job's only way out: an HTTP proxy that reaches public addresses only (M27.8).

    python3 egress_proxy.py --listen 0.0.0.0:3128 [--refuse 203.0.113.7 ...]

A job sent from away runs on a Docker network with no route out (`--internal`, isolated.py);
this runs in a container of its own on that network and on one more, the only one with a way
out. It takes `CONNECT host:port` (HTTPS, git over HTTPS, any TLS) and plain `http://` requests,
resolves the name itself, and connects only when every address the name has is public
(`ipaddress.is_global`): never the node, its LAN, the router, link-local, carrier-grade NAT,
loopback or a VPN's private range. It connects to the address it checked, so a name that
answers differently a second time (DNS rebinding) gains nothing. IPv4 only: a home's IPv6
addresses are global, so they could not be told from the internet's. `--refuse` adds the
node's own addresses, for a node that has a public one.

Each decision is one line on stderr, `mulebox: allowed ...` or `mulebox: refused ...`, which
the job's log shows at its end for the refused ones. Standard library only, nothing of mulebox:
it runs with the job image's Python.
"""

from __future__ import annotations

import argparse
import asyncio
import ipaddress
import socket
import sys

HEAD_LIMIT = 64 * 1024
CONNECT_TIMEOUT_S = 30.0
PIPE_CHUNK = 64 * 1024
REFUSED_BODY = ("mulebox: {host} is not on the public internet; a job sent from away reaches "
                "only public addresses, through this proxy (docs/design.md, Remote jobs)\n")


class Refused(Exception):
    """A destination this proxy does not reach, with the status it answers."""

    def __init__(self, status: str, why: str) -> None:
        super().__init__(why)
        self.status = status


def public(address: str, refused: frozenset[str]) -> bool:
    """Whether `address` is one a walled job may reach."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return (ip.version == 4 and ip.is_global and not ip.is_multicast
            and address not in refused)


def split_target(target: str, default_port: int) -> tuple[str, int]:
    """`host[:port]` to its parts; ValueError for anything else."""
    if target.startswith("["):
        raise ValueError("IPv6 is not reached from a walled job")
    host, colon, port = target.rpartition(":")
    if not colon:
        host, port = target, str(default_port)
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        raise ValueError(f"not host:port: {target!r}")
    return host.lower().rstrip("."), int(port)


async def resolve(host: str, port: int, refused: frozenset[str]) -> str:
    """The address to connect to: every address of `host` must be public, so a name that mixes
    public and private ones reaches neither."""
    loop = asyncio.get_running_loop()
    try:
        found = await loop.getaddrinfo(host, port, family=socket.AF_INET,
                                       type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise Refused("502 Bad Gateway", f"{host} does not resolve: {exc}") from None
    addresses = list(dict.fromkeys(str(info[4][0]) for info in found))
    if not addresses:
        raise Refused("502 Bad Gateway", f"{host} has no IPv4 address")
    private = [a for a in addresses if not public(a, refused)]
    if private:
        where = "" if addresses == [host] else f" ({', '.join(private)})"
        raise Refused("403 Forbidden", f"{host}{where} is not a public address")
    return addresses[0]


async def read_head(reader: asyncio.StreamReader) -> bytes:
    head = await reader.readuntil(b"\r\n\r\n")
    if len(head) > HEAD_LIMIT:
        raise ValueError("request head too long")
    return head


def origin_form(head: bytes) -> tuple[str, int, bytes]:
    """A plain `GET http://host/path` request: its host, port, and the head to send on, with the
    path alone, no `Proxy-` headers and `Connection: close` (one request per connection)."""
    first, _, rest = head.partition(b"\r\n")
    method, url, version = first.decode("latin-1").split(" ")
    if not url.startswith("http://"):
        raise ValueError("only http:// requests and CONNECT are taken")
    authority, slash, path = url[len("http://"):].partition("/")
    host, port = split_target(authority.rpartition("@")[2], 80)
    kept = [line for line in rest.split(b"\r\n") if line and not line.lower().startswith(
        (b"proxy-", b"connection:", b"keep-alive:"))]
    lines = [f"{method} {slash}{path or ''} {version}".encode("latin-1"), *kept,
             b"Connection: close", b"", b""]
    if not slash:
        lines[0] = f"{method} / {version}".encode("latin-1")
    return host, port, b"\r\n".join(lines)


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while chunk := await reader.read(PIPE_CHUNK):
            writer.write(chunk)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        try:
            writer.close()
        except OSError:
            pass


def say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


async def answer(writer: asyncio.StreamWriter, status: str, body: str) -> None:
    data = body.encode()
    writer.write(f"HTTP/1.1 {status}\r\nContent-Type: text/plain\r\nContent-Length: "
                 f"{len(data)}\r\nConnection: close\r\n\r\n".encode() + data)
    try:
        await writer.drain()
    finally:
        writer.close()


def handler(refused: frozenset[str]):
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        target = "?"
        try:
            head = await read_head(reader)
            method, _, rest = head.partition(b" ")
            if method == b"CONNECT":
                target = rest.split(b" ", 1)[0].decode("latin-1")
                host, port = split_target(target, 443)
                send = b""
            else:
                host, port, send = origin_form(head)
                target = f"{host}:{port}"
            address = await resolve(host, port, refused)
            up_reader, up_writer = await asyncio.wait_for(
                asyncio.open_connection(address, port), CONNECT_TIMEOUT_S)
        except Refused as exc:
            say(f"refused {target}: {exc}")
            await answer(writer, exc.status, REFUSED_BODY.format(host=target))
            return
        except (ValueError, UnicodeError, asyncio.IncompleteReadError,
                asyncio.LimitOverrunError) as exc:
            say(f"refused a request it could not read: {exc}")
            await answer(writer, "400 Bad Request", f"mulebox: {exc}\n")
            return
        except (OSError, asyncio.TimeoutError) as exc:
            say(f"could not reach {target}: {exc}")
            await answer(writer, "502 Bad Gateway", f"mulebox: could not reach {target}\n")
            return
        say(f"allowed {target}")
        if send:
            up_writer.write(send)
        else:
            writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))
    return handle


async def serve(listen: str, refused: frozenset[str]) -> None:
    host, port = split_target(listen, 3128)
    server = await asyncio.start_server(handler(refused), host, port, limit=HEAD_LIMIT)
    say(f"egress proxy listening on {listen}")
    async with server:
        await server.serve_forever()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--listen", default="0.0.0.0:3128")
    parser.add_argument("--refuse", nargs="*", default=[],
                        help="addresses refused though public: the node's own")
    args = parser.parse_args(argv)
    try:
        asyncio.run(serve(args.listen, frozenset(args.refuse)))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
