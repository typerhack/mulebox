"""The relay's own error: its code is one of common/error_codes.py's `relay.*`."""

from __future__ import annotations

from mulebox.common.errors import MuleboxError


class RelayError(MuleboxError):
    error_code = "relay.failed"
