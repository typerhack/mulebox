# Away from home, through the relay

A paired dev machine reaches the node through the relay by itself; stderr says "going through the
relay".

## Before the first job

Run `mulebox doctor` in the project. Its `away` lines say what the node would refuse from here, with
the words to give your user. `mulebox remote ask` prints the question and the command for them.

- Works: running, following, cancelling, fetching (its own jobs' files only), reading the queue.
- Needs the user's word once: a project not on this machine's list (`remote.code_needed`), and a
  project's compose jobs (`remote.compose_refused`). See below.
- Never works from here: Apple jobs, images from a registry on the LAN, git over ssh, anything on the
  home network, steering the line, `hold`, settings, `stats`, `usage`, `storage` and the owner's
  commands.

## A job the user must allow

Read the first lines of a job command sent from away. "your user must allow this first" comes with a
question and `mulebox dashboard open --ask <id>` (with `--json`, the event `ask`).

1. Give your user both at once, as they are. They open it and answer with their code. Never ask for
   the code, and never open or answer it yourself.
2. Let the command wait, 10 minutes at most: once they allow it, the job starts by itself. Do not
   send it again meanwhile.
3. No answer, or `--detach`: the question stays for 7 days. Send the job again once they allowed it.
4. `remote.ask_declined`: your user said not now. Do not ask again; go on without that job.

## Another refusal that is the user's

1. Give them the `fix:` line as it is: what is off, who turns it on, where, from which place. With
   `--json`, `error.who` is `the user` and `error.ask` has the project, the device, the command at
   home, the way from away in `from_away` if there is one, and the dashboard's page and control.
2. Say what waits for it. Send the job again once they did it, never in a loop.
3. They are not at home and `from_away` is null: the job waits. Never build or test here instead.

The dashboard opened away from home (`mulebox dashboard open`) is this machine's own page. Its Remote
access page allows this machine a project or compose jobs, with your user's code. You never open it to do so
yourself, and never ask for a code to type there.

## Run it again, once or twice

- `remote.session`, `remote.session_ended`, `relay.refused`, `relay.unreachable`: a transfer goes on
  where it stopped. If it still fails, stop and tell the user.
- `remote.limit`: wait for a job or stream of this dev machine to end.
- A slow upload or fetch says its bytes, speed and time left on stderr (`{"event": "transfer", ...}`
  with `--json`). It is moving, so wait; tell the user the time left when it is long.

## Jobs sent from away

- They run in a container with no home network, and reach only public addresses, through a proxy
  mulebox sets (`HTTPS_PROXY`). The job's log names what was refused.
- `compose.refused` with "sent from away, walled": the message names the service and its setting.
  Change it, or run that job at home.
- `remote.compose_build`: the node cannot build walled yet; the user runs one sudo line, at home.

## Away mode

- `mulebox remote status` works from here. `mulebox away status --json` and `mulebox remote list` work
  at home only; you may run them alone.
- `mulebox away off` you may run alone, also from away: it lowers exposure, and cuts you off too.
- `mulebox away on [--for 12h | --always]`: at home, only when the user wants it, with their code for that one
  action. `--always` stays on until it is turned off: never your choice.
- `mulebox dashboard open --relay` opens this machine's page at the relay's switch, also with the relay off. It
  is the user's to press: name the command, never start the relay for a refusal.
- On the node, `mulebox remote-gateway away off` also lowers exposure. Never raise its `limits`.
- At home the user picks the projects: `mulebox remote projects` (`--json` shows them; you may
  propose a `--set` for them to confirm with their code).
