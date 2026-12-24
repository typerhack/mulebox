"""The owner's 2FA code for an action a dev machine's key may not take alone (M16.13, a third
boost in a row of one project's jobs; design.md, Who may boost).

The code is checked by the gateway, which alone holds the 2FA secret (design.md, 2FA, asked
once): its `confirm` request, run the way `mulebox remote-gateway` runs every request
(gateway_admin.py), takes the code once, counts a wrong one under `home` with pairing's, and
records what it was for in its audit log. The coordinator never sees the secret.

Codes are taken only from the gateway's own store, under its system user. The store for trying
remote access out (`~/.mulebox/gateway`) is under the node's user, whom every job runs as: a job
could read its secret and make codes, so there a code proves nothing and is refused.
"""

from __future__ import annotations

from collections.abc import Callable

from mulebox.common.errors import MuleboxError
from mulebox.coordinator import gateway_admin
from mulebox.coordinator.errors import BadRequest

Runner = Callable[[gateway_admin.Gateway, dict], tuple[int, dict]]
_SETUP = ("`mulebox 2fa setup` on a dev machine turns 2FA on, no relay needed "
          "(docs/install.md, Two-factor codes)")


def confirm(code: str, what: str, by: str, *, asker: str = "",
            gateway: gateway_admin.Gateway | None = None,
            run: Runner | None = None) -> None:
    """Take `code` as the owner's word for `what`, or raise BadRequest with the reason's code.
    `asker` names whose wrong codes these are (a dev machine's key), each counted and locked
    out on its own by the gateway."""
    try:
        gateway = gateway or gateway_admin.locate()
    except MuleboxError as exc:
        raise BadRequest(f"{what} needs a 2FA code, and this node cannot check one: {exc}",
                         error_code="remote.two_factor_unset",
                         fix=f"for the owner: {_SETUP}; until then the owner does it") from None
    if not gateway.protected:
        raise BadRequest(f"{what} needs a 2FA code, and this node's 2FA is in the store for "
                         "trying remote access out, which jobs can read",
                         error_code="remote.two_factor_unset",
                         fix=f"for the owner: {_SETUP}; until then the owner does it")
    try:
        ask = {"command": "confirm", "by": by, "what": what, "asker": asker, "code": code}
        _, reply = (run or gateway_admin.run)(gateway, ask)
    except MuleboxError as exc:
        raise BadRequest(f"the gateway could not check the code: {exc}",
                         error_code=exc.error_code) from None
    if reply.get("ok"):
        return
    error = str(reply.get("error") or "remote.internal")
    message = str(reply.get("message") or "the gateway refused the code")
    if error == "remote.request_invalid" and "unknown command" in message:
        raise BadRequest("the node's mulebox-gateway is older than its mulebox and checks no "
                         "code for this", error_code="node.too_old")
    raise BadRequest(message, error_code=error)
