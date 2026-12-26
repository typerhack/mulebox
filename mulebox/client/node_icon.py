"""`mulebox setup`'s step for the icon in a Linux node's own desktop (M31.7): put there by itself where
somebody is logged in to a desktop, and brought along with every upgrade. The owner takes it away
with the icon's own menu or `mulebox tray uninstall` on the node, and setup never brings back one
that was removed (`refused`). A node with no desktop is left alone."""

from __future__ import annotations

from mulebox.client import setup_rust
from mulebox.client.setup_rust import BIN, Say
from mulebox.client.tray_desktop import NOT_WANTED

PROGRAM = "mulebox-tray"
INSTALLED, REFUSED, NO_DESKTOP, WANTED = "installed", "refused", "none", "new"
_LOOK = (f'if test -f "$HOME/.config/systemd/user/{PROGRAM}.service"; then echo {INSTALLED}; '
         f'elif test -e "$HOME/{NOT_WANTED}"; then echo {REFUSED}; '
         "elif test \"$(uname -s)\" = Linux && systemctl --user show-environment 2>/dev/null "
         f"| grep -q '^XDG_CURRENT_DESKTOP=.'; then echo {WANTED}; else echo {NO_DESKTOP}; fi")


def bring(target: str, say: Say, version: str, **ways) -> list[str]:
    found = setup_rust.on_node(target, _LOOK)
    if found not in (INSTALLED, WANTED):
        return []
    done = setup_rust.for_node(target, say, version, (PROGRAM,), **ways)
    if not done:
        if found == INSTALLED:  # no program of this version to bring (not released, or there already):
            setup_rust.on_node(target, f"systemctl --user try-restart {PROGRAM}.service")  # its rows come from mulebox
        return []
    mulebox = f'"$HOME/{BIN}/mulebox"'
    if found == WANTED:
        setup_rust.on_node(target, f"{mulebox} tray install")
        say(f"mulebox's icon is in the desktop's bar of {target}, and starts at login. To take it "
            f"away: \"Turn the icon off\" in its menu, or `mulebox tray uninstall` on {target} "
            "(docs/desktop-bar-linux.md)")
        return done
    # `refresh` sees the new program in place and may leave the old one running, also where the owner
    # had put the new one there before this setup.
    setup_rust.on_node(target, f"{mulebox} tray refresh && systemctl --user try-restart {PROGRAM}.service")
    return done
