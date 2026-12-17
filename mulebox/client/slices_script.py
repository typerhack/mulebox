"""The owner's one sudo step of `mulebox setup <node> --slices` (M16.14): the script that installs
the root service mulebox-slices on a Linux node (docs/design.md, A boost that reaches every part
of a job, Installed once, opt-in), and the line that runs it.

As remote setup's script (remote_setup_script.py), it is written into the node user's
`~/.mulebox/upgrade/`, where a job could change it, so the line copies it into a root-owned file
and checks it there against the SHA-256 this dev machine computed; the script checks the service's
binary and the upgrader against the SHA-256 of the release's signed manifest, checked here too.
Every step looks first and changes only what differs, so the line can run again.

What it installs: the binary in `/usr/local/lib/mulebox-slices/<version>/` behind the link
`/usr/local/sbin/mulebox-slices`, with the upgrader's `state.json` naming that version (later
versions come through the upgrader, forward only); `/etc/mulebox/slices.toml`, the units
`mulebox-slices.service` and `mulebox.slice` (their text from the binary itself), the service
enabled and started; the gateway's upgrader, if it is not there, so later upgrades need no
password.
"""

from __future__ import annotations

import shlex

from mulebox.common.gateway_paths import STAGING, SYSTEM_UPGRADER, UPGRADER, UPGRADER_CONF

NAME = "slices-setup.sh"
PROGRAM = "mulebox-slices"
LIB = "/usr/local/lib/mulebox-slices"
LINK = "/usr/local/sbin/mulebox-slices"
CONFIG = "/etc/mulebox/slices.toml"
UNIT = "/etc/systemd/system/mulebox-slices.service"
SLICE = "/etc/systemd/system/mulebox.slice"
SOCKET = "/run/mulebox-slices/socket"

_BODY = r"""#!/bin/sh
# mulebox slices: the root service that keeps each job in a slice of its own (docs/design.md,
# A boost that reaches every part of a job). Made for {user} by `mulebox setup --slices`; each
# step changes only what differs.
set -eu
U={user}
H={home}
V={version}
STAGED="$H/{staging}"
say() {{ printf 'mulebox: %s\n' "$*"; }}
fail() {{ say "$*" >&2; exit 1; }}
checked() {{  # $1 copied into a file of root's, checked against $2; its path
  t=$(mktemp); cp "$1" "$t"
  if ! echo "$2  $t" | sha256sum -c --quiet >&2; then
    rm -f "$t"; fail "$1 is not the signed release's file: nothing installed"
  fi
  echo "$t"
}}
put() {{  # $1 a new file's text on stdin, put at $2 when it differs; prints "changed" if so
  t=$(mktemp); cat > "$t"; chmod 644 "$t"
  if [ -e "$2" ] && cmp -s "$t" "$2"; then rm -f "$t"; else mv -f "$t" "$2"; echo changed; fi
}}
[ -d /run/systemd/system ] || fail "this machine does not run systemd: slices need it"
[ -e /sys/fs/cgroup/cgroup.controllers ] || fail "this machine has no cgroup v2: slices need it"
UID_=$(id -u "$U"); GID_=$(id -g "$U")
[ "$UID_" != 0 ] || fail "the node's user may not be root"
if [ ! -x {link} ]; then
  t=$(checked "$STAGED/{program}" {program_sha})
  install -d -o root -g root -m 755 {lib} "{lib}/$V"
  install -o root -g root -m 755 "$t" "{lib}/$V/{program}"; rm -f "$t"
  ln -sfn "{lib}/$V/{program}" {link}.new && mv -Tf {link}.new {link}
  printf '{{"current":"%s","previous":null}}' "$V" > {lib}/state.json
  chmod 644 {lib}/state.json
  say "installed {link} $V, checked against the signed release"
fi
install -d -o root -g root -m 755 /etc/mulebox
CHANGED=$({link} config --uid "$UID_" --gid "$GID_" | put - {config} || true)
CHANGED="$CHANGED$({link} systemd-unit | put - {unit})"
if [ ! -e {slice} ]; then
  CHANGED="$CHANGED$({link} slice-unit --weight {weight} | put - {slice})"
fi
systemctl daemon-reload
systemctl enable mulebox-slices >/dev/null 2>&1
if [ -n "$CHANGED" ]; then systemctl restart mulebox-slices; else systemctl start mulebox-slices; fi
if [ ! -x {upgrader} ] || [ ! -r {upgrader_conf} ]; then
  t=$(checked "$STAGED/{upgrader_name}" {upgrader_sha})
  install -o root -g root -m 755 "$t" {upgrader}; rm -f "$t"
  {upgrader} --setup "$U"
  say "installed the upgrader: later versions of the service need no password"
fi
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -S {socket} ] && break; sleep 1; done
[ -S {socket} ] || fail "the service did not start: journalctl -u mulebox-slices says why"
say "mulebox-slices runs; turn slices on with \`mulebox machine slices on <node>\`"
"""


def script(user: str, home: str, version: str, program_sha: str, upgrader_sha: str,
           weight: int) -> str:
    """The script for the node user `user` (home `home`), installing `version`."""
    q = shlex.quote
    return _BODY.format(user=q(user), home=q(home), version=q(version), staging=STAGING,
                        link=LINK, program=PROGRAM, program_sha=q(program_sha), lib=LIB,
                        config=CONFIG, unit=UNIT, slice=SLICE, weight=int(weight),
                        upgrader=SYSTEM_UPGRADER, upgrader_conf=UPGRADER_CONF,
                        upgrader_name=UPGRADER, upgrader_sha=q(upgrader_sha), socket=SOCKET)
