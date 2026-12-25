# Away from home, through the relay

A paired dev machine reaches the node through the relay by itself; stderr says "going through the
relay".

## What works

- Running, following, cancelling, fetching (its own jobs' files only) and reading the queue.
- Not steering the line, `hold` or the owner's commands: they work at home only
  (`remote.not_allowed`).
- A slow upload or fetch says its bytes, speed and time left on stderr (`{"event": "transfer", ...}`
  with `--json`). It is moving, so wait; tell the user the time left when it is long.

## Run it again, once or twice

- `remote.session`, `remote.session_ended`, `relay.refused`, `relay.unreachable`: a transfer goes on
  where it stopped. If it still fails, stop and tell the user.
- `remote.limit`: wait for a job or stream of this dev machine to end.

## For the user: tell them

- `remote.entry_down`, `remote.revoked`, `remote.trust_expired`, `remote.relay_switch`,
  `remote.vps_unknown`, `remote.away_off`, `remote.code_needed`.

## A project not on this machine's list

1. It is refused with `remote.code_needed` before any upload.
2. Ask the user once for a code: the same command with `--code <code>` adds the project, and it
   never asks again.

- At home the user picks the list: `mulebox remote projects` (`--json` shows it; you may propose a
  `--set` for them to confirm with their code).

## Jobs sent from away

- They run in a container with no home network, and reach only public addresses, through a proxy
  mulebox sets (`HTTPS_PROXY`). Git over ssh and anything on the LAN fail; the job's log names what
  was refused.
- `remote.apple_refused`, `remote.registry_private`: run that job at home.
- `remote.compose_refused`: the user allows it at home, with one code (`mulebox remote projects
  --compose-on <project>`), or you run it at home.
- `remote.compose_build`: the node cannot build walled yet. Tell the user (`mulebox setup <node>`
  prints the one sudo line it needs), or run it at home.

## Away mode

- `mulebox away status --json` and `mulebox away off` you may run alone: off lowers exposure.
- `mulebox away on [--for 12h]`: only when the user wants it, with their code for that one action.
- On the node, `mulebox remote-gateway away off` also lowers exposure. Never raise its `limits`.
