"""The egress proxy of a job sent from away (worker/egress_proxy.py, M27.8): public addresses
only, checked on the address it connects to."""

import asyncio
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from mulebox.worker import egress_proxy as ep

SCRIPT = Path(ep.__file__)


@pytest.mark.parametrize("address", [
    "192.168.1.50", "10.0.0.1", "172.17.0.1", "127.0.0.1", "169.254.169.254", "100.64.0.1",
    "0.0.0.0", "224.0.0.1", "255.255.255.255", "2001:4860:4860::8888", "not-an-address"])
def test_what_is_not_public_ipv4_is_refused(address):
    assert not ep.public(address, frozenset())


def test_a_public_address_is_reached_unless_it_is_the_nodes_own():
    assert ep.public("8.8.8.8", frozenset())
    assert not ep.public("203.0.113.7", frozenset())  # documentation range: not global
    assert not ep.public("8.8.8.8", frozenset({"8.8.8.8"}))


def test_targets_are_read_strictly():
    assert ep.split_target("pypi.org:443", 443) == ("pypi.org", 443)
    assert ep.split_target("Example.COM.", 80) == ("example.com", 80)
    for bad in ("[::1]:443", "host:0", "host:99999", ":443", "host:x"):
        with pytest.raises(ValueError):
            ep.split_target(bad, 443)


def test_a_plain_request_goes_on_in_origin_form_without_proxy_headers():
    head = (b"GET http://example.com:8080/simple/?q=1 HTTP/1.1\r\nHost: example.com:8080\r\n"
            b"Proxy-Authorization: Basic eA==\r\nConnection: keep-alive\r\nAccept: */*\r\n\r\n")
    host, port, sent = ep.origin_form(head)
    assert (host, port) == ("example.com", 8080)
    assert sent.startswith(b"GET /simple/?q=1 HTTP/1.1\r\n")
    assert b"Proxy-" not in sent and b"keep-alive" not in sent
    assert sent.endswith(b"Connection: close\r\n\r\n") and b"Accept: */*" in sent
    assert ep.origin_form(b"GET http://example.com HTTP/1.1\r\n\r\n")[2].startswith(b"GET / ")
    with pytest.raises(ValueError):
        ep.origin_form(b"GET https://example.com/ HTTP/1.1\r\n\r\n")


def resolving_to(monkeypatch, *addresses):
    async def fake(self, host, port, **_):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port)) for a in addresses]
    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", fake)


def test_a_name_with_any_private_address_reaches_none(monkeypatch):
    resolving_to(monkeypatch, "8.8.8.8", "192.168.1.50")
    with pytest.raises(ep.Refused, match=r"rebind.example.com \(192.168.1.50\) is not"):
        asyncio.run(ep.resolve("rebind.example.com", 443, frozenset()))
    resolving_to(monkeypatch, "8.8.8.8")
    assert asyncio.run(ep.resolve("dns.example.com", 443, frozenset())) == "8.8.8.8"


@pytest.fixture
def proxy(monkeypatch):
    """The proxy in a thread, on a free local port; `public` lets 127.0.0.1 by only where a
    test says so."""
    allowed: set[str] = set()
    real = ep.public
    monkeypatch.setattr(ep, "public", lambda a, r: a in allowed or real(a, r))
    loop = asyncio.new_event_loop()
    started = threading.Event()
    box = {}

    async def run():
        box["server"] = await asyncio.start_server(ep.handler(frozenset()), "127.0.0.1", 0)
        started.set()
        try:
            await box["server"].serve_forever()
        except asyncio.CancelledError:
            pass

    thread = threading.Thread(target=lambda: loop.run_until_complete(run()), daemon=True)
    thread.start()
    started.wait(5)
    port = box["server"].sockets[0].getsockname()[1]
    yield port, allowed
    loop.call_soon_threadsafe(box["server"].close)
    thread.join(5)
    loop.close()


def ask(port, data):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
        conn.sendall(data)
        return conn.recv(4096)


def test_a_connect_to_the_lan_is_refused_with_a_reason(proxy, capsys):
    port, _ = proxy
    reply = ask(port, b"CONNECT 127.0.0.1:22 HTTP/1.1\r\nHost: 127.0.0.1:22\r\n\r\n")
    assert reply.startswith(b"HTTP/1.1 403 Forbidden") and b"sent from away" in reply
    assert "mulebox: refused 127.0.0.1:22" in capsys.readouterr().err


def test_a_connect_to_a_public_address_is_piped(proxy):
    port, allowed = proxy
    allowed.add("127.0.0.1")  # stands in for a public server
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    target = server.getsockname()[1]

    def echo():
        conn, _ = server.accept()
        with conn:
            conn.sendall(conn.recv(100)[::-1])
    threading.Thread(target=echo, daemon=True).start()
    with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
        conn.sendall(f"CONNECT 127.0.0.1:{target} HTTP/1.1\r\n\r\n".encode())
        assert conn.recv(100).startswith(b"HTTP/1.1 200")
        conn.sendall(b"hello")
        assert conn.recv(100) == b"olleh"
    server.close()


def test_garbage_is_answered_not_hung_on(proxy):
    port, _ = proxy
    assert ask(port, b"BREW coffee://pot HTTP/1.1\r\n\r\n").startswith(b"HTTP/1.1 400")


def test_it_runs_on_its_own_as_in_the_container():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
    proc = subprocess.Popen([sys.executable, "-I", str(SCRIPT), "--listen", f"127.0.0.1:{free}",
                             "--refuse", "203.0.113.7"], stderr=subprocess.PIPE, text=True)
    try:
        assert "egress proxy listening" in proc.stderr.readline()
    finally:
        proc.terminate()
        proc.wait(5)
        proc.stderr.close()
