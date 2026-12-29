"""The install plan: from what inspect.py found, the steps that bring the VPS to the relay as
asked, and only those, so a second install on the same VPS finds nothing to change."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace

from mulebox.relay import certs, command_link, decoy, docker, docker_plan, nginx, other, paths, \
    sudo_rule, unit, webserver
from mulebox.relay.plan import Plan, Step
from mulebox.relay.site import Site
from mulebox.relay.system import System, has_user, out_of_sight


@dataclass(frozen=True)
class Want:
    name: str
    sslip: bool
    web: str
    cdn: str
    port: int
    cert: str | None
    key: str | None
    email: str | None
    ranges: tuple[str, ...]
    program: str            # where the program comes from, as said in the plan
    program_ok: bool        # the program there is this version already
    owner: str | None = None  # the user whose sudo rule switches the relay (sudo_rule.py)
    docker: bool = False    # the relay's image in Docker, in place of the user and program
    image: str = ""         # with docker: the image, by its digest for the release's


def build(want: Want, system: System, found: dict, version: str) -> Plan:
    plan = Plan("install", found)
    _refusals(plan, want, system, found)
    path = docker_plan.refusals(plan, system, found, want.docker)
    if plan.refusals:
        return plan
    files = _Files(system, plan)
    web = webserver.layout(system, want.web)
    made_user = not want.docker and not has_user(system)
    if made_user:
        plan.steps.append(Step("user", paths.USER, why="the relay runs as its own user"))
    if path:
        docker_plan.install_steps(plan, system, path, want.image)
        if plan.refusals:
            return plan
    else:
        files.folder(paths.STATE, 0o700, owner=paths.USER)
    decoy.step(plan, system, want.name, path, want.image)
    files.folder(paths.ETC, 0o755)
    if not path and not want.program_ok:
        plan.steps.append(Step("program", paths.BINARY, want.program, 0o755))
    files.write(paths.SETTINGS, unit.settings(want.port), 0o644)
    if files.write(paths.UNIT, docker.unit(path, want.image) if path else unit.service(), 0o644):
        plan.steps.append(Step("command", argv=("systemctl", "daemon-reload"),
                               undo=("systemctl", "daemon-reload")))
    _sudo_rule(plan, want, system, files, found, path)
    command = command_link.plan(plan, system, found.get("installed"))
    cert, key, fetch = (None, None, False) if want.web == webserver.OTHER else _certificate(
        want, found, files)
    site = Site(want.name, want.port, cdn_ranges=want.ranges, ipv6=_ipv6(system),
                acme=want.web == webserver.NGINX and found["certificate"]["mode"] == "certbot")
    if want.web == webserver.NGINX and want.ranges:
        files.write(paths.CLOUDFLARE, nginx.cdn_include(want.ranges), 0o644, web=True)
    unseen = bool(found["certificate"].get("unseen"))
    if fetch:
        _fetch(plan, files, web, replace(site, secure=False), want, unseen)
    if want.web == webserver.OTHER:
        plan.owner_does = other.rules(site, want.cdn == "cloudflare")
    else:
        _site(files, web, site, cert, key, again=fetch, maybe=unseen)
        _check(plan, web)
    record = {"comment": f"{paths.HEADER}.", "version": version, "name": want.name,
              "web": want.web, "cdn": want.cdn, "port": want.port, "sslip": want.sslip,
              "certificate": found["certificate"]["mode"], "files": sorted(set(files.ours)),
              "import": web.import_into or "", "command": command,
              "made_user": made_user or bool((found.get("installed") or {}).get("made_user"))}
    if path:
        record.update(docker=True, image=want.image, docker_path=path)
    files.write(paths.INSTALLED, json.dumps(record, indent=2) + "\n", 0o644, record=True)
    relay_parts = (paths.BINARY, paths.SETTINGS, paths.UNIT)
    if any(s.path in relay_parts and not s.maybe for s in plan.steps):
        plan.steps.append(Step("later", argv=("systemctl", "try-restart", paths.SERVICE),
                               why="a relay that is on takes the change; one that is off stays "
                               "off"))
    if path:
        docker_plan.replaced(plan, found, path, want.image)
    return plan


def _sudo_rule(plan: Plan, want: Want, system: System, files: "_Files", found: dict,
               docker_path: str | None) -> None:
    """The owner's rule to switch the relay with no password, checked by sudo's own visudo. An
    install with no owner (as root) keeps a rule an earlier one wrote, and still lists it, so
    uninstall takes it away."""
    if not want.owner:
        if sudo_rule.PATH in ((found.get("installed") or {}).get("files") or []):
            files.ours.append(sudo_rule.PATH)
        return
    if not sudo_rule.valid(want.owner):
        plan.refuse("usage.invalid", f"{want.owner!r} is not a user name",
                    "`--owner <user>` names the user who runs `mulebox away` over ssh")
        return
    if not system.has(sudo_rule.VISUDO):
        plan.warnings.append("sudo is not installed: no rule to switch the relay with no "
                             "password; `mulebox away` then cannot switch it")
        return
    before = len(plan.steps)
    rule = sudo_rule.text(want.owner, sudo_rule.systemctl(system), docker_path)
    plan.covers.append(rule)  # what may run as root with no password: never changed unseen
    files.write(sudo_rule.PATH, rule, 0o440, hidden=True)
    if len(plan.steps) > before:
        plan.steps.append(Step("check", argv=sudo_rule.check_argv(), maybe=True,
                               why="sudo's own check of the rule"))


def _refusals(plan: Plan, want: Want, system: System, found: dict) -> None:
    if found["system"] != "Linux" or not found["systemd"]:
        plan.refuse("relay.unsupported", f"the relay runs on Linux with systemd; this is "
                    f"{found['os']}{'' if found['systemd'] else ' without systemd'}",
                    "use a Linux VPS with systemd (docs/relay.md)")
    if not want.web:
        plan.refuse("relay.web_server", found["web_refused"],
                    "`--web-server nginx` or `--web-server caddy` names the one serving 80 "
                    "and 443, `other` any other server; mulebox installs none")
        return
    if want.web == webserver.CADDY and not found["caddyfile"]:
        plan.refuse("relay.web_server", f"Caddy's configuration is not at {paths.CADDYFILE}",
                    "add the site by hand from `mulebox relay plan --print`")
    for owner in found["name_owners"]:
        plan.refuse("relay.name_taken", f"{owner} already serves {want.name}",
                    "give the relay a name of its own (a new subdomain), or take it out of "
                    "that site")
    for item in found["listening"] if want.web != webserver.OTHER else ():
        if item["port"] in ("80", "443") and item["program"] not in ("", want.web):
            plan.refuse("relay.web_server", f"{item['program']} holds port {item['port']}, not "
                        f"{want.web}", "name the web server that serves 80 and 443")
    _dns(plan, want, found)
    before = (found.get("installed") or {}).get("web") or want.web
    if before != want.web and webserver.OTHER in (before, want.web):
        plan.refuse("relay.conflict", f"the relay was installed here with `--web-server {before}`",
                    "`sudo mulebox relay uninstall` first (the homes stay), then install again")
    if want.web == webserver.OTHER and want.cert:
        plan.refuse("usage.invalid", "with `--web-server other` the certificate is that server's own",
                    "leave out `--cert` and `--key`")
        return
    problem = found["certificate"].get("problem")
    if problem:
        plan.refuse("relay.certificate", f"the certificate {problem}", certs.CERT_FIX)


def _dns(plan: Plan, want: Want, found: dict) -> None:
    points = found["dns"]["points"]
    automatic = not want.cert and want.web != webserver.OTHER
    if points == "none":
        message = f"{want.name} has no address in DNS yet"
        if automatic:
            plan.refuse("relay.dns", message + ": no certificate can be fetched for it",
                        f"for the owner: an A record for {want.name} to "
                        f"{', '.join(found['dns']['own']) or 'this VPS'}, then plan again")
        else:
            plan.warnings.append(message)
    elif points == "cdn" and want.cdn != "cloudflare":
        plan.warnings.append(f"{want.name} points at Cloudflare: give `--cdn cloudflare`, or the "
                             "client's address is Cloudflare's")
    elif points in ("elsewhere", "mixed") and automatic:
        plan.refuse("relay.dns", f"{want.name} points at {', '.join(found['dns']['addresses'])},"
                    " not this VPS", "for the owner: point its A record at this VPS")
    if points == "cdn" and automatic and found["certificate"].get("fetch", want.web == "caddy"):
        plan.warnings.append("behind Cloudflare the first certificate is fetched over port 80: "
                             "set the record to DNS only until install is done, or give a "
                             "Cloudflare origin certificate with --cert and --key")


def _certificate(want: Want, found: dict, files: "_Files") -> tuple[str | None, str | None, bool]:
    mode = found["certificate"]["mode"]
    if mode == "given":
        cert, key = certs.given_paths(want.name)
        caddy = want.web == webserver.CADDY
        files.folder(paths.TLS, 0o750 if caddy else 0o700, group="caddy" if caddy else "")
        files.plan.covers.append(f"certificate {want.cert} key {want.key}")
        if found["certificate"].get("unreadable"):  # plan without root: root checks it
            files.copy(cert, want.cert, 0o644)
        else:
            files.write(cert, certs.pem_text(want.cert), 0o644, web=True, hidden=True)
        files.copy(key, want.key, 0o640 if caddy else 0o600, group="caddy" if caddy else "")
        return cert, key, False
    if mode == "caddy":
        return None, None, False
    cert, key = certs.letsencrypt(want.name)
    return cert, key, bool(found["certificate"].get("fetch"))


def _fetch(plan: Plan, files: "_Files", web: webserver.Web, plain: Site, want: Want, unseen: bool) -> None:
    """The first certificate from Let's Encrypt, through port 80. `unseen`: this plan cannot tell whether one is
    there. Its steps are then `maybe`, and the digest covers that it could not, and what they would run and write;
    root's install, whichever it finds, takes that digest beside its own (`Plan.unseen_digest`). A plan that did
    see is held to what it saw."""
    argv = tuple(certs.certbot_argv(want.name, want.email))
    before = len(plan.steps)
    files.folder(paths.ACME, 0o755)
    _site(files, web, plain, None, None)
    _check(plan, web, force=True)
    plan.steps.append(Step("command", argv=argv,
                           undo=("certbot", "delete", "--cert-name", want.name, "--non-interactive"),
                           why="Let's Encrypt's certificate, through port 80"))
    if not unseen:
        return
    plan.covers.append(f"the certificate for {want.name} could not be seen; if there is none: {' '.join(argv)}\n"
                       + web.render(plain, None, None))
    for step in plan.steps[before:]:
        step.maybe = True
        step.why = "; ".join(filter(None, (step.why, "only if root finds no certificate there yet")))


def _site(files: "_Files", web: webserver.Web, site: Site, cert, key, again: bool = False,
          maybe: bool = False) -> None:
    """`again`: a step before this one (`maybe`) writes the file too, so it is written also where it is right now."""
    text = web.render(site, cert, key)
    if not files.write(web.site_file, text, 0o644, web=True) and again:
        files.plan.steps.append(Step("write", web.site_file, text, 0o644, web=True, maybe=maybe,
                                     why="after the certificate is fetched"))
    if web.link:
        files.link(web.link, web.site_file)
    if web.import_into:
        files.line(web.import_into, webserver.CADDY_IMPORT)


def _check(plan: Plan, web: webserver.Web, force: bool = False) -> None:
    """Check and reload, when a step since the last reload changed the web server's files."""
    since = []
    for step in reversed(plan.steps):
        if step.kind == "reload" and not step.maybe:
            break
        since.append(step)
    sure = force or any(s.web and not s.maybe for s in since)
    if sure or any(s.web for s in since):  # a certificate alone: only root sees whether it differs
        plan.steps.append(Step("check", argv=tuple(web.check), why=f"{web.kind}'s own check", maybe=not sure))
        plan.steps.append(Step("reload", argv=tuple(web.reload), maybe=not sure))


def _ipv6(system: System) -> bool:
    return system.layout.at("/proc/net/if_inet6").exists()


class _Files:
    """Adds a step only where the VPS differs from what is wanted; a file at a path of ours
    that mulebox did not write stops the plan."""

    def __init__(self, system: System, plan: Plan) -> None:
        self.system, self.plan = system, plan
        self.ours: list[str] = []

    def folder(self, path: str, mode: int, owner: str = "", group: str = "") -> None:
        here = self.system.layout.at(path)
        if not here.is_dir() or here.stat().st_mode & 0o777 != mode:
            self.plan.steps.append(Step("folder", path, mode=mode, owner=owner, group=group))

    def copy(self, path: str, source: str, mode: int, group: str = "") -> None:
        """A private key: never read for the plan, often readable by root alone. Root copies it
        at install, only if it differs; the step's text is the source file, not its content."""
        self.ours.append(path)
        here = self.system.layout.at(path)
        try:  # root sees both: no step when the key there is already this one
            if (here.is_file() and here.stat().st_mode & 0o777 == mode
                    and here.read_text() == certs.pem_text(source)):
                return
        except OSError:
            pass  # one of them is root's alone: say it may be copied
        self.plan.steps.append(Step("copy", path, source, mode, group=group, web=True, maybe=True,
                                    why="a private key: read by root at install, never shown; "
                                    "written only if it differs"))

    def write(self, path: str, text: str, mode: int, group: str = "", web: bool = False,
              record: bool = False, hidden: bool = False) -> bool:
        """`hidden`: in a folder only root looks into, so root's own plan leaves it out of the digest too:
        the plan shown without root cannot know of it."""
        if not record:
            self.ours.append(path)
        here = self.system.layout.at(path)
        if out_of_sight(here.parent) or (here.exists() and not os.access(here, os.R_OK)):
            self.plan.steps.append(Step("write", path, text, mode, group=group, web=web,
                                        maybe=True, why="not readable without root: written "
                                        "only if it differs"))
            return False
        if here.is_symlink() or (here.exists() and not here.is_file()):
            self.plan.refuse("relay.conflict", f"{path} is not a plain file", _CONFLICT_FIX)
            return False
        if here.is_file():
            now = here.read_text(errors="replace")
            if paths.MARK not in now:
                self.plan.refuse("relay.conflict", f"{path} is there and mulebox did not write "
                                 "it", _CONFLICT_FIX)
                return False
            if now == text and here.stat().st_mode & 0o777 == mode:
                return False
        self.plan.steps.append(Step("write", path, text, mode, group=group, web=web, maybe=hidden))
        return True

    def link(self, path: str, target: str) -> None:
        self.ours.append(path)
        here = self.system.layout.at(path)
        if here.is_symlink() and str(here.readlink()) == target:
            return
        if here.exists() or here.is_symlink():
            self.plan.refuse("relay.conflict", f"{path} is there and is not mulebox's link",
                             _CONFLICT_FIX)
            return
        self.plan.steps.append(Step("link", path, target, web=True))

    def line(self, path: str, line: str) -> None:
        here = self.system.layout.at(path)
        text = here.read_text(errors="replace") if here.is_file() else ""
        if line not in (ln.strip() for ln in text.splitlines()):
            self.plan.steps.append(Step("line", path, line, web=True,
                                        why="Caddy's way to add a site from its own file"))


_CONFLICT_FIX = ("move that file away if it is not needed, or add the relay's site by hand from "
                 "`mulebox relay plan --print`")
