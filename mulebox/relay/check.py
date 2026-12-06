"""`mulebox relay check`: read-only, from anywhere. From outside it looks at what a dev machine
will meet: the name in DNS, the outer HTTPS certificate, a plain request and a WebSocket upgrade
with a wrong token each answering 404, plain HTTP, and Cloudflare in front as far as its answers
show. `--vps <ssh name>` then runs the VPS's own half over SSH (check_here.py): the service, its
user and program, the site, and a request through the public name that the relay must count,
with the client's address as the web server passed it."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from mulebox.relay.probe import Probe

# Cloudflare's own answers when it cannot reach the origin or trust it
# (https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/)
CF_ORIGIN = {
    521: ("Cloudflare reaches no web server on the VPS's port 443",
          "for the owner: the web server running, and port 443 open in the VPS's firewall"),
    522: ("Cloudflare's connection to the VPS timed out",
          "for the owner: port 443 open to Cloudflare's ranges in the VPS's firewall"),
    523: ("Cloudflare cannot reach the VPS's address",
          "for the owner: the DNS record's address is the VPS's"),
    525: ("Cloudflare could not complete TLS with the VPS",
          "for the owner: the site's certificate installed (`mulebox relay plan` on the VPS)"),
    526: ("Cloudflare does not trust the VPS's certificate (SSL/TLS mode Full (strict))",
          "a certificate for the name from Let's Encrypt, Caddy or a Cloudflare origin "
          "certificate (`mulebox relay install --cert`)"),
}


@dataclass
class Result:
    check: str
    ok: bool | None          # None: not checked, with why
    said: str
    fix: str = ""
    code: str = ""

    def line(self) -> str:
        mark = {True: "ok  ", False: "FAIL", None: "skip"}[self.ok]
        text = f"{mark} {self.check}: {self.said}"
        if self.ok is False:
            text += f"\n       [{self.code or 'relay.check'}] fix: {self.fix}"
        elif self.ok is None and self.fix:
            text += f"\n       {self.fix}"
        return text


def outside(name: str, probe: Probe | None = None) -> list[Result]:
    probe = probe or Probe()
    found: list[Result] = []
    addresses = probe.resolve(name)
    if not addresses:
        return [Result("dns", False, f"{name} has no address in DNS", "for the owner: an A "
                       "record for the name to the VPS (or proxied by Cloudflare)", "relay.dns")]
    found.append(Result("dns", True, f"{name} is {', '.join(addresses)}"))
    cert = probe.cert(name)
    if cert.ok:
        days = f", {cert.days_left} days left" if cert.days_left is not None else ""
        soon = cert.days_left is not None and cert.days_left < 14
        found.append(Result("https", not soon, f"a certificate for {name} from {cert.issuer or 'an '
                            'issuer this machine trusts'}{days}",
                            "for the owner: renewal on the VPS (`systemctl list-timers certbot` "
                            "or Caddy's log)" if soon else ""))
    else:
        found.append(Result("https", False, f"no trusted HTTPS on {name}: {cert.error}",
                            "for the owner: `mulebox relay plan` on the VPS says what the site "
                            "lacks"))
    plain = probe.get(name)
    behind = "cf-ray" in plain.headers or plain.headers.get("server", "") == "cloudflare"
    found.append(Result("cdn", True, "Cloudflare proxies the name" if behind else
                        "no CDN in front: the VPS answers directly"))
    found.append(_answer("plain", "a request for /", plain))
    found.append(_answer("relay", "an upgrade with a token no home has", probe.relay(name)))
    http = probe.get(name, secure=False)
    if http.status in (301, 302, 307, 308) and \
            http.headers.get("location", "").startswith(f"https://{name}"):
        found.append(Result("http", True, "plain HTTP is sent on to HTTPS"))
    else:
        found.append(_answer("http", "plain HTTP", http))
    if behind:
        found.append(Result("cloudflare-ssl", None, "Cloudflare's SSL/TLS mode cannot be seen "
                            "from outside; Flexible would send the relay's requests to port 80, "
                            "where they meet 404", "`--vps <ssh name>` checks that the relay "
                            "gets them"))
    return found


def _answer(check: str, what: str, answer) -> Result:
    if answer.status == 404:
        return Result(check, True, f"{what} answers 404")
    if answer.status in CF_ORIGIN:
        said, fix = CF_ORIGIN[answer.status]
        return Result(check, False, f"{what}: {answer.status}, {said}", fix)
    if answer.status == 0:
        return Result(check, False, f"{what}: no answer ({answer.error})",
                      "for the owner: the web server running, ports 80 and 443 open")
    return Result(check, False, f"{what} answers {answer.status}, not 404: another site or a "
                  "default page answers for the name", "for the owner: `mulebox relay plan` on "
                  "the VPS shows which site serves it")


def report(results: list[Result], as_json: bool) -> tuple[str, int]:
    failed = [r for r in results if r.ok is False]
    if as_json:
        body = {"ok": not failed, "checks": [asdict(r) for r in results]}
        return json.dumps(body, indent=2), 1 if failed else 0
    lines = [r.line() for r in results]
    lines.append(f"{len(failed)} failed" if failed else "every check passed")
    return "\n".join(lines), 1 if failed else 0
