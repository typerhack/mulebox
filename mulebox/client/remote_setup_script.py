"""The owner's one sudo step of `mulebox remote setup` (M27.15): the script that does, on the
coordinator's node, every step of remote access that needs root (docs/install.md, Remote access,
in order, steps 4 to 6), the AppArmor rule a walled build needs where the kernel asks for it
(common/apparmor_rule.py), and the one line that runs it.

The script is written into the node user's `~/.mulebox/upgrade/`, where a job could change it, so
the line copies it into a root-owned file and checks it there against the SHA-256 this dev machine
computed before running it; the script in turn checks the gateway and its upgrader against the
SHA-256 of the release's signed manifest, checked here too (gateway_upgrade.py). Every step looks
first and does only what is missing, so the line can run again. It runs at a terminal: the relay's
home token is typed into `relay set` (never on a command line), and 2FA is set up last with the
QR code and a code from the owner's app.
"""

from __future__ import annotations

import hashlib
import shlex

from mulebox.common import apparmor_rule
from mulebox.client.gateway_upgrade import STAGING, SYSTEM_GATEWAY, SYSTEM_UPGRADER, UPGRADER

NAME = "remote-setup.sh"
STORE = "/var/lib/mulebox-gateway"
ENTRY_DIR = "/var/lib/mulebox-remote"
RULE = "/etc/sudoers.d/mulebox-gateway"
UNIT = "/etc/systemd/system/mulebox-gateway.service"

# What 2FA alone needs, and remote access first: the gateway under a user of its own.
_GATEWAY = r"""#!/bin/sh
# {why}
# Made for {user} by `mulebox {command}`; each step does only what is missing.
set -eu
U={user}
H={home}
STAGED="$H/{staging}"
STORE={store}
GW="runuser -u mulebox-gateway -- {gateway} --store $STORE"
say() {{ printf 'mulebox: %s\n' "$*"; }}
checked() {{  # $1 copied into a file of root's, checked against $2; its path
  t=$(mktemp); cp "$1" "$t"
  if ! echo "$2  $t" | sha256sum -c --quiet >&2; then
    rm -f "$t"; say "$1 is not the signed release's file: nothing installed" >&2; exit 1
  fi
  echo "$t"
}}
if ! id -u mulebox-gateway >/dev/null 2>&1; then
  useradd --system --user-group --home-dir "$STORE" --shell /usr/sbin/nologin mulebox-gateway
  say "made the system user mulebox-gateway"
fi
install -d -o mulebox-gateway -g mulebox-gateway -m 700 "$STORE"
if [ ! -x {gateway} ]; then
  t=$(checked "$STAGED/mulebox-gateway" {gateway_sha})
  install -o root -g root -m 755 "$t" {gateway}; rm -f "$t"
  say "installed {gateway}, checked against the signed release"
fi
t=$(mktemp)
printf '%s ALL=(mulebox-gateway) NOPASSWD: {gateway} --store %s request\n' "$U" "$STORE" > "$t"
chmod 440 "$t"; visudo -cqf "$t"; install -o root -g root -m 440 "$t" {rule}; rm -f "$t"
# One of an older release (put there with the slices service) would stop at a gateway with no service.
if [ ! -r /etc/mulebox/gateway-upgrade.conf ] || ! echo {upgrader_sha}"  {upgrader}" | sha256sum -c --status 2>/dev/null; then
  t=$(checked "$STAGED/{upgrader_name}" {upgrader_sha})
  install -o root -g root -m 755 "$t" {upgrader}; rm -f "$t"
  {upgrader} --setup "$U"
  say "installed the gateway's upgrader: later upgrades need no password"
fi
"""

_RELAY = r"""install -d -o "$U" -g mulebox-gateway -m 2750 {entry_dir}
if [ ! -e "$STORE/relay.json" ]; then
  say "the relay: type the home token \`mulebox relay home add\` gave on the VPS (not shown)"
  $GW relay set --url {relay_url}
fi
if [ "$(cat {sysctl} 2>/dev/null || true)" = 1 ]; then
  t=$(mktemp); printf %s {rule_text} > "$t"
  if ! cmp -s "$t" {profile}; then
    install -o root -g root -m 644 "$t" {profile}; apparmor_parser -r {profile}
    say "installed the AppArmor rule a walled build from away needs ({profile})"
  fi
  rm -f "$t"
fi
{gateway} systemd-unit > {unit}.new && mv -f {unit}.new {unit}
systemctl daemon-reload
systemctl enable --now mulebox-gateway >/dev/null
say "the gateway's service runs; it keeps a line to the relay until remote access is turned off on the dashboard"
say "2FA: scan the QR code with your authenticator app (nothing changes if it is set up)"
$GW init --label "$(hostname)"
say "done: run \`mulebox remote setup\` again on the dev machine"
"""

_TWO_FACTOR = r"""$GW init {on_page}--label "$(hostname)"
"""


def _gateway(command: str, why: str, user: str, home: str, gateway_sha: str,
             upgrader_sha: str) -> str:
    q = shlex.quote
    return _GATEWAY.format(why=why, command=command, user=q(user), home=q(home), staging=STAGING,
                           store=STORE, gateway=SYSTEM_GATEWAY, gateway_sha=q(gateway_sha),
                           rule=RULE, upgrader=SYSTEM_UPGRADER, upgrader_name=UPGRADER,
                           upgrader_sha=q(upgrader_sha))


def two_factor_script(user: str, home: str, gateway_sha: str, upgrader_sha: str,
                      on_page: bool) -> str:
    """The script of `mulebox 2fa setup` (two_factor_setup.py): 2FA alone, with no relay. It ends
    with the QR code, or with a one-time key for the dashboard's page."""
    return _gateway("2fa setup", "mulebox 2FA: the gateway's own user and the owner's secret "
                    "(docs/install.md, Two-factor codes)", user, home, gateway_sha, upgrader_sha
                    ) + _TWO_FACTOR.format(on_page="--on-page " if on_page else "")


def script(user: str, home: str, gateway_sha: str, upgrader_sha: str, relay_url: str) -> str:
    """The script for the node user `user` (home `home`), the relay at `relay_url`."""
    q = shlex.quote
    return _gateway("remote setup", "mulebox remote setup: the steps of remote access that need "
                    "root (docs/install.md, Remote access, in order).", user, home, gateway_sha,
                    upgrader_sha) + _RELAY.format(
        entry_dir=ENTRY_DIR, relay_url=q(relay_url), gateway=SYSTEM_GATEWAY, unit=UNIT,
        sysctl=apparmor_rule.SYSCTL, rule_text=q(apparmor_rule.TEXT), profile=apparmor_rule.PATH)


def owner_line(home: str, body: str, name: str = NAME) -> str:
    """The one line the owner runs at the node's terminal: the script staged as `name`, copied
    into a file of root's, checked against its SHA-256, then run (also slices_script.py's)."""
    staged = shlex.quote(f"{home}/{STAGING}/{name}")
    sha = hashlib.sha256(body.encode()).hexdigest()
    run = (f'set -e; t=$(mktemp); trap \'rm -f "$t"\' EXIT; cp {staged} "$t"; '
           f'echo "{sha}  $t" | sha256sum -c --quiet; sh "$t"')
    return f"sudo sh -c {shlex.quote(run)}"
