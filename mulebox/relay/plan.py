"""A plan: what `mulebox relay plan` found on the VPS, every change install (or uninstall) would
make, in order, with the full text of every file, and what stops it. install computes the plan
again and does exactly that; `--expect <digest>` makes it refuse when the plan is no longer the
one shown (design.md, The relay, Installing it)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

from mulebox.relay.errors import RelayError

WEB_KINDS = ("write", "link", "line", "remove", "unline")


@dataclass
class Step:
    kind: str          # folder user program write copy decoy link line command check reload remove unline
    path: str = ""     # and, run only once all else passed: purge userdel later
    text: str = ""     # a file's whole text; a line; where a program comes from
    mode: int = 0
    owner: str = ""    # a folder's or file's owning user and group ("": root)
    group: str = ""
    argv: tuple[str, ...] = ()
    undo: tuple[str, ...] = ()
    web: bool = False  # part of the web server's configuration
    why: str = ""
    maybe: bool = False  # could not be read without root: install writes it only if it differs

    def public(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v not in ("", 0, (), False)
                or k == "kind"}

    def say(self) -> str:
        who = self.owner or self.group
        mode = f" (mode {self.mode:o}{', ' + who if who else ''})" if self.mode else ""
        head = {"folder": f"make folder {self.path}{mode}",
                "user": f"make the system user {self.path}",
                "program": f"install {self.path}: {self.text}",
                "write": f"write {self.path}{mode}",
                "copy": f"copy {self.text} to {self.path}{mode}",
                "decoy": f"write {self.path}{mode}",
                "link": f"link {self.path} -> {self.text}",
                "line": f"add the line `{self.text}` to {self.path}",
                "remove": f"remove {self.path}",
                "unline": f"take the line `{self.text}` out of {self.path}",
                "purge": f"remove {self.path} and all in it",
                "userdel": f"remove the system user {self.path}",
                }.get(self.kind, " ".join(self.argv))
        if self.why:
            head += f"   # {self.why}"
        if self.kind == "write":
            head += "\n" + "\n".join(f"    | {ln}" for ln in self.text.rstrip("\n").splitlines())
        return head


@dataclass
class Plan:
    action: str                      # install or uninstall
    found: dict[str, Any]
    steps: list[Step] = field(default_factory=list)
    refusals: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    owner_does: str = ""             # what mulebox leaves to the owner (other.py)
    # What a `maybe` step would put there, as the digest leaves the step itself out: the sudo rule's
    # text, the certificate's name. The same with root and without, whatever is there now.
    covers: list[str] = field(default_factory=list)
    # The digest of this plan had it been made without a look into certbot's folder, which such a plan says itself
    # (plan_install.py, `_fetch`); install takes it beside its own.
    unseen_digest: str = ""

    def is_what_was_read(self, digest: str) -> bool:
        return digest in (self.digest, self.unseen_digest or self.digest)

    def refuse(self, code: str, message: str, fix: str = "") -> None:
        self.refusals.append({"code": code, "message": message, "fix": fix})

    @property
    def digest(self) -> str:
        steps = [s.public() for s in self.steps if not s.maybe]
        body = json.dumps([steps, self.covers] if self.covers else steps, sort_keys=True).encode()
        return hashlib.sha256(body).hexdigest()[:16]

    def public(self) -> dict[str, Any]:
        return {"action": self.action, "found": self.found, "digest": self.digest,
                "steps": [s.public() for s in self.steps], "refusals": self.refusals,
                "warnings": self.warnings, "needs_root": bool(self.steps),
                **({"owner_does": self.owner_does} if self.owner_does else {}),
                "nothing_to_do": not self.steps and not self.refusals}

    def text(self) -> str:
        lines = [f"{i + 1}. {s.say()}" for i, s in enumerate(self.steps)]
        return "\n".join(lines) if lines else "nothing to change"

    def stop(self) -> None:
        """Raises the first refusal, naming the rest."""
        if not self.refusals:
            return
        first = self.refusals[0]
        more = "".join(f"\n  also [{r['code']}] {r['message']}" for r in self.refusals[1:])
        raise RelayError(first["message"] + more, error_code=first["code"],
                         fix=first["fix"] or None)


def describe(found: dict[str, Any]) -> str:
    """What plan found, for a person to read."""
    if "system" not in found:
        return f"installed: {json.dumps(found.get('installed'))}"
    servers = ", ".join(f"{k} {_seen(v)}" for k, v in found["web_servers"].items())
    dns = found["dns"]
    lines = [f"VPS: {found['os']} on {found['arch']}{'' if found['systemd'] else ', no systemd'}",
             f"web servers: {servers}; using {found['web'] or 'none'}",
             f"DNS: {', '.join(dns['addresses']) or 'no address'} ({dns['points']}); "
             f"this VPS: {', '.join(dns['own']) or 'unknown'}",
             f"certificate: {found['certificate']['mode']}",
             "listening: " + (", ".join(f"{x['address']} {x['program']}".strip()
                                         for x in found["listening"]) or "nothing seen"),
             f"installed before: {'yes' if found['installed'] else 'no'}"]
    return "\n".join(lines)


def _seen(server: dict[str, bool]) -> str:
    return "running" if server["active"] else "installed" if server["installed"] else "absent"
