"""`mulebox relay plan`: what it finds on VPSes in several states, and that it changes nothing."""

import json
import os
import shutil
from pathlib import Path

import pytest

from mulebox.relay import decoy, paths, sudo_rule
from mulebox.relay.errors import RelayError
from mulebox.relay.system import Done

from .conftest import CDN_IP, NAME, make_cert
from .helpers import plan, run, tree


def kinds(found):
    return [(s.kind, s.path) for s in found.steps]


def test_on_a_fresh_nginx_vps_it_lists_every_change_and_makes_none(vps, pem):
    before = tree(vps)
    found = plan(vps, name=NAME, cert=pem[0], key=pem[1])
    assert not found.refusals
    assert tree(vps) == before and vps.changing() == []
    steps = kinds(found)
    assert steps[0] == ("user", paths.USER)
    assert ("write", paths.UNIT) in steps and ("write", paths.NGINX_AVAILABLE) in steps
    assert ("link", paths.NGINX_ENABLED) in steps and ("program", paths.BINARY) in steps
    assert [s.kind for s in found.steps].index("check") < [s.kind for s in found.steps].index(
        "reload")
    assert steps[-2] == ("write", paths.INSTALLED)
    assert found.steps[-1].argv == ("systemctl", "try-restart", paths.SERVICE)
    site = next(s for s in found.steps if s.path == paths.NGINX_AVAILABLE)
    assert "location = /mulebox/relay" in site.text and paths.MARK in site.text
    body = found.public()
    assert body["needs_root"] and body["digest"] == found.digest
    assert found.found["web"] == "nginx" and found.found["dns"]["points"] == "vps"


def test_the_digest_follows_the_steps(vps, pem):
    one = plan(vps, name=NAME, cert=pem[0], key=pem[1])
    assert plan(vps, name=NAME, cert=pem[0], key=pem[1]).digest == one.digest
    assert plan(vps, name=NAME, cert=pem[0], key=pem[1], port=9000).digest != one.digest


def test_it_names_the_web_server_when_not_exactly_one_runs(vps, pem):
    vps.programs, vps.active = {"nginx", "caddy"}, {"nginx", "caddy"}
    found = plan(vps, name=NAME, cert=pem[0], key=pem[1])
    assert found.refusals[0]["code"] == "relay.web_server" and "both" in found.refusals[0][
        "message"]
    vps.active = set()
    assert "no web server" in plan(vps, name=NAME).refusals[0]["message"]
    vps.programs, vps.active = {"nginx"}, {"nginx"}
    found = plan(vps, name=NAME, web="caddy", cert=pem[0], key=pem[1])
    assert "caddy is not installed" in found.refusals[0]["message"]


def test_caddy_named_when_both_run_is_used(caddy_vps, pem):
    caddy_vps.programs.add("nginx")
    caddy_vps.active.add("nginx")
    found = plan(caddy_vps, name=NAME, web="caddy")
    assert not found.refusals and found.found["web"] == "caddy"
    assert ("line", paths.CADDYFILE) in kinds(found)
    assert found.found["certificate"]["mode"] == "caddy"
    assert not any(s.argv[:1] == ("certbot",) for s in found.steps)


def test_a_name_another_nginx_site_serves_is_refused(vps):
    other = vps.layout.at("/etc/nginx/sites-enabled/shop.conf")
    other.write_text(f"server {{ server_name shop.example.com {NAME}; }}\n")
    found = plan(vps, name=NAME)
    assert found.refusals[0]["code"] == "relay.name_taken"
    assert "/etc/nginx/sites-enabled/shop.conf" in found.refusals[0]["message"]
    other.write_text(f"server {{ server_name shop.example.com; }} # {NAME}\n")
    assert not plan(vps, name=NAME).refusals


def test_a_name_another_caddy_site_serves_is_refused(caddy_vps):
    caddy_vps.layout.at(paths.CADDYFILE).write_text(f"https://{NAME}:443 {{\n\trespond x\n}}\n")
    found = plan(caddy_vps, name=NAME, web="caddy")
    assert [r["code"] for r in found.refusals] == ["relay.name_taken"]


def test_a_file_mulebox_did_not_write_is_not_overwritten(vps, pem):
    vps.layout.at(paths.NGINX_AVAILABLE).write_text("# the owner's own\n")
    found = plan(vps, name=NAME, cert=pem[0], key=pem[1])
    assert found.refusals[0]["code"] == "relay.conflict"
    binary = vps.layout.at(paths.BINARY)
    binary.write_text("")
    vps.answers[f"{paths.BINARY} --version"] = Done(0, "something else 2.0\n")
    assert "relay.conflict" in [r["code"] for r in plan(vps, name=NAME, cert=pem[0],
                                                         key=pem[1]).refusals]


def test_dns_that_cannot_give_a_certificate_is_refused_and_a_cdn_is_noticed(vps, pem):
    vps.dns = {}
    found = plan(vps, name=NAME)
    assert found.refusals[0]["code"] == "relay.dns" and "203.0.113.7" in found.refusals[0][
        "fix"]
    assert not plan(vps, name=NAME, cert=pem[0], key=pem[1]).refusals  # a given one needs none
    vps.dns = {NAME: ["192.0.2.44"]}
    assert plan(vps, name=NAME).refusals[0]["code"] == "relay.dns"
    vps.dns = {NAME: [CDN_IP]}
    found = plan(vps, name=NAME)
    assert found.found["dns"]["points"] == "cdn"
    assert any("--cdn cloudflare" in w for w in found.warnings)
    assert any("DNS only" in w for w in plan(vps, name=NAME, cdn="cloudflare").warnings)


def test_a_certificate_for_another_name_is_refused(vps, tmp_path):
    folder = tmp_path / "other"
    folder.mkdir()
    cert, key = make_cert(folder, "shop.example.com")
    found = plan(vps, name=NAME, cert=cert, key=key)
    assert found.refusals[0]["code"] == "relay.certificate"
    assert "does not cover" in found.refusals[0]["message"]


def test_another_system_is_refused(vps, pem):
    vps.system_kind = "Darwin"
    assert plan(vps, name=NAME, cert=pem[0], key=pem[1]).refusals[0]["code"] == \
        "relay.unsupported"


def test_files_root_alone_can_read_do_not_change_the_digest(vps, pem):
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    as_root = plan(vps, name=NAME, cert=pem[0], key=pem[1])
    assert as_root.steps == []
    key = vps.layout.at(f"{paths.TLS}/{NAME}.key")
    key.chmod(0o000)  # as root's 0600 key is to the VPS's user
    try:
        as_user = plan(vps, name=NAME, cert=pem[0], key=pem[1])
    finally:
        key.chmod(0o600)
    assert as_user.steps and all(s.maybe for s in as_user.steps)
    assert as_user.digest == as_root.digest


def test_a_key_only_root_can_read_is_planned_as_a_copy_never_read(vps, pem):
    """The VPS's user plans; the given key is root's alone (as a Cloudflare origin key is)."""
    source = Path(pem[1])
    secret = source.read_text()
    source.chmod(0o000)
    try:
        as_user = plan(vps, name=NAME, cert=pem[0], key=pem[1])
    finally:
        source.chmod(0o600)
    [copy] = [s for s in as_user.steps if s.kind == "copy"]
    assert copy.text == pem[1] and copy.maybe and copy.path.endswith(f"{NAME}.key")
    assert "PRIVATE KEY" not in json.dumps(as_user.public()) and secret not in as_user.text()
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    assert secret.strip() in vps.layout.at(copy.path).read_text()


def test_a_reinstall_with_the_kept_certificate_root_alone_reads_is_not_refused(vps, pem):
    """The upgrade relay.md gives: --cert and --key from the relay's own tls folder, which only
    root reads; plan, as the VPS's user, used to call the certificate unreadable PEM."""
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    tls = vps.layout.at(paths.TLS)
    kept = [str(tls / f"{NAME}.crt"), str(tls / f"{NAME}.key")]
    assert run(vps, name=NAME, cert=kept[0], key=kept[1]).steps == []
    tls.chmod(0o000)
    try:
        as_user = plan(vps, name=NAME, cert=kept[0], key=kept[1])
    finally:
        tls.chmod(0o700)
    assert as_user.refusals == []
    copies = {s.path for s in as_user.steps if s.kind == "copy"}
    assert {f"{paths.TLS}/{NAME}.crt", f"{paths.TLS}/{NAME}.key"} <= copies
    assert all(s.maybe for s in as_user.steps if s.kind == "copy")


@pytest.mark.parametrize("case", ["first", "again", "renewed", "older rule", "no decoy"])
def test_a_plan_without_root_has_the_digest_of_roots_install(vps, pem, monkeypatch, case):
    """Only root looks into sudo's folder, the certificate's and the relay's: `--expect` refused the owner's own plan."""
    vps.programs.add("visudo")
    vps.layout.at("/etc/sudoers.d").mkdir(parents=True)
    given = {"name": NAME, "cert": pem[0], "key": pem[1], "owner": "alice"}
    rule = vps.layout.at(sudo_rule.PATH)
    if case != "first":
        run(vps, **given)
    if case == "renewed":
        make_cert(vps.layout.root)
    if case == "older rule":
        rule.chmod(0o600)
        rule.write_text(rule.read_text() + "# older\n")
    if case == "no decoy":
        vps.layout.at(f"{paths.STATE}/{decoy.FILE}").unlink()

    def refuse(*args):
        raise PermissionError
    hidden, access = (str(rule.parent), str(vps.layout.at(paths.TLS))), os.access
    with monkeypatch.context() as patch:
        patch.setattr(os, "access", lambda path, mode: not str(path).startswith(hidden) and access(path, mode))
        patch.setattr(decoy, "_plain", refuse)
        shown = plan(vps, **given)
    done = run(vps, expect=shown.digest, **given)
    if case == "renewed":
        assert "reload" in [s.kind for s in done.steps], "the web server takes the new certificate"
    assert plan(vps, **given).steps == []


@pytest.mark.parametrize("installed", [False, True])
def test_the_digest_covers_the_sudo_rule_and_the_certificates_name(vps, pem, monkeypatch, installed):
    """Their steps are left out of the digest, as only root sees whether they are needed; what they would write is not."""
    vps.programs.add("visudo")
    vps.layout.at("/etc/sudoers.d").mkdir(parents=True)
    given = {"name": NAME, "cert": pem[0], "key": pem[1], "owner": "alice"}
    if installed:
        run(vps, **given)
    shown = plan(vps, **given).digest
    assert plan(vps, **{**given, "owner": "bob"}).digest != shown
    other = Path(pem[0]).with_name("other.pem")
    other.write_text(Path(pem[0]).read_text())
    assert plan(vps, **{**given, "cert": str(other)}).digest != shown
    text = sudo_rule.text
    monkeypatch.setattr(sudo_rule, "text", lambda *args: text(*args) + "alice ALL=(root) NOPASSWD: ALL\n")
    changed = plan(vps, **given)
    assert changed.digest != shown and any("NOPASSWD: ALL\n" in one for one in changed.covers)
    with pytest.raises(RelayError):
        run(vps, expect=shown, **given)


@pytest.mark.parametrize("case", ["again", "new site", "no certificate"])
def test_a_certificate_of_certbots_that_only_root_sees_leaves_the_digest_as_it_is(vps, monkeypatch, case):
    live = vps.layout.at(paths.LETSENCRYPT)
    if case == "no certificate":
        live.mkdir(parents=True)  # of another site
    else:
        run(vps, name=NAME)
    if case == "new site":
        vps.layout.at(paths.NGINX_AVAILABLE).unlink()
    vps.root_user = False
    live.chmod(0o000)
    try:
        shown = plan(vps, name=NAME)
    finally:
        live.chmod(0o755)
        vps.root_user = True
    fetch = [s for s in shown.steps if s.argv[:1] == ("certbot",)]
    assert len(fetch) == 1 and fetch[0].maybe and "only if root finds" in fetch[0].why
    asked = len(vps.commands("certbot"))
    with pytest.raises(RelayError):
        run(vps, expect=shown.digest, name=NAME, email="alice@example.com")  # another certbot line than was read
    run(vps, expect=shown.digest, name=NAME)
    assert len(vps.commands("certbot")) - asked == (case == "no certificate")
    assert plan(vps, name=NAME).steps == []


def test_a_certificate_that_is_gone_is_fetched_and_the_site_is_whole_again(vps):
    run(vps, name=NAME)
    site = vps.layout.at(paths.NGINX_AVAILABLE)
    whole = site.read_text()
    shutil.rmtree(vps.layout.at(f"{paths.LETSENCRYPT}/{NAME}"))
    run(vps, name=NAME)
    assert site.read_text() == whole and "ssl_certificate" in whole


@pytest.mark.parametrize("seen", [True, False])
def test_a_plan_that_saw_the_certificate_is_held_to_what_it_saw(vps, seen):
    """There when it was read and gone at install, certbot would run unread; the other way round it changed too."""
    if seen:
        run(vps, name=NAME)
        vps.layout.at(paths.NGINX_AVAILABLE).unlink()
    shown, live = plan(vps, name=NAME), vps.layout.at(f"{paths.LETSENCRYPT}/{NAME}")
    assert any(s.argv[:1] == ("certbot",) for s in shown.steps) is not seen
    if seen:
        shutil.rmtree(live)
    else:
        vps.run(["certbot", "certonly", "-d", NAME])
    asked = len(vps.commands("certbot"))
    with pytest.raises(RelayError) as refused:
        run(vps, expect=shown.digest, name=NAME)
    assert refused.value.error_code == "relay.plan_changed" and len(vps.commands("certbot")) == asked
