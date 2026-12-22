"""The relay's systemd service and its settings file. The service runs the relay as its own
system user with next to no rights: no new privileges, the system read-only but its own state
folder, no home, its own /tmp, only the address families it needs. It is installed but neither
enabled nor started: the relay is off until it is switched on (docs/design.md, Away mode), and
enabled at boot only while nodes in other places are let in (`mulebox remote nodes on`)."""

from __future__ import annotations

import json

from mulebox.relay import paths


def service() -> str:
    return f"""# mulebox relay: {paths.HEADER}.
# Off unless switched on: `mulebox relay on` starts it, `mulebox relay off` stops it.
[Unit]
Description=mulebox relay for remote access (behind the web server, on the loopback)
After=network-online.target
Wants=network-online.target

[Service]
Type=exec
User={paths.USER}
Group={paths.USER}
ExecStart={paths.BINARY} serve --config {paths.SETTINGS}
Restart=on-failure
RestartSec=5
RuntimeDirectory=mulebox-relay
RuntimeDirectoryMode=0755
StateDirectory=mulebox-relay
StateDirectoryMode=0700
NoNewPrivileges=yes
CapabilityBoundingSet=
AmbientCapabilities=
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
ProtectProc=invisible
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
UMask=0077
LimitNOFILE=4096

[Install]
WantedBy=multi-user.target
"""


def settings(port: int) -> str:
    """relay.json: where it listens and keeps its files; every limit at its default (the
    relay's own config.rs), which the owner may set here."""
    return json.dumps({"comment": f"{paths.HEADER}.", "listen": f"127.0.0.1:{port}",
                       "state": paths.STATE,
                       "status_file": paths.STATUS}, indent=2) + "\n"
