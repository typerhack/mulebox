"""`mulebox setup`'s check of the AppArmor rule a walled build from away needs (design.md,
Compose from away, stage 3; M27.8; the rule: common/apparmor_rule.py).

Only on a node with the gateway's service, as builds from away come only through it, and only
where the kernel restricts unprivileged user namespaces. A node set up by `mulebox remote setup`
since 1.162.0 has it from that script; one set up before gets the one line to run, printed here,
with the rule's text in it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable

from mulebox.common import apparmor_rule
from mulebox.common.gateway_paths import SYSTEM_GATEWAY

Say = Callable[[str], None]
_STATE = (f'[ -x {SYSTEM_GATEWAY} ] && echo gateway=yes; '
          f'echo restricted=$(cat {apparmor_rule.SYSCTL} 2>/dev/null || echo 0); '
          f'[ -r {apparmor_rule.PATH} ] && echo "sha=$(sha256sum < {apparmor_rule.PATH} | '
          f'cut -d" " -f1)"; true')


def check(target: str, say: Say, on_node: Callable[[str, str], str]) -> str:
    """What `target` needs for walled builds, in a word; the line said when it is missing."""
    said = dict(line.split("=", 1) for line in on_node(target, _STATE).splitlines() if "=" in line)
    if said.get("gateway") != "yes":
        return "no gateway"
    if said.get("restricted", "0").strip() != "1":
        return "not needed"
    if said.get("sha") == hashlib.sha256(apparmor_rule.TEXT.encode()).hexdigest():
        return "installed"
    say(f"builds from away need an AppArmor rule on {target}, once, as its kernel restricts "
        "user namespaces (docs/install.md, Builds from away). The owner runs, on "
        f"{target}:\n  {apparmor_rule.sudo_line()}")
    return "needs the line"
