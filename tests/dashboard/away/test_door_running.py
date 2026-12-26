"""Who gets in to the page of a dev machine away from home, and the one server it has."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from mulebox.dashboard.away import door, running
from mulebox.version import get_version


def test_a_pass_is_good_once_and_for_a_minute():
    now = [1000.0]
    one = door.Door("secret", clock=lambda: now[0])
    good = door.new_pass("secret", now[0])
    assert one.trade(good) and not one.trade(good)
    late = door.new_pass("secret", now[0])
    now[0] += door.PASS_S + 1
    assert not one.trade(late)


@pytest.mark.parametrize("given", ["", ".", "x", "9999999999.aa.bb", "é.é", "9" * 5000])
def test_what_is_no_pass_is_refused(given):
    assert not door.Door("secret").trade(given)


def test_a_pass_of_another_secret_or_a_changed_one_is_refused():
    one = door.Door("secret")
    assert not one.trade(door.new_pass("other"))
    until, rest = door.new_pass("secret").split(".", 1)
    assert not one.trade(f"{int(until) + 600}.{rest}")
    assert one.knows(one.cookie) and not one.knows("x") and not one.knows(None) and not one.knows("é")


@pytest.fixture
def fake(tmp_path):
    """Servers that answer /prove with a secret, as the real one does."""
    up, stopped = [], []

    def start(where, secret="s", version=None, target="build-1", knows=None):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                said = running.proof(knows or secret, parse_qs(urlparse(self.path).query)["n"][0])
                self.send_response(200)
                self.end_headers()
                self.wfile.write(said.encode())

            def do_POST(self):
                stopped.append(self.path.split("?")[0])
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        up.append(server)
        (where / "server.json").write_text(json.dumps({
            "port": server.server_port, "secret": secret, "version": version or get_version(), "target": target}))
    yield start, up, stopped
    for server in up:
        server.shutdown()


def test_one_server_is_started_and_found_again(tmp_path, fake):
    start, up, _ = fake
    first = running.ensure("build-1", tmp_path, start)
    assert running.ensure("build-1", tmp_path, start) == first and len(up) == 1
    assert (tmp_path.stat().st_mode & 0o777) in (0o700, 0o755)


def test_an_older_one_or_one_for_another_node_is_replaced(tmp_path, fake):
    start, up, stopped = fake
    start(tmp_path, version="0.0.1")
    running.ensure("build-1", tmp_path, start)
    running.ensure("build-2", tmp_path, lambda where: start(where, target="build-2"))
    assert stopped == ["/stop", "/stop"] and len(up) == 3


def test_another_program_on_the_port_gets_no_pass(tmp_path, fake):
    start, up, stopped = fake
    start(tmp_path, knows="not the secret")
    found = running.ensure("build-1", tmp_path, start)
    assert found["port"] == up[1].server_port and not stopped


def test_one_that_does_not_start_says_where_its_log_is(tmp_path, monkeypatch):
    monkeypatch.setattr(running, "START_S", 0.05)
    with pytest.raises(running.AwayPageError) as refused:
        running.ensure("build-1", tmp_path, lambda where: None, time.sleep)
    assert "server.log" in refused.value.fix
