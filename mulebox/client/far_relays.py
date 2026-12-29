"""The relays of a node in another place, put there from home (design.md, Several relays): the node hears of a
change by itself while a relay it uses lets it in (worker/relays_keeper.py). When its only relay is gone, or
was moved, nothing reaches it any more but the owner's ssh, so `mulebox remote add-node` gives it what the gateway
says it uses."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from mulebox.client import remote_pair, setup_worker
from mulebox.client.remote_pair import Say
from mulebox.common import relay_files
from mulebox.common.config import ClientConfig

FAR = ".mulebox/far"
_FILES = (relay_files.RELAY, relay_files.RELAYS)
_READ = ('cd "$HOME/' + FAR + '" && for f in ' + " ".join(_FILES)
         + '; do tr -d "\\n" 2>/dev/null < "$f" || printf "{}"; echo; done')
_KEEP = ('set -e; umask 077; cd "$HOME/' + FAR + '"; rm -rf new; mkdir new; tar xf - -C new; '
         'for f in ' + " ".join(reversed(_FILES)) + '; do if [ -e "new/$f" ]; then mv -f "new/$f" "$f"; '
         'else rm -f "$f"; fi; done; rmdir new')


def give(config: ClientConfig, target: str, name: str, fingerprint: str, say: Say) -> bool:
    """Whether the node got other relays than it had. Nothing from a gateway that knows one relay."""
    if relay_files.FEATURE not in (remote_pair.ask(config, {"command": "away_status"}).get("features") or []):
        return False
    with tempfile.TemporaryDirectory(prefix="mulebox-relays-") as made:
        folder = Path(made)
        for file, text in zip(_FILES, setup_worker.run_there(target, _READ).splitlines(), strict=False):
            if text.strip() not in ("", "{}"):
                relay_files.private_file.write(folder / file, text + "\n")
        before = _kept(folder)
        told: dict[str, Any] = remote_pair.ask(config, {"command": "relays", "fingerprint": fingerprint,
                                                         "have": relay_files.hashes(folder)})
        if not told.get("relays"):
            raise remote_pair.error(f"{name} uses no relay now: the node's dashboard, Remote access, Who uses "
                                    "which, gives it one", "remote.no_relay")
        relay_files.keep(folder, told["relays"])
        after = _kept(folder)
        if after == before:
            return False
        from mulebox.client.far_node import tar_of

        setup_worker.run_there(target, _KEEP, tar_of(after))
        say(f"{name} reaches home through {' or '.join(r['name'] for r in relay_files.held(folder))}")
    return True


def _kept(folder: Path) -> dict[str, str]:
    found = {f: (folder / f).read_text(encoding="utf-8") for f in _FILES if (folder / f).exists()}
    return {f: json.dumps(json.loads(text)) + "\n" for f, text in found.items()}
