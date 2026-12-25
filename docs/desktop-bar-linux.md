# mulebox in a Linux desktop's bar

An icon in your desktop's tray that shows the queue's state without the dashboard, on the dev
machine or [on a node with a desktop](#on-a-nodes-own-desktop). It is off until you ask for it, opens no port, and changes nothing on the node.

```bash
mulebox tray install              # put it in the bar; it starts at login
mulebox tray status               # is it there, hidden, or waiting for a tray?
mulebox tray hide                 # take it away for good
mulebox tray hide --until-login   # only until you log in again
mulebox tray show                 # bring it back
mulebox tray autostart off        # keep it now, but do not start it at login
mulebox tray notify on            # a notification for each failed job or agent's question
mulebox tray uninstall            # remove it with every file of it
```

The icon says one of four things by its shape, as the desktop gives it its colour:

| Icon | State |
| --- | --- |
| an empty head | idle: nothing is running or waiting |
| a filled head | running: anything is running or waiting |
| a filled head with a dot | needs you: a failure you have not seen, an agent's request, or a pause |
| an empty head, struck through | unreachable: the node does not answer |

A click opens the menu: what runs, your last results, the nodes, and the actions. Opening it marks
the failures it lists as seen. A click that did not work is said at the top of the menu. "Hide the icon" in the menu does what `mulebox tray hide` does.

## Notifications

Off until `mulebox tray notify on`; `mulebox tray notify off` turns them off again. You get one for
each failed job sent from this dev machine and one for each question an agent asks you, never twice,
and none for what waited before you turned them on or what you already saw in the menu. A click opens
the job's page and marks it seen. More than three at once are said as one. Away from home a click opens
nothing, as the dashboard is only served at home. The icon has to be in the bar: with no tray, or with
the icon hidden, nothing is asked and nothing is told. On a Mac there are none yet.

## On a node's own desktop

`mulebox setup` puts the icon in a node's bar by itself when somebody is logged in to a desktop there, and
says so. Take it away with "Hide the icon" in its menu, or `mulebox tray uninstall` on the node: setup then
leaves it out for good (`~/.config/mulebox/no-tray`), until `mulebox tray install` there. It needs no ssh and no
client.toml.

- On the machine that keeps the queue it asks the queue directly, and does everything it does on a dev
  machine: open the dashboard, pause and resume.
- On another node it asks that machine with the node's own key. It shows the queue; pausing stays with a
  dev machine, as a node's key may not.
- A node in another place, reached through the relay, cannot have it: it may read only its own jobs.
- "Needs you" and notifications count failures of jobs sent from the machine the icon is on. A node
  sends none, so there you see agents' questions and pauses, and other machines' jobs only as running.

`mulebox setup` from your dev machine brings the node's icon along with an upgrade.

## What each desktop needs

The program speaks one protocol, StatusNotifierItem (also called AppIndicator). What was tried is
marked; the rest is what those desktops document, and nobody has looked yet.

| Desktop | What it needs | Tried |
| --- | --- | --- |
| Xfce | the panel's item "Status Tray Plugin", there by default | Xfce's panel 4.20 on Debian 13, light and dark: the four icons, the menu on a left click, a panel that stops and comes back |
| KDE Plasma | nothing | not tried |
| Cinnamon | nothing | not tried |
| GNOME as Ubuntu ships it | nothing: its extension is on | not tried |
| GNOME elsewhere | the extension "AppIndicator and KStatusNotifierItem Support" | not tried |

With no tray the program waits, asks your node nothing, and shows the icon once there is one:
nothing has to be started again. `mulebox tray status` and `mulebox doctor` say when it waits.

Waybar (Hyprland, Sway) needs no icon: `mulebox status --bar --waybar --follow` is a text module.

## What it needs and what it leaves

- A processor of the kind mulebox's programs are built for (x86-64 or ARM64).
- systemd's user services, which start and stop it. A login without them is told so, and nothing
  is installed.
- Files only in your own home: `~/.mulebox/bin/mulebox-tray`, `~/.mulebox/tray/` and
  `~/.config/systemd/user/mulebox-tray.service`. `mulebox tray uninstall` removes all three.
- `mulebox setup` brings an installed icon along with an upgrade.
- If your user services go on after you log out (`loginctl enable-linger`, as on a node) on a
  desktop that does not start systemd's `graphical-session.target`, "until I log in again" lasts
  until the next boot; `mulebox tray show` brings it back sooner.

## When something is wrong

- **No icon**: `mulebox tray status`. "Waiting for a tray" means the desktop has none on: see the
  table above.
- **The struck-through icon with "mulebox on this machine does not answer"**: the `mulebox`
  command itself does not run. `mulebox tray status` shows the program's last lines;
  `mulebox status --bar` shows the error.
