# mulebox in your desktop's bar

See what the queue does without opening the dashboard. Nothing shows until you ask for it.

| Your desktop | What you get | How |
| --- | --- | --- |
| macOS | an icon with a menu | `mulebox tray install`: [the Mac's menu bar](install.md#mulebox-in-the-macos-menu-bar) |
| GNOME, KDE, Xfce, Cinnamon | an icon with a menu, and notifications if you want them | `mulebox tray install`: [a Linux desktop](desktop-bar-linux.md) |
| Hyprland, Sway, Omarchy | text in Waybar | [Waybar](#waybar), below |
| your own script or status line | JSON | `mulebox status --bar`, below |

All of them show the same facts, from one command. Your coding agent can install the icon too: ask it to
"install the mulebox icon".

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
mulebox status --bar --told <id>,<id>     # a tray showed the notifications of these
```

`state` is one of four, the first that holds:

| State | Means |
| --- | --- |
| `unreachable` | the node did not answer three tries in a row; the facts are the last ones heard, and `old` is true |
| `needs_you` | a job from this dev machine failed since you last looked, an agent's request waits, or a node or project is paused |
| `running` | anything is running or waiting, whoever sent it |
| `idle` | nothing is |

A failure waits until you saw it, however many jobs end after it, or until the same job passed again on
the same project and branch. The newest 20 are kept.

A missed try or a sleep never shows as a failure: `old` turns true and the state stays until the
node answers or the third try fails. The command always exits 0 with an object: a node that does
not answer is a state here, not an error. What stays on this dev machine (the last facts, which
failures you saw) is in `~/.mulebox/bar/`. Every key is in [the design note](design.md#mulebox-in-the-desktops-bar-m31-design-note-2026-12-24);
one your script does not know may be ignored, and a null one is "not known", never zero.

At home a node that can streams its changes, so one shows within a second or two. An older node, and
any node through the relay, is asked every 5 seconds while jobs run or wait and every 30 when idle.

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
| `× 14:02` | `unreachable`, `old` | no answer since 14:02 |
| `● 1 +1 ⇄` | `running`, `away` | through the relay |

`old` is also set beside any other class while an answer is late. Style them in
`~/.config/waybar/style.css`, with your theme's colors:

```css
#custom-mulebox { padding: 0 8px; }
#custom-mulebox.idle { opacity: 0.6; }
#custom-mulebox.needs { font-weight: bold; }
#custom-mulebox.unreachable, #custom-mulebox.old { opacity: 0.5; }
```
