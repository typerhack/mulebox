"""`mulebox relay plan` and `mulebox relay install`: the relay on a VPS that already serves other
sites with nginx or Caddy. plan only looks (no root) and says every change; install, as root,
makes the same plan again and carries it out (apply.py), refusing with a code and a fix when it
cannot, and putting everything back if a step fails. A second install finds nothing to change."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from mulebox.relay import apply, binary, certs, cloudflare, docker, inspect, names, nginx, \
    other, paths, webserver
from mulebox.relay.errors import RelayError
from mulebox.relay.plan import Plan
from mulebox.relay.plan_install import Want, build
from mulebox.relay.site import Site
from mulebox.relay.system import System, require_root

Say = Callable[[str], None]


@dataclass(frozen=True)
class Options:
    name: str | None = None
    ip: str | None = None
    web: str | None = None        # nginx or caddy; None: the one running
    cdn: str = "none"             # none, or cloudflare
    port: int = paths.PORT
    cert: str | None = None
    key: str | None = None
    email: str | None = None
    binary: str | None = None
    cloudflare_ips: str | None = None
    owner: str | None = None      # whose sudo rule (sudo_rule.py); None: root's own, no rule
    docker: bool = False          # the relay's image in Docker (docker.py)
    image: str | None = None      # with docker: an image in place of the release's


def make_plan(opts: Options, system: System, version: str,
              fetch_ips: cloudflare.Fetch | None = None, get=None) -> tuple[Plan, Want]:
    """What install would do, from what the VPS has now. Changes nothing."""
    if bool(opts.cert) != bool(opts.key):
        raise RelayError("--cert and --key go together", error_code="usage.invalid")
    if opts.image and not opts.docker:
        raise RelayError("--image goes with --docker", error_code="usage.invalid")
    if opts.docker and opts.binary:
        raise RelayError("--binary is for the relay as a program; with --docker, --image",
                         error_code="usage.invalid")
    if not 1024 <= opts.port <= 65535:
        raise RelayError(f"--port {opts.port} is not a port above 1023",
                         error_code="usage.invalid")
    name, sslip = names.choose(opts.name, opts.ip)
    if sslip and opts.cdn != "none":
        raise RelayError("a name under sslip.io cannot be behind a CDN",
                         error_code="relay.name", fix="leave out `--cdn`, or give `--name`")
    ranges = _ranges(opts, fetch_ips)
    found = inspect.facts(system, name, opts.web, ranges, opts.cert)
    if opts.docker:
        image = docker.choose(version, opts.image, get)
        program, ok = f"the image {image}", True
    else:
        image, (program, ok) = "", _program(opts, system, version)
    want = Want(name, sslip, found["web"], opts.cdn, opts.port, opts.cert, opts.key,
                opts.email, tuple(ranges) if opts.cdn == "cloudflare" else (), program, ok,
                opts.owner, opts.docker, image)
    plan = build(want, system, found, version)
    if found["certificate"]["mode"] == "certbot" and not plan.refusals:
        plan.unseen_digest = build(want, system, {**found, "certificate": dict(certs.UNSEEN)}, version).digest
    if not opts.docker and binary.found(system) == "":
        plan.refuse("relay.conflict", f"{paths.BINARY} is there and is not mulebox's relay",
                    "move it away; mulebox puts its own program there")
    return plan, want


def install(opts: Options, system: System, version: str, say: Say, expect: str | None = None,
            fetch_ips: cloudflare.Fetch | None = None, get=None) -> Plan:
    """Carries out the plan; the plan it carried out."""
    require_root(system)
    plan, want = make_plan(opts, system, version, fetch_ips, get)
    plan.stop()
    if expect and not plan.is_what_was_read(expect):
        raise RelayError(f"the VPS changed since the plan {expect} was made (it is {plan.digest} "
                         "now)", error_code="relay.plan_changed",
                         fix="`mulebox relay plan` again, read it, then install with its digest")
    if not plan.steps:
        say("nothing to change: the relay is installed as asked")
        return plan
    web = webserver.layout(system, want.web)
    if web.check and system.run(web.check).code != 0:
        raise RelayError(f"`{' '.join(web.check)}` fails before mulebox changed anything",
                         error_code="relay.web_server",
                         fix=f"for the owner: correct {want.web}'s configuration first")
    apply.run(plan, system, say, lambda: binary.obtain(version, opts.binary, get),
              tuple(web.check), tuple(web.reload))
    return plan


def print_config(opts: Options, system: System, version: str,
                 fetch_ips: cloudflare.Fetch | None = None) -> str:
    """The web server's site for the relay, for an owner who keeps the configuration by hand."""
    name, _ = names.choose(opts.name, opts.ip)
    ranges = tuple(_ranges(opts, fetch_ips)) if opts.cdn == "cloudflare" else ()
    kind = opts.web or webserver.choose(webserver.found(system), None)[0]
    if kind is None:
        raise RelayError("no single web server runs here", error_code="relay.web_server",
                         fix="`--web-server nginx`, `caddy` or `other`")
    if kind == webserver.OTHER:
        return other.rules(Site(name, opts.port), opts.cdn == "cloudflare")
    cert, key = certs.given_paths(name) if opts.cert else (
        (None, None) if kind == webserver.CADDY else certs.letsencrypt(name))
    site = Site(name, opts.port, cdn_ranges=ranges, acme=kind == webserver.NGINX and not opts.cert)
    text = webserver.layout(system, kind).render(site, cert, key)
    if kind == webserver.NGINX and ranges:
        text += f"\n# {paths.CLOUDFLARE}:\n" + nginx.cdn_include(ranges)
    return text


def _ranges(opts: Options, fetch_ips: cloudflare.Fetch) -> list[str]:
    if opts.cloudflare_ips:
        try:
            return cloudflare.ranges(Path(opts.cloudflare_ips).read_text(encoding="ascii"))
        except (OSError, UnicodeError) as exc:
            raise RelayError(f"{opts.cloudflare_ips} could not be read: {exc}") from None
    if opts.cdn == "cloudflare":
        return cloudflare.published(fetch_ips)
    try:  # only to tell a name already behind Cloudflare; not needed
        return cloudflare.published(fetch_ips)
    except RelayError:
        return []


def _program(opts: Options, system: System, version: str) -> tuple[str, bool]:
    if opts.binary:
        try:
            body = Path(opts.binary).read_bytes()
        except OSError as exc:
            raise RelayError(f"{opts.binary} could not be read: {exc}") from None
        here = system.layout.at(paths.BINARY)
        same = here.is_file() and here.read_bytes() == body
        return f"{opts.binary} (sha256 {hashlib.sha256(body).hexdigest()[:16]})", same
    ok = binary.found(system) == binary.line(version)
    return f"mulebox-relay {version} from the GitHub release, its SHA-256 checked", ok


def from_record(system: System, record: dict, **more) -> Options:
    """The options of an earlier install, to make it again (with `more` changed)."""
    cert = key = None
    if record.get("certificate") == "given":
        cert, key = (str(system.layout.at(p)) for p in certs.given_paths(record["name"]))
    docker_image = record.get("image") if record.get("docker") else None
    if docker_image and docker.PINNED.fullmatch(docker_image):
        docker_image = None  # the release's own: this mulebox's
    return Options(name=record["name"], web=record.get("web"), cdn=record.get("cdn", "none"),
                   port=record.get("port", paths.PORT), cert=cert, key=key,
                   docker=bool(record.get("docker")), image=docker_image, **more)


def refresh_cloudflare(system: System, say: Say, file: str | None, version: str,
                       fetch_ips: cloudflare.Fetch | None = None) -> Plan:
    """Cloudflare's ranges fetched again: the install made again with them."""
    record = inspect.installed(system)
    if not record or record.get("cdn") != "cloudflare":
        raise RelayError("no relay is installed here behind Cloudflare",
                         error_code="relay.not_installed",
                         fix="`mulebox relay install --cdn cloudflare --name <name>`")
    opts = from_record(system, record, cloudflare_ips=file)
    return install(opts, system, version, say, fetch_ips=fetch_ips)
