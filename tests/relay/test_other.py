"""`--web-server other`: a VPS whose 80 and 443 are Traefik's, HAProxy's or a panel's."""

import json

import pytest

from mulebox.relay import check_here, install, paths, uninstall
from mulebox.relay.errors import RelayError
from mulebox.relay.system import Done

from .conftest import CDN_IP, NAME
from .helpers import options, plan, run, tree


@pytest.fixture
def traefik(vps):
    vps.programs, vps.active = set(), set()
    vps.answers["ss"] = Done(0, 'LISTEN 0 4096 *:443 *:* users:(("traefik",pid=1,fd=3))\n')
    return vps


def test_only_the_relay_is_installed_and_the_rules_are_said(traefik):
    done = run(traefik, name=NAME, web="other")
    files = tree(traefik)
    assert paths.BINARY in files and paths.UNIT in files
    record = json.loads(files[paths.INSTALLED])
    assert (record["web"], record["certificate"], record["import"]) == ("other", "own", "")
    assert not [path for path in record["files"] if path.startswith(("/etc/nginx", "/etc/caddy"))]
    assert not [argv for argv in traefik.ran if argv[0] in ("nginx", "caddy", "certbot") or "reload" in argv]
    for word in (NAME, "/mulebox/relay", "127.0.0.1:8478", "X-Real-IP", "Upgrade", "404", "network_mode: host"):
        assert word in done.owner_does
    assert "CF-Connecting-IP" not in done.owner_does
    assert not plan(traefik, name=NAME, web="other").steps


def test_behind_cloudflare_the_rules_name_its_header(traefik):
    traefik.dns[NAME] = [CDN_IP]
    assert "CF-Connecting-IP" in plan(traefik, name=NAME, web="other", cdn="cloudflare").owner_does
    assert "/mulebox/relay" in install.print_config(options(traefik, name=NAME, web="other"), traefik, "1.0.0",
                                                    lambda url: "198.51.100.0/24\n")


def test_uninstall_takes_the_relay_away_and_touches_no_web_server(traefik):
    before = tree(traefik)
    run(traefik, name=NAME, web="other")
    traefik.ran.clear()
    uninstall.uninstall(traefik, lambda line: None, purge=True)
    assert tree(traefik) == before
    assert not [argv for argv in traefik.ran if argv[0] in ("nginx", "caddy") or "reload" in argv]


def test_a_certificate_is_that_servers_own(traefik, pem):
    refused = plan(traefik, name=NAME, web="other", cert=pem[0], key=pem[1]).refusals
    assert [item["code"] for item in refused] == ["usage.invalid"]


def test_going_from_nginx_to_another_needs_an_uninstall(vps):
    run(vps, name=NAME)
    with pytest.raises(RelayError) as refused:
        run(vps, name=NAME, web="other")
    assert refused.value.error_code == "relay.conflict"


def test_the_check_asks_nothing_of_a_web_server_it_does_not_know(traefik):
    run(traefik, name=NAME, web="other")
    names = [result.check for result in check_here.here(traefik)]
    assert "site" not in names and "web-server" not in names and "relay" in names


@pytest.mark.parametrize("change", [{"port": 9000}, {"name": "r.example.com"}])
def test_the_digest_of_a_first_install_covers_the_port_and_the_name(traefik, change):
    """With no site of mulebox's own, they are only in files whose folder the install itself makes."""
    traefik.dns["r.example.com"] = traefik.dns[NAME]
    given = {"name": NAME, "web": "other", "port": 8479}
    shown = plan(traefik, **given)
    with pytest.raises(RelayError) as refused:
        run(traefik, expect=shown.digest, **{**given, **change})
    assert refused.value.error_code == "relay.plan_changed"
    run(traefik, expect=shown.digest, **given)
