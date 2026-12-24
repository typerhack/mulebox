"""A step's `if:` as its runner's diary evaluates it (M34.8): `Evaluating: <as written>`, then
`Expanded: <the same with the values it had>`, then `Result:`. `written` is kept for the
coordinator; the values are read here only for whose yes alone skipped the step
(common/ci_condition.py) and go nowhere.

A value is anyone's text (a branch's name, a step's output), so it must never pass for a line of
the diary. On one line it cannot: the patterns hold to the line's own start, and `feed` takes such
a line before anything else reads it. Over several lines, those after the first have no start of
their own, or one the value forged; a value is in single quotes with a quote in it doubled, so
the message goes on exactly while its quotes are odd in number, and `feed` takes every line until
they are even. The runner writes a message whole, so no other part's line falls inside.

A condition written over several lines is left out, as its first line could be taken for all of
it. Other parts of the runner do write between these messages.
"""

from __future__ import annotations

import re

from mulebox.common.ci_condition import skipped_on

_START = r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\dZ [A-Z]+ +StepsRunner\] "
_EVALUATING = re.compile(_START + r"Evaluating: (.*)$")
_EXPANDED = re.compile(_START + r"Expanded: (.*)$")
_LINE = re.compile(r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\dZ ")


class Evaluated:
    def __init__(self) -> None:
        self.written: str | None = None
        self._expanded: str | None = None
        self._quoted = False  # inside a value or a text that goes on over the next line
        self._just_written = False  # the line before was `Evaluating:`

    def clear(self) -> None:
        """A new step: nothing evaluated yet."""
        self.written = self._expanded = None

    def feed(self, line: str) -> bool:
        """Whether `line` was a condition's, and so nothing else's."""
        if self._quoted:
            self._quoted ^= bool(line.count("'") % 2)
            return True
        just_written, self._just_written = self._just_written, False
        if found := _EVALUATING.match(line):
            self.written, self._expanded, self._just_written = found[1], None, True
        elif found := _EXPANDED.match(line):
            self._expanded = found[1]
        elif just_written and not _LINE.match(line):
            self.written = None  # it goes on: not known whole
            return True
        else:
            return False
        if line.count("'") % 2:
            self._quoted = True
            if self._just_written:
                self.written, self._just_written = None, False
            self._expanded = None
        return True

    def skipped_on(self) -> str:
        """The `id:` of the step whose yes alone made it false; "" when that is not shown, which
        tells the coordinator not to go by the text."""
        if self.written is None or self._expanded is None:
            return ""
        return skipped_on(self.written, self._expanded) or ""
