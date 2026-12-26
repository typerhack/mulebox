"""`--web-server other`: the VPS's 80 and 443 are served by something mulebox writes no site for
(Traefik, HAProxy, a hosting panel, a tunnel). mulebox installs the relay alone, on the loopback, and
says what that server must pass on, to be put in by its owner; `mulebox relay check` then finds
whether it does. It never reads or changes that server's configuration."""

from __future__ import annotations

from mulebox.relay.site import CDN_HEADER, DIAL_TIMEOUT_S, IDLE_TIMEOUT_S, Site, WIRE_PATH


def rules(site: Site, cdn: bool) -> str:
    """What the owner's own web server must do for the relay, in the order it matters."""
    peer = (f"the address in {CDN_HEADER}, only on connections from Cloudflare's own ranges "
            "(https://www.cloudflare.com/ips/)" if cdn else "the address that connected to it")
    return "\n".join([
        f"For your web server, for {site.name}, which must serve nothing else:",
        f"1. HTTPS on port 443 with a certificate valid for {site.name}.",
        f"2. Pass exactly the path {WIRE_PATH} to http://{site.upstream}, over HTTP/1.1.",
        "3. Pass the WebSocket upgrade on: the headers `Upgrade` and `Connection: upgrade`, and `Host`.",
        f"4. Set the header `X-Real-IP` to {peer}, replacing any the client sent.",
        "5. Answer 404 to every other path, and to that one when the relay does not answer (it is off "
        "most of the time).",
        f"6. No buffering of that path; give up connecting after {DIAL_TIMEOUT_S} s, and close a quiet "
        f"connection only after {IDLE_TIMEOUT_S} s or more.",
        "7. Ask no sign-in of its own there: the relay's own tokens and mulebox's certificates do that.",
        f"The relay listens on this machine's loopback alone ({site.upstream}). A web server in a "
        "container reaches it only on the host's network (`network_mode: host`)."]) + "\n"
