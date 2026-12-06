"""The relay's site for nginx and for Caddy, both made from one description (site.py): the same
address, upstream, limits and answers in each."""

from mulebox.relay import caddy, nginx, paths
from mulebox.relay.site import BODY_MAX, DIAL_TIMEOUT_S, WIRE_PATH, Site

CDN = ("198.51.100.0/24", "2001:db8::/32")


def test_nginx_answers_404_to_all_but_the_relays_one_address():
    text = nginx.render(Site("m.example.com", 8478, cdn_ranges=CDN), "/c.pem", "/k.pem")
    assert text.count("server {") == 2 and paths.MARK in text.splitlines()[0]
    assert f"location = {WIRE_PATH} {{" in text
    assert "proxy_pass http://127.0.0.1:8478;" in text
    assert "error_page 404 502 504 = @gone;" in text and "proxy_intercept_errors on;" in text
    assert text.count("return 404;") == 3
    assert f"include {paths.CLOUDFLARE};" in text
    assert f"client_max_body_size {BODY_MAX};" in text
    assert f"proxy_connect_timeout {DIAL_TIMEOUT_S}s;" in text
    # a valid token's 429 and 503 pass as they are: no error_page names them
    assert not [ln for ln in text.splitlines() if "error_page" in ln and ("429" in ln or "503" in ln)]
    assert "acme-challenge" not in text
    renewed = nginx.render(Site("m.example.com", acme=True), "/c.pem", "/k.pem")
    assert renewed.count("acme-challenge") == 2  # on 80 and 443, for a CDN that redirects


def test_nginx_before_a_certificate_serves_only_port_80():
    text = nginx.render(Site("m.example.com", acme=True, ipv6=False, secure=False))
    assert "listen 443" not in text and "listen [::]" not in text
    assert f"root {paths.ACME};" in text


def test_nginx_trusts_the_cdns_header_from_its_ranges_only():
    conf = nginx.cdn_include(CDN)
    assert "set_real_ip_from 198.51.100.0/24;" in conf and "set_real_ip_from 2001:db8::/32;" in conf
    assert "real_ip_header CF-Connecting-IP;" in conf and paths.MARK in conf


def test_caddy_answers_404_to_all_but_the_relays_one_address():
    text = caddy.render(Site("m.example.com", 8478))
    assert paths.MARK in text.splitlines()[0]
    assert "http://m.example.com {" in text and "\nm.example.com {" in text
    assert f"\t@relay path {WIRE_PATH}" in text
    assert "reverse_proxy 127.0.0.1:8478 {" in text
    assert "header_up X-Real-IP {remote_host}" in text
    assert text.count("handle_errors {") == 2 and text.count("respond 404") == 2
    assert "@gone status 404" in text  # the relay's own 404 becomes Caddy's
    assert f"max_size {BODY_MAX.upper()}B" in text and f"dial_timeout {DIAL_TIMEOUT_S}s" in text
    assert "tls " not in text and "trusted_proxies" not in text  # Caddy's own certificate
    assert text.count("{") == text.count("}")


def test_caddy_trusts_the_cdns_header_only_on_the_cdns_connections():
    text = caddy.render(Site("m.example.com", cdn_ranges=CDN), "/c.pem", "/k.pem")
    assert "\ttls /c.pem /k.pem" in text
    assert f"remote_ip {' '.join(CDN)}" in text and f"not remote_ip {' '.join(CDN)}" in text
    assert "header_up X-Real-IP {http.request.header.CF-Connecting-IP}" in text
    assert "header_up X-Real-IP {remote_host}" in text
    assert text.count("{") == text.count("}")


def test_both_come_from_the_same_description():
    for port in (8478, 9100):
        site = Site("m.example.com", port)
        assert f"127.0.0.1:{port}" in nginx.render(site, "/c", "/k")
        assert f"127.0.0.1:{port}" in caddy.render(site)
