# The dashboard's password, 2FA, off and on, and the icon

## The dashboard's password

- It is the user's: never ask for it, choose it or type it.
- They want one, or the page is open to a network they do not trust: `mulebox dashboard password
  --ask "<why>"` puts the ask on the dashboard and prints a link to the form, where they type it
  with their code. Ask once.
- `mulebox dashboard password --asked`: what came of it.

## Two-factor codes

- They need no relay. When something needs a code and 2FA is off (`mulebox 2fa status --json`, or
  `remote.two_factor_unset`), tell the user what wants it and offer both ways, which they run at
  their own terminal:
  - `mulebox 2fa setup` shows the QR code there;
  - `mulebox 2fa setup --on-page` ends in the dashboard's Settings, 2FA.
- Run by you, it changes nothing and gives the one sudo line for them.
- Never ask for the QR code, its secret or the one-time key.

## mulebox off and on

- `mulebox status`, with no job, is yours to run: whether mulebox is on here and on the node, and what runs.
- `mulebox off [<node>] --reason "<why>"` and `mulebox on [<node>]`: only when the user asks for that very
  thing, never to fix or free something. A node lets its running jobs end first; `--now` interrupts them, so
  name that before you use it.
- `dev.off`: ask the user, or run the project's own checks directly. `node.off`: only the user turns it on.

## The icon in the desktop's bar

- `mulebox tray on` shows the queue's state in the menu bar or tray of the machine it runs on.
  It needs no password and no sudo: run it yourself when the user asks for the icon.
- Offer it once, in a sentence, when you set mulebox up on their dev machine.
- Then run `mulebox tray status` and tell them what it says: on a GNOME with no tray it names the
  extension only they can turn on.
- `mulebox tray off`, or "Turn the icon off" under More in its menu, takes it away and stops it until the
  next `on`; `uninstall` removes it.
- `mulebox tray notify on` (Linux): notifications of failed jobs, only if they want them.
- `mulebox tray count on|off`: a small number beside the icon, how many jobs run when more than one
  does, on every machine's icon at once. Off by default; change it only when the user asks. At home only.
- A Linux node with a desktop gets the icon from `mulebox setup` by itself: tell the user so, with
  how to take it away, as setup prints it.
