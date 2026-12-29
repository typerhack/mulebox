# Setting remote access up, devices, and upgrades from away

## Setting it up, at home, when the user asks

1. `mulebox remote setup --json`, and follow what it leaves:
   - `remote.no_relay`: ask the user whether a relay is set up, and its name (`--relay`).
   - `remote.setup_programs`: yours (`mulebox setup <node>`).
   - `remote.setup_owner_step`: show the user its `owner_line`, which they run at the node's
     terminal.
   - `remote.code_needed`: ask them one code, for `--code`.
2. Run it again after each, until `ready`.
3. Then the relay is started, which is the user's to want: `mulebox away on --vps <ssh name>`. A node is always
   connected from its first relay on, so this asks no code there; tell the user so, and that `mulebox away off`
   ends it.

The owner's line asks for what `relay home add` showed on the VPS: the whole line. Never ask to see it.

## Devices

- `mulebox remote list` and `mulebox remote status` (`--json`): any time.
- `mulebox remote revoke <name>`: yours to run alone, as it lowers exposure.
- `mulebox remote pair`: the user's, at home, at a terminal, with their authenticator app.

## The relay on the user's VPS

- The short path is in mulebox's docs/away.md, every step in docs/install.md, Remote access, in order, and the
  relay's procedure in docs/relay.md.
- Yours, as they only read (`--json`): `mulebox relay plan` and `mulebox relay status` on the VPS
  over ssh; `mulebox relay check <name> --vps <ssh name>` from here.
- To stop the relay: `mulebox away off` from here, with no sudo. It says so when the relay stays on
  for the user's nodes in other places.
- To start it, also from away: `mulebox dashboard open --relay`, which is the user's to press.
- Several relays: the user adds them and picks who uses which on the node's dashboard, Remote access. `mulebox
  remote status` says which one is in use here; `--relay <name>` on `mulebox away` is that one alone.
- A notice that somebody used the decoy on the VPS is for the user, at once: docs/relay.md, A decoy.
- The user's: `relay install` (with the plan's `--expect <digest>`), `uninstall`, `on`, `off`,
  `home`, `cloudflare-ips` (sudo on the VPS), DNS records, Cloudflare's settings. Show the plan,
  ask, and let them run it or say yes. After install, run the check and report it.

## Upgrading a setup there is, at home

In this order: the relay on its VPS (docs/relay.md, Upgrading the relay; the user's sudo, and never `relay
home add` again), this dev machine's mulebox, `mulebox setup <node>`, then the same two on every other dev machine.

## Upgrading the node from away

- `mulebox remote upgrade <version> --code -` (the code on stdin; `--node <name>` with several
  nodes, `--detach`, then `--follow <job>`, `--json`): only on the user's word naming that version,
  with their code. Never pick a version yourself.
- It waits for running jobs, and the node's services restart: a silent node for a while is no
  failure.
- `upgrade.no_answer`: the outcome is not known yet. `--follow <job>` later; never ask again.
- `upgrade.not_signed`: wait for the user to sign the release, never in a loop.
- `upgrade.check_failed`: never retry. Tell the user: it may be an attack.
- `upgrade.not_newer`, `upgrade.unsupported`, `upgrade.at_home` (at home the user upgrades with
  `mulebox setup`): for the user.
