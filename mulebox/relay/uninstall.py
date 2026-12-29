"""`mulebox relay uninstall`: takes away exactly what install wrote, as installed.json lists it,
and only files that still carry install's mark: the service (stopped first), the site and its
link or import line, the settings, the program and install's own link for `sudo mulebox`; then the web server is checked and reloaded.
Other sites are not touched. The homes and the certificate stay unless `--purge`, which also takes
the state folder, the system user if install made it, and certbot's certificate. It is a plan,
carried out like install's: a failure puts everything back."""

from __future__ import annotations

from collections.abc import Callable

from mulebox.relay import apply, binary, command_link, docker_plan, inspect, paths, sudo_rule, webserver
from mulebox.relay.errors import RelayError
from mulebox.relay.plan import Plan, Step
from mulebox.relay.system import System, require_root

Say = Callable[[str], None]


def make_plan(system: System, purge: bool = False) -> Plan:
    record = inspect.installed(system)
    if record is None:
        raise RelayError("the relay is not installed here (no installed.json)",
                         error_code="relay.not_installed")
    plan = Plan("uninstall", {"installed": record})
    web = webserver.layout(system, record.get("web") or webserver.NGINX)
    active = system.run(["systemctl", "is-active", paths.SERVICE], changes=False)
    plan.steps.append(Step("command", argv=("systemctl", "disable", "--now", paths.SERVICE),
                           undo=("systemctl", "start", paths.SERVICE)
                           if active.out.strip() == "active" else ()))
    for path in sorted(record.get("files", []), key=lambda p: p != web.link):
        if path.startswith(f"{paths.TLS}/"):
            continue  # the owner's certificate, marked as install's copy: `--purge` alone takes it
        if _ours(system, path, web):
            is_web = path.startswith(("/etc/nginx/", "/etc/caddy/")) or path == paths.CLOUDFLARE
            plan.steps.append(Step("remove", path, web=is_web))
    if record.get("import"):
        here = system.layout.at(record["import"])
        if here.is_file() and webserver.CADDY_IMPORT in here.read_text().splitlines():
            plan.steps.append(Step("unline", record["import"], webserver.CADDY_IMPORT, web=True))
    if command_link.ours(system.layout, record):
        plan.steps.append(Step("remove", paths.COMMAND))
    in_docker = bool(record.get("docker"))
    if not in_docker and binary.found(system):
        plan.steps.append(Step("remove", paths.BINARY))
    plan.steps.append(Step("command", argv=("systemctl", "daemon-reload"),
                           undo=("systemctl", "daemon-reload")))
    if web.check and any(s.web for s in plan.steps):
        plan.steps.append(Step("check", argv=tuple(web.check)))
        plan.steps.append(Step("reload", argv=tuple(web.reload)))
    if in_docker:
        docker_plan.uninstall_steps(plan, system, record, purge)
    if purge:
        for folder in ((paths.ACME, paths.TLS) if in_docker else
                       (paths.STATE, paths.ACME, paths.TLS)):
            if system.layout.at(folder).exists():
                plan.steps.append(Step("purge", folder, why="the homes, and the decoy beside them"
                                       if folder == paths.STATE else ""))
        if record.get("certificate") == "certbot":
            plan.steps.append(Step("later", argv=("certbot", "delete", "--cert-name",
                                                  record["name"], "--non-interactive")))
        if record.get("made_user"):
            plan.steps.append(Step("userdel", paths.USER))
    plan.steps.append(Step("purge", paths.INSTALLED))
    return plan


def uninstall(system: System, say: Say, purge: bool = False) -> Plan:
    require_root(system)
    plan = make_plan(system, purge)
    record = plan.found["installed"]
    web = webserver.layout(system, record.get("web") or webserver.NGINX)
    apply.run(plan, system, say, web_check=tuple(web.check), web_reload=tuple(web.reload))
    for folder in (paths.TLS, paths.ETC):
        here = system.layout.at(folder)
        if here.is_dir() and not any(here.iterdir()):
            here.rmdir()
    if not purge:
        homes = "the volume mulebox-relay" if record.get("docker") else paths.STATE
        say(f"kept {homes} (the homes) and the certificate; `--purge` takes them too")
    return plan


def _ours(system: System, path: str, web: webserver.Web) -> bool:
    """A path install could have written that still carries its mark (or is its link)."""
    allowed = (paths.UNIT, paths.SETTINGS, paths.CLOUDFLARE, sudo_rule.PATH, *web.files())
    if path not in allowed:
        return False
    here = system.layout.at(path)
    if here.is_symlink():
        return path == web.link
    try:
        return paths.MARK in here.read_text(errors="replace")
    except OSError:
        return False
