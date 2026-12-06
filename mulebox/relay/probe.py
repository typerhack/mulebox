"""The requests `mulebox relay check` sends to the relay's name from outside, as any client on
the internet would: one through the system's resolver and certificate store, so it sees what a
dev machine sees. Kept apart so the tests give stand-ins."""

from __future__ import annotations

import http.client
import socket
import ssl
import time
from dataclasses import dataclass, field

from mulebox.relay.site import WIRE_PATH

TIMEOUT_S = 10
BAD_TOKEN = "mbh1_" + "0" * 64  # well formed, never issued: the relay refuses it as any wrong one


@dataclass
class Answer:
    status: int                # 0: no answer
    headers: dict[str, str] = field(default_factory=dict)
    error: str = ""


@dataclass
class Cert:
    ok: bool
    error: str = ""
    names: list[str] = field(default_factory=list)
    issuer: str = ""
    days_left: int | None = None


class Probe:
    def resolve(self, name: str) -> list[str]:
        try:
            infos = socket.getaddrinfo(name, 443, proto=socket.IPPROTO_TCP)
        except OSError:
            return []
        return sorted({str(info[4][0]) for info in infos})

    def cert(self, name: str) -> Cert:
        context = ssl.create_default_context()
        try:
            with socket.create_connection((name, 443), timeout=TIMEOUT_S) as raw, \
                    context.wrap_socket(raw, server_hostname=name) as tls:
                found = tls.getpeercert() or {}
        except (OSError, ssl.SSLError) as exc:
            return Cert(False, str(exc))
        names = [v for k, v in found.get("subjectAltName", ()) if k == "DNS"]
        issuer = ", ".join(v for part in found.get("issuer", ()) for k, v in part
                           if k in ("organizationName", "commonName"))
        ends = ssl.cert_time_to_seconds(found["notAfter"]) if "notAfter" in found else None
        days = int((ends - time.time()) // 86400) if ends else None
        return Cert(True, names=names, issuer=issuer, days_left=days)

    def get(self, name: str, path: str = "/", secure: bool = True,
            upgrade: bool = False) -> Answer:
        kind = http.client.HTTPSConnection if secure else http.client.HTTPConnection
        conn = kind(name, timeout=TIMEOUT_S)
        headers = {"User-Agent": "mulebox-relay-check"}
        if upgrade:
            headers.update({"Connection": "Upgrade", "Upgrade": "websocket",
                            "Sec-WebSocket-Version": "13",
                            "Sec-WebSocket-Key": "bXVsZWJveC1jaGVjay0xMg==",
                            "Sec-WebSocket-Protocol": "mulebox-relay-1",
                            "Authorization": f"Bearer {BAD_TOKEN}"})
        try:
            conn.request("GET", path, headers=headers)
            reply = conn.getresponse()
            return Answer(reply.status, {k.lower(): v for k, v in reply.getheaders()})
        except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
            return Answer(0, error=str(exc) or type(exc).__name__)
        finally:
            conn.close()

    def relay(self, name: str) -> Answer:
        """The relay's own address, with an upgrade and a token no home has."""
        return self.get(name, WIRE_PATH, upgrade=True)
