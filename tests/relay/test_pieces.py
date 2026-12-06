"""The relay's name, Cloudflare's ranges, and the service install writes."""

import re
from pathlib import Path

import pytest

from mulebox.relay import cloudflare, names, paths, site, unit
from mulebox.relay.errors import RelayError

ROOT = Path(__file__).resolve().parents[2]


def test_a_domain_is_taken_lowercased_and_anything_else_refused():
    assert names.check_domain("M.Example.com.") == "m.example.com"
    for bad in ("example", "-a.example.com", "a..example.com", "203.0.113.7", "a b.com", ""):
        with pytest.raises(RelayError) as caught:
            names.check_domain(bad)
        assert caught.value.error_code == "relay.name"


def test_with_no_domain_the_name_is_made_from_a_public_address():
    assert names.from_ip("203.0.113.7") == "203-0-113-7.sslip.io"
    assert names.choose(None, None, detect=lambda: "192.0.2.10") == ("192-0-2-10.sslip.io", True)
    assert names.choose("m.example.com", "203.0.113.7") == ("m.example.com", False)
    for bad in ("10.1.2.3", "192.168.1.50", "100.64.0.1", "127.0.0.1", "2001:db8::1", "x"):
        with pytest.raises(RelayError):
            names.from_ip(bad)
    with pytest.raises(RelayError) as caught:
        names.choose(None, None, detect=lambda: None)
    assert "--ip" in caught.value.fix


def test_cloudflare_ranges_are_checked_one_by_one():
    text = "173.245.48.0/20\n# a comment\n\n2400:cb00::/32\n"
    assert cloudflare.ranges(text) == ["173.245.48.0/20", "2400:cb00::/32"]
    for bad in ("173.245.48.1/20", "not a range", ""):
        with pytest.raises(RelayError):
            cloudflare.ranges(bad)
    asked = []
    found = cloudflare.published(lambda url: asked.append(url) or "198.51.100.0/24\n")
    assert asked == list(cloudflare.SOURCES) and found == ["198.51.100.0/24"]


def test_the_address_is_the_relays_own():
    wire = (ROOT / "crates" / "mulebox-relay" / "src" / "wire.rs").read_text()
    assert re.search(r'pub const PATH: &str = "([^"]+)";', wire).group(1) == site.WIRE_PATH
    config = (ROOT / "crates" / "mulebox-relay" / "src" / "config.rs").read_text()
    assert "8478" in config and paths.PORT == 8478


def test_the_service_runs_as_its_own_user_and_is_never_enabled_by_install():
    text = unit.service()
    assert f"User={paths.USER}" in text and "NoNewPrivileges=yes" in text
    assert "ProtectSystem=strict" in text
    assert f"ExecStart={paths.BINARY} serve --config {paths.SETTINGS}" in text
    assert '"listen": "127.0.0.1:9000"' in unit.settings(9000)
