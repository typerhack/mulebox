"""`mulebox status --bar`: the queue's state for a desktop's bar (M31.2; design.md, mulebox in the
desktop's bar, which fixes the format). A tray, a menu-bar item or Waybar runs it and draws what it
prints; it holds no logic of its own.

- `text`: untrusted text made safe, and times in words.
- `ask`: one try at the node, a new one or an older one, as `Facts`.
- `stream`: the node's `queue_watch`, read in a thread.
- `keep`: what stays on this dev machine between runs: the last facts, and the failures seen.
- `status`: Facts as the schema 1 object, with its state.
- `menu`: the object as a menu's rows. `waybar`: the object as Waybar's JSON.
- `follow`: `--follow`: when to ask, what to print, when to end.
- `commands`: the command itself. `page`: a click that opens the dashboard.
"""
