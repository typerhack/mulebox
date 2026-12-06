"""`mulebox relay check`: from outside with a stand-in network, and the VPS's own half on a VPS in
a folder, each failure with its code and fix."""

import json

from mulebox.relay import check, check_here, paths
from mulebox.relay.probe import Answer, Cert

from .conftest import CDN_IP, CDN_RANGES, NAME
from .helpers import run


class Net:
    def __init__(self, **answers):
        self.addresses = ["203.0.113.7"]
        self.tls = Cert(True, names=[NAME], issuer="Let's Encrypt", days_left=60)
        self.answers = {"plain": Answer(404), "relay": Answer(404),
                        "http": Answer(301, {"location": f"https://{NAME}/"}), **answers}
        self.sent = 0

    def resolve(self, name):
        return self.addresses

    def cert(self, name):
        return self.tls

    def get(self, name, path="/", secure=True, upgrade=False):
        return self.answers["plain" if secure else "http"]

    def relay(self, name):
        self.sent += 1
        return self.answers["relay"]


def by(results):
    return {r.check: r for r in results}


def test_a_good_relay_passes_from_outside():
    found = by(check.outside(NAME, Net()))
    assert all(r.ok for r in found.values()), found
    assert found["cdn"].said.startswith("no CDN")
    text, code = check.report(list(found.values()), as_json=False)
    assert code == 0 and text.endswith("every check passed")


def test_cloudflares_own_errors_are_named_with_their_fix():
    net = Net(plain=Answer(526, {"cf-ray": "x"}), relay=Answer(526, {"cf-ray": "x"}))
    found = by(check.outside(NAME, net))
    assert found["cdn"].said == "Cloudflare proxies the name"
    assert found["plain"].ok is False and "Full (strict)" in found["plain"].said
    assert found["cloudflare-ssl"].ok is None
    body, code = check.report(list(found.values()), as_json=True)
    assert code == 1 and json.loads(body)["ok"] is False


def test_no_dns_and_another_site_answering_fail():
    net = Net()
    net.addresses = []
    (only,) = check.outside(NAME, net)
    assert only.code == "relay.dns"
    found = by(check.outside(NAME, Net(plain=Answer(200))))
    assert found["plain"].ok is False and "another site" in found["plain"].said


def _relay_counts(vps, refused, seen):
    status = vps.layout.at(paths.STATUS)
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps({"refused": refused, "last_refused_from": seen}))


def test_the_vps_half_sees_the_request_reach_the_relay_with_the_clients_address(vps, pem):
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    vps.active.add(paths.SERVICE)
    _relay_counts(vps, 3, "192.0.2.1")
    net = Net()
    found = by(check_here.here(vps, net, sleep=lambda s: _relay_counts(vps, 4, "203.0.113.7"),
                               fetch_ips=lambda url: CDN_RANGES))
    assert net.sent == 1 and all(r.ok for r in found.values()), found
    assert "203.0.113.7" in found["address"].said


def test_the_vps_half_names_what_loses_the_request_or_the_address(vps, pem):
    run(vps, name=NAME, cdn="cloudflare", cert=pem[0], key=pem[1])
    vps.active.add(paths.SERVICE)
    _relay_counts(vps, 3, "")
    found = by(check_here.here(vps, Net(), sleep=lambda s: None,
                               fetch_ips=lambda url: CDN_RANGES))
    assert found["through"].ok is False and "Full (strict)" in found["through"].fix
    found = by(check_here.here(vps, Net(), sleep=lambda s: _relay_counts(vps, 4, CDN_IP),
                               fetch_ips=lambda url: CDN_RANGES))
    assert found["address"].ok is False and "cloudflare-ips" in found["address"].fix


def test_the_vps_half_with_the_relay_off_checks_what_it_can(vps, pem):
    assert by(check_here.here(vps))["installed"].code == "relay.not_installed"
    run(vps, name=NAME, cert=pem[0], key=pem[1])
    net = Net()
    found = by(check_here.here(vps, net))
    assert found["relay"].ok is None and "relay on" in found["relay"].fix
    assert found["site"].ok and found["user"].ok and found["program"].ok and net.sent == 0
