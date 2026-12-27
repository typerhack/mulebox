"""A job's Docker images pulled down its list of sources (M16.17; design.md, Docker mirrors).

Lines at the start of a job's script, so the time goes into the job's log and a cancel stops it:
each image the job will need and the node lacks is pulled from the first source that has it,
then named as the job asked for it (`docker tag`), the mirror's name taken off again. Docker
then finds every image on the node, so neither `docker compose up` nor a build asks a registry
for it (BuildKit prefers an image the node has for `FROM`). One line in the log says where each
came from. With Docker Hub alone (no mirror) there are no lines at all, as before.

An image no source had fails the job there, naming the sources tried. When Docker Hub did not say
that there is no such image and a source could not be reached, the last line says so, and the job
counts as never started (pull_failure.py). Two jobs pulling the
same image at once each tag it; the second's tag or untag finding the other's done is no error.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterable, Sequence

from mulebox.common import image_sources
from mulebox.common.network_errors import OUT_OF_REACH, REGISTRY_ERE

FUNCTION = "mulebox_image"
_DEFINE = (
    f"{FUNCTION}() {{",
    '  mb_want=$1; shift',
    '  docker image inspect "$mb_want" >/dev/null 2>&1 && return 0',
    '  mb_tried=""; mb_lost=""; mb_gone=""',
    '  for mb_from in "$@"; do',
    '    if [ "$mb_from" = "$mb_want" ]; then mb_src="Docker Hub"; else mb_src=${mb_from%%/*}; fi',
    '    if mb_err=$(docker pull --quiet "$mb_from" 2>&1 >/dev/null); then',
    '      if [ "$mb_from" != "$mb_want" ]; then',
    '        docker tag "$mb_from" "$mb_want" 2>/dev/null'
    ' || docker image inspect "$mb_want" >/dev/null 2>&1 || return 1',
    '        docker image rm "$mb_from" >/dev/null 2>&1 || true',
    '      fi',
    '      echo "mulebox: image $mb_want from $mb_src${mb_tried:+ (not from$mb_tried)}"',
    '      return 0',
    '    fi',
    '    printf "%s\\n" "$mb_err" >&2',
    f'    if printf "%s\\n" "$mb_err" | grep -Eiq {shlex.quote(REGISTRY_ERE)}; then mb_lost=1',
    '    elif [ "$mb_from" = "$mb_want" ]; then mb_gone=1; fi',
    '    mb_tried="$mb_tried $mb_src"',
    '  done',
    '  if [ -n "$mb_lost" ] && [ -z "$mb_gone" ]; then',
    f'    echo "mulebox: image $mb_want could not be fetched: {OUT_OF_REACH} (tried$mb_tried)" >&2',
    '    return 1',
    '  fi',
    '  echo "mulebox: image $mb_want: none of its sources had it (tried$mb_tried);'
    ' \\`mulebox mirrors\\` shows the list" >&2',
    '  return 1',
    "}",
)


def lines(images: Iterable[str], sources: Sequence[str] | None) -> list[str]:
    """Script lines that pull `images` down `sources`; none when the sources change nothing."""
    if not sources:
        return []
    found = []
    for image in dict.fromkeys(i for i in images if i):
        names = image_sources.candidates(image, sources)
        if names != [image]:
            found.append(f"{FUNCTION} {shlex.join([image, *names])}")
    return [*_DEFINE, *found] if found else []
