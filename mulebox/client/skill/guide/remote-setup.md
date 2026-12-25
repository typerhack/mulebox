# Setting remote access up, devices, and upgrades from away

## Setting it up, at home, when the user asks

1. `mulebox remote setup --json`, and follow what it leaves:
   - `remote.no_relay`: ask the user whether a relay is set up, and its name (`--relay`).
   - `remote.setup_programs`: yours (`mulebox setup <node>`).
   - `remote.setup_owner_step`: show the user its `owner_line`, which they run at the node's
     terminal.
   - `remote.code_needed`: ask them one code, for `--code`.
2. Run it again after each, until `ready`.

## Devices

- `mulebox remote list` and `mulebox remote status` (`--json`): any time.
- `mulebox remote revoke <name>`: yours to run alone, as it lowers exposure.
- `mulebox remote pair`: the user's, at home, at a terminal, with their authenticator app.

## The relay on the user's VPS

- The whole path is in mulebox's docs/install.md, Remote access, in order; the relay's procedure in
  docs/relay.md.
- Yours, as they only read (`--json`): `mulebox relay plan` and `mulebox relay status` on the VPS
  over ssh; `mulebox relay check <name> --vps <ssh name>` from here.
- To stop the relay: `mulebox away off` from here, with no sudo. It says so when the relay stays on
  for the user's nodes in other places.
- The user's: `relay install` (with the plan's `--expect <digest>`), `uninstall`, `on`, `off`,
  `home`, `cloudflare-ips` (sudo on the VPS), DNS records, Cloudflare's settings. Show the plan,
  ask, and let them run it or say yes. After install, run the check and report it.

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
