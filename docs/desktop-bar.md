# mulebox in your desktop's bar

See what the queue does without opening the dashboard. Nothing shows until you ask for it.

| Your desktop | What you get | How |
| --- | --- | --- |
| macOS | an icon with a menu | `mulebox tray on`: [the Mac's menu bar](install.md#mulebox-in-the-macos-menu-bar) |
| GNOME, KDE, Xfce, Cinnamon | an icon with a menu, and notifications if you want them | `mulebox tray on`: [a Linux desktop](desktop-bar-linux.md) |
| Hyprland, Sway, Omarchy | text in Waybar | [Waybar](#waybar), below |
| your own script or status line | JSON | `mulebox status --bar`, below |

![The icon's panel on GNOME: running jobs, the waiting list, History, the list to cancel from, what needs you; dark and light](images/bar-panel.png)

On GNOME and on a Mac it opens as above; on KDE, Xfce and others as a plain menu with the same rows:

![The plain menu with 2 jobs running, on a dark and a light desktop](images/bar-menu.png)

All of them show the same facts, from one command. `mulebox tray off` takes the icon
away, with nothing of it left running, until the next `mulebox tray on`; both also work away from home. Your coding agent can install the icon too: ask it to
"install the mulebox icon". The dashboard's Settings, Bar icon, shows where each machine's icon stands with
the command that changes it, and switches the icon of the node that serves it.

## The command

`mulebox status --bar` prints the whole queue's state in one JSON object, over the route mulebox
already has (SSH at home, the relay away). It opens no port and keeps no secret of its own.

```bash
mulebox status --bar                      # once
mulebox status --bar --follow             # one object a line, each time something changes
mulebox status --bar --menu               # with the rows of a menu, for a tray
mulebox status --bar --waybar --follow    # Waybar's own JSON
mulebox status --bar --seen               # the failures last heard have been seen
mulebox status --bar --seen <id>,<id>     # only these
mulebox cancel <id> --bar                 # what a click in the menu runs: cancel, and say what came of it there
mulebox status --bar --told <id>,<id>     # a tray showed the notifications of these
```

`state` is one of four, the first that holds:

| State | Means |
| --- | --- |
| `unreachable` | no word from the node for 45 seconds, or for three tries after a sleep; `why` says why, as far as this machine can tell, and the facts are the last ones heard, and `old` is true |
| `needs_you` | a job from this dev machine failed since you last looked, an agent's request waits, or a node or project is paused |
| `running` | anything is running or waiting, whoever sent it |
| `idle` | nothing is |

A failure waits until you saw it, however many jobs end after it, or until the same job passed again on
the same project and branch. The newest 20 are kept.

A missed try or a sleep never shows as a failure: `old` turns true and the state stays until the
node answers or it counts as `unreachable`. The command always exits 0 with an object: a node that does
not answer is a state here, not an error. What stays on this dev machine (the last facts, which
failures you saw) is in `~/.mulebox/bar/`. Every key is in [the design note](design.md#mulebox-in-the-desktops-bar-m31-design-note-2026-12-24);
one your script does not know may be ignored, and a null one is "not known", never zero.
`logo` is the letter of the logo picked in the dashboard's Settings (`a` Ears, `b` Pack m, `c` Shoe gauge, `d`
Pack mule, `e` Mule head), null until somebody picks one or from an older node.
`show_count` says whether to show the number of running jobs (`counts.running`) beside the icon when more than
one runs; null, from an older node, means no.

The node streams its changes, at home and through the relay, so one shows within a second or two. An older node or
gateway is asked instead, every 5 seconds while jobs run or wait and every 30 when idle.

## The icon and its menu

The icon is the logo picked in the dashboard's settings. Its state is in its shape:

| The logo | State |
| --- | --- |
| faint | idle |
| solid | running |
| with a dot | needs you: an agent's request or a pause |
| faint, struck through | no connection to the node; the menu says since when and why |
| any but the struck one with a small `>` at the lower left | connected through the relay, as you are away from home |
| with an arrow up, filling from below | a node is being upgraded; the fill is how far, from how long it usually takes |

How many jobs run can be a small number beside it ("2", "3", "9+"), when more than one does. It is off at first
([below](#the-number-beside-the-icon)); the tooltip says it either way.

A click opens a short menu: the running jobs and how far each is, those that wait, the last results under
History, and what you can do. An agent's request or a pause is on top, when there is one.

- Every running job says a time: "about 5m left" is an estimate from how long it usually takes, "40s so far" means
  that is not known. "44%, about 2m left" has the share of its tests the job itself reported in front. The picture at
  the end is a filled pie for such a share, an open ring for the estimate, a dashed one for neither.
  A clock is for what waits, a green check for a pass, a red cross for a failure.
- A job is named without its project, unless two would read the same. Click it for its page.
- "3 waiting" opens the list of the waiting jobs in their order, each with when it should start (nothing there: not
  known). One that downloads while it waits says "downloading, 45%", then "ready". Click the row to open the list and again to close it. A click on a job opens its page.
- When nothing runs or waits the menu says "Idle". Click "History" at any time while connected to see
  up to five recent passes and failures from this machine, newest first. Each says how long ago it
  ended. Click a result to open its page.
- Under History are three small buttons: open the dashboard, cancel a job, more. In a plain menu they are rows.
- "Cancel a job" lists the running jobs; the second click names the one it stops. You can cancel what
  `mulebox cancel` lets you cancel from this machine, no more; a GitHub run is not listed, as only GitHub
  stops it. What came of it is said on top
  of the menu, and on Linux in a notification.
- While the menu is open its rows stay where they are, so a click never hits another job. New jobs show when
  you open it again.
- "More" pauses or resumes a node, and has "Turn the icon off", the same as `mulebox tray off`.
- "Relay" opens this dev machine's own page at the relay's switch, also when the node cannot be reached. It is there once
  this machine is paired, and not on a node's own desktop.
- A failed job is only under History. It neither fills the menu nor changes the icon.

Away from home (through the relay) the icon has its `>`, and a line under History says so, with when away mode ends. While the
way is being tried the icon stays as it was; when neither home nor the relay answers it is struck through, and the menu
says which failed: away mode is off, the relay does not answer, or it refused. The menu shows your own projects, opens the dashboard ([served by this machine to
itself](away.md)), and cancels the jobs you sent. Pausing, and answering an agent's ask, are at home only.

## The number beside the icon

Off at first. `mulebox tray count on` shows how many jobs run beside the icon when more than one does, on
every machine's icon, as it is one setting on the node; `off` takes it away and plain `mulebox tray count`
says which it is. The same switch is in the dashboard's Settings, Bar icon. KDE shows the number when you
point at the icon. It is changed at home: a device from away is refused.

## Waybar

Waybar (Hyprland, Sway, Omarchy) needs no tray program. Add the module to `~/.config/waybar/config.jsonc`:

```jsonc
"modules-right": ["custom/mulebox", "clock"],

"custom/mulebox": {
  "exec": "mulebox status --bar --waybar --follow",
  "return-type": "json",
  "restart-interval": 30,
  "on-click": "mulebox dashboard open --latest-failure",
  "on-click-right": "mulebox status --bar --seen >/dev/null"
}
```

A click opens the newest failed job you have not seen (the next click the one before it), or the
dashboard when there is none; a right click marks them all seen. If Waybar cannot find `mulebox`, write its full path
(`command -v mulebox`). The module shows marks and counts, and the facts on hover:

| Shown | Class | Means |
| --- | --- | --- |
| `○` | `idle` | nothing running or waiting |
| `● 2 +3` | `running` | 2 running, 3 waiting |
| `! 1  ● 1` | `needs` | 1 thing needs you, 1 job running |
| `× 14:02` | `unreachable`, `old` | no connection since 14:02 |
| `● 1 +1 ⇄` | `running`, `away` | through the relay |

`old` is also set beside any other class while an answer is late. Style them in
`~/.config/waybar/style.css`, with your theme's colors:

```css
#custom-mulebox { padding: 0 8px; }
#custom-mulebox.idle { opacity: 0.6; }
#custom-mulebox.needs { font-weight: bold; }
#custom-mulebox.unreachable, #custom-mulebox.old { opacity: 0.5; }
```
