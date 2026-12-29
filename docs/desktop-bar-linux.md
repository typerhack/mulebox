# mulebox in a Linux desktop's bar

An icon in your desktop's tray that shows the queue's state without the dashboard, on the dev
machine or [on a node with a desktop](#on-a-nodes-own-desktop). It is off until you ask for it, opens no port, and changes nothing on the node.

```bash
mulebox tray on                   # put it in the bar, now and at each login
mulebox tray off                  # take it away: nothing of it runs until you turn it on again
mulebox tray status               # is it there, hidden, or waiting for a tray?
mulebox tray hide --until-login   # only until you log in again
mulebox tray autostart off        # keep it now, but do not start it at login
mulebox tray notify on            # a notification for each failed job or agent's question
mulebox tray count on             # how many jobs run beside every machine's icon, when more than one
mulebox tray uninstall            # remove it with every file of it
```

The icon is the logo picked in the dashboard's settings, in your desktop's own colour, and says
what it knows by its shape:

![The looks, and the number of running jobs turned on, on a dark and a light bar](images/bar-states.png)

| Icon | State |
| --- | --- |
| the logo, faint | idle: nothing is running or waiting |
| the logo | running: anything is running or waiting |
| the logo with an arrow up, filling from below | a node is being upgraded |
| the logo with a small `>` at the lower left | connected through the relay |
| the logo with a dot | needs you: an agent's request, or a pause that leaves other nodes at work |
| the logo with two bars | paused: no node is left that starts a job |
| the faint logo with the sign of a power switch | mulebox is off there; the menu has the command that turns it on |
| the faint logo, struck through | no connection to the node; the menu says since when and why |

`mulebox tray count on` puts the number of running jobs beside the icon when more than one runs. KDE
Plasma draws no text beside an icon: there it is in the tooltip and the menu.

On GNOME the click opens mulebox's own panel, after you logged out and in once; elsewhere, and until
then, the desktop's plain menu with the same rows:

![The panel on GNOME: running jobs, the waiting list, History, the list to cancel from, what needs you; dark and light](images/bar-panel.png)

The panel is a small extension of GNOME that `mulebox tray install` puts in your home. Turn it off in GNOME's
Extensions app and the plain menu is back; mulebox does not turn it on again. A GNOME it is not made for yet has the
plain menu too, and `mulebox tray status` says so.

A click opens the menu, described in [mulebox in your desktop's bar](desktop-bar.md#the-icon-and-its-menu).
A click that did not work is said at the top of it. "More", then "Turn the icon off", does what `mulebox
tray off` does.

![The plain menu with History open, and with the list to cancel from](images/bar-cancel.png)

## Notifications

Off until `mulebox tray notify on`; `mulebox tray notify off` turns them off again. You get one for
each failed job sent from this dev machine and one for each question an agent asks you, never twice,
and none for what waited before you turned them on or what you already saw in the menu. A click opens
the job's page and marks it seen. More than three at once are said as one. Away from home the click opens
the page from this machine itself, [through the relay](away.md#the-dashboard-from-away). The icon has to be in the bar: with no tray, or with
the icon hidden, nothing is asked and nothing is told. What came of "Cancel a job" is always told, on or
off, as it answers your click. On a Mac there are none yet.

## On a node's own desktop

`mulebox setup` puts the icon in a node's bar by itself when somebody is logged in to a desktop there, and
says so. Take it away with "Turn the icon off" in its menu, under "More", or `mulebox tray uninstall` on the node: setup then
leaves it out for good (`~/.config/mulebox/no-tray`), until `mulebox tray install` there. It needs no ssh and no
client.toml.

- On the machine that keeps the queue it asks the queue directly, and does everything it does on a dev
  machine: open the dashboard, cancel a job, pause and resume.
- On another node it asks that machine with the node's own key. It shows the queue; cancelling and pausing stay with a
  dev machine, as a node's key may not.
- A node in another place, reached through the relay, cannot have it: it may read only its own jobs.
- Notifications count failures of jobs sent from the machine the icon is on. A node
  sends none, so there you see agents' questions and pauses, and other machines' jobs only as running.

`mulebox setup` from your dev machine brings the node's icon along with an upgrade.

## What each desktop needs

The program speaks one protocol, StatusNotifierItem (also called AppIndicator). What was tried is
marked; the rest is what those desktops document, and nobody has looked yet.

| Desktop | What it needs | Tried |
| --- | --- | --- |
| Xfce | the panel's item "Status Tray Plugin", there by default | Xfce's panel 4.20 on Debian 13, light and dark: the four icons, the menu on a left click, a panel that stops and comes back |
| mulebox's panel on GNOME | log out and in once after `mulebox tray install` | GNOME 46 of Ubuntu 24.04 in a container, light and dark: clicks, keys, a job that ends meanwhile, the plain menu back when it is off or fails; GNOME 50 of Ubuntu 26.04: seen to open, no click tried. Not GNOME 47 to 49 |
| KDE Plasma | nothing | not tried |
| Cinnamon | nothing | not tried |
| GNOME as Ubuntu ships it | nothing: its extension is on | GNOME 46 of Ubuntu 24.04 in a container with a made-up queue, light and dark: the five logos, the number, the menu, a notification; not yet a real login |
| GNOME elsewhere | log out and in once, for mulebox's own panel; before that, or without it, the extension "AppIndicator and KStatusNotifierItem Support" | not tried |

With no tray the program waits, asks your node nothing, and shows the icon once there is one:
nothing has to be started again. `mulebox tray status` and `mulebox doctor` say when it waits.

Waybar (Hyprland, Sway) needs no icon: `mulebox status --bar --waybar --follow` is a text module.

## What it needs and what it leaves

- A processor of the kind mulebox's programs are built for (x86-64 or ARM64).
- systemd's user services, which start and stop it. A login without them is told so, and nothing
  is installed.
- Files only in your own home: `~/.mulebox/bin/mulebox-tray`, `~/.mulebox/tray/`,
  `~/.config/systemd/user/mulebox-tray.service` and, on GNOME,
  `~/.local/share/gnome-shell/extensions/mulebox@typerhack.github.io/`. `mulebox tray uninstall` removes them all.
- `mulebox setup` brings an installed icon along with an upgrade; a changed panel shows after the next login.
- If your user services go on after you log out (`loginctl enable-linger`, as on a node) on a
  desktop that does not start systemd's `graphical-session.target`, "until I log in again" lasts
  until the next boot; `mulebox tray on` brings it back sooner.

## When something is wrong

- **No icon**: `mulebox tray status`. "Waiting for a tray" means the desktop has none on: see the
  table above.
- **The struck-through icon with "mulebox on this machine does not answer"**: the `mulebox`
  command itself does not run. `mulebox tray status` shows the program's last lines;
  `mulebox status --bar` shows the error.
