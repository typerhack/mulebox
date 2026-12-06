"""`mulebox relay install` on VPSes in a folder: it does what the plan says, a second run changes
nothing, and a failed step puts back every change and leaves the web server as it was."""

import hashlib
import io
import json
import os
import tarfile

import pytest

from mulebox.relay import install, paths
from mulebox.relay.errors import RelayError
from mulebox.relay.install import Options
from mulebox.relay.system import Done

from .conftest import NAME
from .helpers import plan, run, tree


def at(vps, path):
    return vps.layout.at(path)


def test_nginx_with_a_given_certificate_is_installed_off_and_reloaded_once_checked(vps, pem):
    shown = plan(vps, name=NAME, cdn="cloudflare", cert=pem[0], key=pem[1])
    done = run(vps, expect=shown.digest, name=NAME, cdn="cloudflare", cert=pem[0], key=pem[1])
    assert [s.public() for s in done.steps] == [s.public() for s in shown.steps]
    block = at(vps, paths.NGINX_AVAILABLE).read_text()
    assert f"ssl_certificate {paths.TLS}/{NAME}.crt;" in block
    assert os.readlink(at(vps, paths.NGINX_ENABLED)) == paths.NGINX_AVAILABLE
    assert at(vps, paths.CLOUDFLARE).read_text().count("set_real_ip_from") == 1
    assert at(vps, f"{paths.TLS}/{NAME}.key").stat().st_mode & 0o777 == 0o600
    assert at(vps, paths.STATE).stat().st_mode & 0o777 == 0o700
    web = [r for r in vps.changing() if r[0] == "nginx" or r[-1] == "nginx"]
    assert web == [("nginx", "-t"), ("nginx", "-t"), ("systemctl", "reload", "nginx")]
    assert not [r for r in vps.ran if r[:2] in (("systemctl", "start"), ("systemctl", "enable"))]
    record = json.loads(at(vps, paths.INSTALLED).read_text())
    assert record["made_user"] and record["web"] == "nginx" and record["name"] == NAME
    for path in record["files"]:
        if not at(vps, path).is_symlink() and path != paths.BINARY:
            assert paths.MARK in at(vps, path).read_text(), path


def test_a_second_install_changes_nothing(vps, pem):
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    before, vps.ran = tree(vps), []
    again = run(vps, name=NAME, cert=pem[0], key=pem[1])
    assert again.steps == [] and tree(vps) == before
    assert [r for r in vps.changing() if r != ("nginx", "-t")] == []


def test_caddy_gets_its_own_file_and_one_import_line(caddy_vps):
    first = caddy_vps.layout.at(paths.CADDYFILE).read_text()
    run(caddy_vps, name=NAME)
    site = at(caddy_vps, paths.CADDY_SITE).read_text()
    assert f"{NAME} {{" in site and "handle_errors" in site and "tls " not in site
    caddyfile = at(caddy_vps, paths.CADDYFILE).read_text()
    assert caddyfile == first + f"import {paths.CADDY_SITE}\n"
    web = [r for r in caddy_vps.changing() if r[0] == "caddy" or r[-1] == "caddy"]
    assert web[-2][:2] == ("caddy", "validate") and web[-1] == ("systemctl", "reload", "caddy")
    assert not caddy_vps.commands("certbot")
    before = tree(caddy_vps)
    assert run(caddy_vps, name=NAME).steps == [] and tree(caddy_vps) == before


def test_with_no_certificate_nginx_gets_one_from_certbot_through_port_80(vps):
    vps.dns["203-0-113-7.sslip.io"] = ["203.0.113.7"]
    run(vps, ip="203.0.113.7", email="alice@example.com")
    name = "203-0-113-7.sslip.io"
    (certbot,) = vps.commands("certbot")
    assert certbot[:6] == ("certbot", "certonly", "--webroot", "-w", paths.ACME, "-d")
    block = at(vps, paths.NGINX_AVAILABLE).read_text()
    assert f"ssl_certificate {paths.LETSENCRYPT}/{name}/fullchain.pem;" in block
    reloads = [r for r in vps.ran if r == ("systemctl", "reload", "nginx")]
    assert len(reloads) == 2  # port 80 for the challenge, then the whole site
    assert run(vps, ip="203.0.113.7").steps == [], "a certificate already there is used again"


def test_a_site_the_web_server_refuses_is_all_taken_back(caddy_vps):
    before = tree(caddy_vps)
    caddy_vps.answers["caddy validate"] = [Done(0), Done(1, err="Error: adapting config: bad"),
                                           Done(0)]
    with pytest.raises(RelayError) as caught:
        run(caddy_vps, name=NAME)
    assert caught.value.error_code == "relay.web_check" and "bad" in str(caught.value)
    assert "put back" in str(caught.value)
    del caddy_vps.answers["caddy validate"]
    assert tree(caddy_vps) == before
    assert ("systemctl", "reload", "caddy") not in caddy_vps.ran
    assert ("userdel", paths.USER) in caddy_vps.ran and paths.USER not in caddy_vps.users


def test_a_failure_after_a_reload_reloads_the_web_server_as_it_was(vps):
    before = tree(vps)
    vps.answers["certbot certonly"] = Done(1, err="Challenge failed")
    with pytest.raises(RelayError) as caught:
        run(vps, name=NAME)
    assert "Challenge failed" in str(caught.value)
    assert "`nginx -t` passes again" in str(caught.value)
    assert tree(vps) == before
    reloads = [i for i, r in enumerate(vps.ran) if r == ("systemctl", "reload", "nginx")]
    assert len(reloads) == 2 and vps.ran[reloads[1] - 1] == ("nginx", "-t")


def test_it_refuses_a_changed_plan_a_broken_web_server_and_no_root(vps, pem):
    shown = plan(vps, name=NAME, cert=pem[0], key=pem[1])
    vps.layout.at("/proc/net").mkdir(parents=True)
    vps.layout.at("/proc/net/if_inet6").write_text("")
    with pytest.raises(RelayError) as caught:
        run(vps, expect=shown.digest, name=NAME, cert=pem[0], key=pem[1])
    assert caught.value.error_code == "relay.plan_changed"
    vps.answers["nginx -t"] = Done(1, err="emerg")
    before = tree(vps)
    with pytest.raises(RelayError) as caught:
        run(vps, name=NAME, cert=pem[0], key=pem[1])
    assert caught.value.error_code == "relay.web_server" and tree(vps) == before
    vps.root_user = False
    with pytest.raises(RelayError) as caught:
        run(vps, name=NAME)
    assert caught.value.error_code == "relay.not_root"


def test_a_refusal_stops_install_before_any_change(vps, pem):
    vps.layout.at(paths.NGINX_AVAILABLE).write_text("# the owner's own\n")
    before = tree(vps)
    with pytest.raises(RelayError) as caught:
        run(vps, name=NAME, cert=pem[0], key=pem[1])
    assert caught.value.error_code == "relay.conflict" and tree(vps) == before
    assert vps.changing() == []


def test_the_release_program_is_checked_against_its_sha256(vps, pem, monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as tar:
        body = b"\x7fELF relay"
        info = tarfile.TarInfo("mulebox-relay")
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    archive = packed.getvalue()
    file = f"mulebox-relay-{vps.version}-x86_64-unknown-linux-musl.tar.gz"
    files = {file: archive, f"{file}.sha256": f"{hashlib.sha256(archive).hexdigest()}  {file}\n"
             .encode()}
    install.install(Options(name=NAME, cert=pem[0], key=pem[1]), vps, vps.version,
                    lambda line: None, fetch_ips=lambda url: "198.51.100.0/24\n",
                    get=lambda url: files[url.rsplit("/", 1)[1]])
    assert at(vps, paths.BINARY).read_bytes() == b"\x7fELF relay"
