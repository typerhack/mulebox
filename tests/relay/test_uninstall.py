"""`mulebox relay uninstall`: exactly what install wrote, nothing of other sites, and all put
back when the web server refuses the result."""

import json

import pytest

from mulebox.relay import certs, decoy, install, paths, uninstall
from mulebox.relay.errors import RelayError
from mulebox.relay.system import Done

from .conftest import NAME
from .helpers import run, tree


def at(vps, path):
    return vps.layout.at(path)


def test_it_takes_away_what_install_wrote_and_keeps_the_homes_and_the_certificate(vps, pem):
    at(vps, "/etc/nginx/sites-available/other-site.conf").write_text("server {}\n")
    before = tree(vps)
    run(vps, name=NAME, cdn="cloudflare", cert=pem[0], key=pem[1])
    at(vps, f"{paths.STATE}/homes.json").write_text("{}")
    vps.ran.clear()
    uninstall.uninstall(vps, lambda line: None)
    assert ("systemctl", "disable", "--now", paths.SERVICE) in vps.ran
    assert vps.ran.index(("nginx", "-t")) < vps.ran.index(("systemctl", "reload", "nginx"))
    after = tree(vps)
    given = {str(path) for path in certs.given_paths(NAME)}
    assert {k for k in after if k not in before} == {
        paths.STATE, f"{paths.STATE}/homes.json", f"{paths.STATE}/{decoy.FILE}", paths.ETC, paths.TLS, *given}
    assert all(after[k] == v for k, v in before.items())
    with pytest.raises(RelayError) as caught:
        uninstall.uninstall(vps, lambda line: None)
    assert caught.value.error_code == "relay.not_installed"


def test_caddy_loses_only_the_import_line_and_the_site(caddy_vps):
    before = tree(caddy_vps)
    run(caddy_vps, name=NAME)
    uninstall.uninstall(caddy_vps, lambda line: None, purge=True)
    assert tree(caddy_vps) == before


def test_purge_also_takes_the_state_the_user_and_the_certificate(vps):
    run(vps, name=NAME)
    uninstall.uninstall(vps, lambda line: None, purge=True)
    assert not at(vps, paths.STATE).exists()
    assert ("userdel", paths.USER) in vps.ran
    assert ("certbot", "delete", "--cert-name", NAME, "--non-interactive") in vps.ran


def test_a_refused_result_puts_everything_back(caddy_vps):
    run(caddy_vps, name=NAME)
    before = tree(caddy_vps)
    caddy_vps.answers["caddy validate"] = [Done(1, err="bad"), Done(0)]
    with pytest.raises(RelayError) as caught:
        uninstall.uninstall(caddy_vps, lambda line: None)
    assert "put back" in str(caught.value)
    assert tree(caddy_vps) == before


def test_only_paths_install_could_have_written_and_still_marked_go(vps, pem):
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    record = json.loads(at(vps, paths.INSTALLED).read_text())
    victim = at(vps, "/etc/passwd")
    victim.write_text("root:x:0:0\n")
    record["files"].append("/etc/passwd")
    at(vps, paths.INSTALLED).write_text(json.dumps(record))
    at(vps, paths.UNIT).write_text("# the owner replaced it\n")
    uninstall.uninstall(vps, lambda line: None)
    assert victim.exists() and at(vps, paths.UNIT).exists()


def test_cloudflares_ranges_are_fetched_again_through_the_same_install(vps, pem):
    run(vps, name=NAME, cdn="cloudflare", cert=pem[0], key=pem[1])
    conf = at(vps, paths.CLOUDFLARE)
    assert "198.51.100.0/24" in conf.read_text()
    changed = install.refresh_cloudflare(vps, lambda line: None, None, vps.version,
                                         fetch_ips=lambda url: "192.0.2.0/24\n")
    assert [s.path for s in changed.steps if s.kind == "write"] == [paths.CLOUDFLARE]
    assert "192.0.2.0/24" in conf.read_text() and "198.51.100" not in conf.read_text()
    same = install.refresh_cloudflare(vps, lambda line: None, None, vps.version,
                                      fetch_ips=lambda url: "192.0.2.0/24\n")
    assert same.steps == []
