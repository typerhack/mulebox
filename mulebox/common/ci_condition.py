"""A GitHub step's `if:` read for one question: did the node's answer, and nothing else, skip the
step (M34.8; docs/design.md, Why a CI step was skipped)?

Terms joined by `&&` (no `||` anywhere), each in brackets or not. Exactly one is the answer's:
`steps.<id>.outputs.passed != 'true'` or `== 'false'` (either side).
`!steps.<id>.outputs.passed` is not one: the output is the text "true" or "false", both of which
are true.

- `skipped_on(written, expanded)` is the full proof, for the node (runners/live_log.py): the
  runner's diary gives each condition as written and then `Expanded:`, the same with the values it
  used. The step was skipped on the answer when the answer's term had `'true'` and was false, and
  every other term, whatever it asks, had its values and was true. The runner stops at the first
  false term and leaves what follows as an expression (`steps['x']['outputs']['y']`), so a term
  it never read is unknown, and proves nothing.
- `skips_on(written)` is what the text alone proves, for a report without that (an older node):
  every other term must be `success()`, `!cancelled()`, `!failure()` or `always()`.

The condition must also have been true on a no: no other term may read the answer, or anything
else of the step that gave it (`steps.ask.outputs.passed == 'true' && ...!= 'true'` is false either
way), nor read `steps` in a way that is not plainly another step's.

A value is text in single quotes, a quote in it doubled, so it can never pass for a term. The
runner writes `***` over a secret, so a value holding that is unknown. A condition longer or deeper
than GitHub itself takes (MAX_LENGTH, MAX_DEPTH) is refused before it is read, and reading one
takes time in proportion to its length: a worker does it as it follows a job.
"""

from __future__ import annotations

import re

MAX_LENGTH, MAX_DEPTH = 21_000, 50  # GitHub's own limits for an expression
_CALM = {"success()", "!cancelled()", "!failure()", "always()"}
_ID = r"([A-Za-z_][A-Za-z0-9_-]*)"
_OUT = rf"steps\.{_ID}\.outputs\.passed"
_ANSWER = [re.compile(rf"^{_OUT}\s*!=\s*'true'$", re.I), re.compile(rf"^'true'\s*!=\s*{_OUT}$", re.I),
           re.compile(rf"^{_OUT}\s*==\s*'false'$", re.I), re.compile(rf"^'false'\s*==\s*{_OUT}$", re.I)]
_YES = [re.compile(r"^'true'\s*!=\s*'true'$", re.I), re.compile(r"^'(true'\s*==\s*'false|false'\s*==\s*'true)'$", re.I)]
_OTHER = re.compile(rf"steps\.{_ID}\.(?:outputs\.[A-Za-z_][A-Za-z0-9_-]*|outcome|conclusion)(?![\w.\[-])", re.I)
_COMPARED = re.compile(r"^'((?:[^']|'')*)'\s*(==|!=)\s*'((?:[^']|'')*)'$")


def _blank(text: str) -> str | None:
    """`text` with what is inside quotes blanked, so brackets and `&&` there do not count; None
    when a quote is left open. A doubled quote closes and opens again, which comes to the same."""
    parts = text.split("'")
    if len(parts) % 2 == 0:
        return None
    return " ".join(part if n % 2 == 0 else " " * len(part) for n, part in enumerate(parts))


def _pairs(plain: str) -> dict[int, int] | None:
    """Each opening bracket's place to its closing one's; None when unbalanced or too deep."""
    pairs: dict[int, int] = {}
    opened: list[int] = []
    for index, char in enumerate(plain):
        if char == "(":
            opened.append(index)
            if len(opened) > MAX_DEPTH:
                return None
        elif char == ")":
            if not opened:
                return None
            pairs[opened.pop()] = index
    return None if opened else pairs


def _terms(text: str) -> list[str]:
    """The `&&` terms of `text` at the top level, without the brackets around each; none when it
    holds `||`, is not well formed, or is longer or deeper than GitHub takes."""
    plain = _blank(text) if len(text) <= MAX_LENGTH else None
    pairs = _pairs(plain) if plain is not None and "||" not in plain else None
    if pairs is None:
        return []

    def inner(start: int, end: int) -> tuple[int, int]:
        while True:
            while start < end and text[start].isspace():
                start += 1
            while end > start and text[end - 1].isspace():
                end -= 1
            if pairs.get(start) != end - 1:
                return start, end
            start, end = start + 1, end - 1

    start, end = inner(0, len(text))
    ranges, index = [], start
    while index < end:
        if plain[index] == "(":
            index = pairs[index]
        elif plain.startswith("&&", index):
            ranges.append((start, index))
            index = start = index + 2
            continue
        index += 1
    return [text[a:b] for a, b in (inner(*span) for span in (*ranges, (start, end)))]


def _reads(term: str, step: str) -> bool:
    """Whether `term` may read something of `step`: it names it, or reads `steps` in a way that is
    not plainly another step's."""
    plain = _blank(term) or ""
    for found in re.finditer(r"\bsteps\b", plain, re.I):
        other = _OTHER.match(plain, found.start())
        if other is None or other[1].lower() == step.lower():
            return True
    return False


def _answer(terms: list[str]) -> tuple[int, str] | None:
    """The place and the `id:` of the one term that reads the node's answer."""
    found = [(place, match[1]) for place, term in enumerate(terms)
             for shape in _ANSWER if (match := shape.match(term))]
    if len(found) != 1:
        return None
    here, step = found[0]
    return None if any(_reads(term, step) for n, term in enumerate(terms) if n != here) else found[0]


def skips_on(written: str | None) -> str | None:
    """The `id:` of the step whose yes this condition skips on, when its text alone proves it."""
    terms = _terms(written or "")
    answer = _answer(terms)
    if answer is None:
        return None
    others = (" ".join(term.split()).lower() for place, term in enumerate(terms) if place != answer[0])
    return answer[1] if all(term in _CALM for term in others) else None


def _held(term: str) -> bool:
    """Whether an expanded term is surely true: `true`, `!false`, or two texts compared, as GitHub
    compares them, without regard to case."""
    if term.lower() in ("true", "!false"):
        return True
    compared = _COMPARED.match(term)
    if compared is None or "***" in term or not term.isascii():
        return False
    return (compared[1].lower() == compared[3].lower()) == (compared[2] == "==")


def skipped_on(written: str, expanded: str) -> str | None:
    """The `id:` of the step whose yes alone made this condition false, by the values the runner
    used; None when that is not certain."""
    terms, values = _terms(written), _terms(expanded)
    answer = _answer(terms)
    if answer is None or len(terms) != len(values):
        return None
    if not any(shape.match(values[answer[0]]) for shape in _YES):
        return None
    return answer[1] if all(_held(v) for place, v in enumerate(values) if place != answer[0]) else None
