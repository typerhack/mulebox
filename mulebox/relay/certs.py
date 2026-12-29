"""The relay's certificate on the VPS, for the outer HTTPS only (security rests on mulebox's own
mutual TLS inside: docs/design.md, Encryption). One of: files the owner gives (such as a
Cloudflare origin certificate), Caddy's own (Caddy gets and renews it by itself), or for nginx
one from Let's Encrypt through certbot's webroot, which certbot renews and reloads nginx for."""

from __future__ import annotations

import os
import ssl
import time
from pathlib import Path
from typing import Any

from mulebox.relay import paths
from mulebox.relay.system import System, out_of_sight

CERT_FIX = ("check that the name's DNS record points at this VPS and port 80 reaches it (with "
            "Cloudflare, DNS only while the first certificate is fetched); or give a certificate "
            "with `--cert <file> --key <file>`")


# What a plan without root says of certbot's folder: root looks, at install.
UNSEEN = {"mode": "certbot", "fetch": True, "unseen": True, "problem": ""}


def letsencrypt(name: str) -> tuple[str, str]:
    live = f"{paths.LETSENCRYPT}/{name}"
    return f"{live}/fullchain.pem", f"{live}/privkey.pem"


def given_paths(name: str) -> tuple[str, str]:
    return f"{paths.TLS}/{name}.crt", f"{paths.TLS}/{name}.key"


def read(file: str) -> dict[str, Any]:
    """What a PEM certificate says: names, end. Empty when it cannot be read."""
    try:
        decoded = ssl._ssl._test_decode_cert(file)  # noqa: SLF001 - the stdlib's own reader
    except (OSError, ssl.SSLError, ValueError):
        return {}
    names = [v for k, v in decoded.get("subjectAltName", ()) if k == "DNS"]
    ends = ssl.cert_time_to_seconds(decoded["notAfter"]) if "notAfter" in decoded else None
    return {"names": names, "ends": ends}


def root_only(file: str) -> bool:
    """A file only root can read, such as the certificate an earlier install kept in its own
    folder: plan, run without root, cannot tell what it says."""
    try:
        with open(file, "rb"):
            return False
    except PermissionError:
        return True
    except FileNotFoundError:
        return not os.access(os.path.dirname(os.path.abspath(file)), os.X_OK)
    except OSError:
        return False


def covers(names: list[str], name: str) -> bool:
    return name in names or any(n.startswith("*.") and name.split(".", 1)[-1] == n[2:]
                                for n in names)


def state(system: System, name: str, cert_file: str | None, web: str | None) -> dict[str, Any]:
    """Which certificate install will use, and anything wrong with it."""
    if cert_file:
        if root_only(cert_file):  # plan without root: install, as root, reads and checks it
            return {"mode": "given", "file": cert_file, "unreadable": True, "problem": ""}
        found = read(cert_file)
        problem = ("cannot be read as a PEM certificate" if not found else
                   f"does not cover {name} (it names {', '.join(found['names']) or 'nothing'})"
                   if not covers(found["names"], name) else
                   "has expired" if found["ends"] and found["ends"] < time.time() else "")
        return {"mode": "given", "file": cert_file, **found, "problem": problem}
    if web == "other":  # the owner's own web server has its own
        return {"mode": "own", "problem": ""}
    if web == "caddy":
        return {"mode": "caddy", "problem": ""}
    cert = system.layout.at(letsencrypt(name)[0])
    if os.path.exists(cert):  # certbot's folders are root's alone: Path.exists may raise there
        return {"mode": "certbot", "fetch": False, **read(str(cert)), "problem": ""}
    if not system.is_root() and (out_of_sight(cert.parent) or cert.is_symlink()):
        return dict(UNSEEN)
    problem = "" if system.has("certbot") else "certbot is not installed (`sudo apt install certbot`)"
    return {"mode": "certbot", "fetch": True, "problem": problem}


def pem_text(file: str) -> str:
    """A given PEM file's text, with the install mark on top (PEM readers skip such lines)."""
    head = f"# {paths.HEADER}.\n"
    return head + Path(file).read_text().removeprefix(head)


def certbot_argv(name: str, email: str | None) -> list[str]:
    who = ["--email", email] if email else ["--register-unsafely-without-email"]
    return ["certbot", "certonly", "--webroot", "-w", paths.ACME, "-d", name, "--cert-name", name,
            "--non-interactive", "--agree-tos", *who, "--deploy-hook", "systemctl reload nginx"]
