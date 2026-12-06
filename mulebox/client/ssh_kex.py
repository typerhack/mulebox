"""Which key exchange the dev machine's ssh and the node agree on (design.md, Post-quantum).

OpenSSH has offered a post-quantum hybrid since 9.0 (`sntrup761x25519`) and prefers one since
10.0 (`mlkem768x25519`), but a client's own settings can put a classical one first: macOS's
`/etc/ssh/crypto.conf` lists `ecdh-sha2-nistp256` ahead of them, so a Mac picks it although both
ends could do better (seen 2026-12-06). mulebox never changes the user's ssh settings (the user's
choice): `doctor` opens one connection with `-v`, reads what was agreed, and warns with the fix.

Through a jump host (`ProxyJump`), the jump's own ssh prints its key exchange to the same stderr,
before the node's: the last one printed is the node's, and only a connection that ended well
counts. The line suggested lists only what this ssh knows (`ssh -Q kex`), as an ssh refuses a
`KexAlgorithms` setting naming one it does not (mlkem768x25519 came in OpenSSH 9.9).
"""

from __future__ import annotations

import re
import subprocess

from mulebox.client.doctor import OK, WARN, Finding
from mulebox.common import ssh

POST_QUANTUM = frozenset({
    "mlkem768x25519-sha256", "mlkem768nistp256-sha256", "mlkem1024nistp384-sha384",
    "sntrup761x25519-sha512", "sntrup761x25519-sha512@openssh.com",
})
# In order of preference; sntrup761x25519-sha512@openssh.com is known from OpenSSH 8.5 on.
SUGGESTED = ("mlkem768x25519-sha256", "sntrup761x25519-sha512@openssh.com")
_AGREED = re.compile(rb"kex: algorithm: (\S+)")


def agreed(target: str, connect_timeout_s: int) -> str | None:
    """The key exchange a fresh connection to `target` agrees on, or None if it cannot say."""
    argv = [*ssh.ssh_base_argv(target, connect_timeout_s, options=(
        "-v", "-o", "ControlMaster=no", "-o", "ControlPath=none")), "true"]
    try:
        done = subprocess.run(argv, capture_output=True, stdin=subprocess.DEVNULL,
                              timeout=connect_timeout_s + 10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    found = _AGREED.findall(done.stderr)
    if done.returncode != 0 or not found:
        return None
    return found[-1].decode("ascii", "replace")


def suggestion() -> str | None:
    """The `KexAlgorithms` value to add, from what this ssh knows; None if it knows none."""
    try:
        done = subprocess.run([ssh.SSH_BINARY, "-Q", "kex"], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    known = set(done.stdout.split())
    names = [name for name in SUGGESTED if name in known]
    return "^" + ",".join(names) if names else None


def findings(target: str, connect_timeout_s: int) -> list[Finding]:
    """`ok` for a post-quantum key exchange, `warn` with the fix for a classical one."""
    name = agreed(target, connect_timeout_s)
    if name is None:
        return []
    if name in POST_QUANTUM:
        return [Finding(OK, "ssh", f"post-quantum key exchange with {target} ({name})")]
    line = suggestion()
    fix = (f"add `KexAlgorithms {line}` under `Host {target}` in ~/.ssh/config (on macOS "
           "/etc/ssh/crypto.conf puts a classical one first); if the node's OpenSSH is older "
           "than 9.0, upgrade it" if line else
           "this ssh knows no post-quantum key exchange: upgrade OpenSSH here (8.5 or newer)")
    return [Finding(WARN, "ssh", (
        f"ssh to {target} agrees on {name}, a classical key exchange: traffic recorded now "
        f"could be opened by a quantum computer later. For the owner: {fix}."))]
