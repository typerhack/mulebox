"""Terminal codes in a job's output (colours, cursor moves, window titles), taken out where a line
is shown or read as text. The log itself keeps them."""

from __future__ import annotations

import re

_CODES = re.compile(r"\x1b(\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(\x07|\x1b\\)|[@-Z\\^_])")


def strip_codes(text: str) -> str:
    return _CODES.sub("", text)
