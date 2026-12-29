# Away from home

At home your dev machine reaches the node over ssh. Away, the same commands go through a relay on
a VPS you already have, by themselves, when the node does not answer at home. The relay only
joins connections and moves bytes it cannot read: every message is encrypted end to end between
your dev machine and the node, with keys made at pairing. SSH never leaves your network, and
nothing listens for the internet at home: the node connects out to the relay, and only while
remote access is on or you let [nodes in other places](install.md#a-node-in-another-place) in.

Once, in this order ([install.md, Remote access, in order](install.md#remote-access-in-order)
has every step, with who does it):

1. **The relay, on your VPS**, behind the nginx or Caddy already there, or [another web server](relay.md#which-setup-do-you-have). `mulebox relay plan`
   shows every change first; `mulebox relay install` makes them, and puts all back if a step
   fails; `mulebox relay check m.example.com --vps vps-1` checks it from outside. Then a home
   token for your node, shown once: `sudo mulebox relay home add home`. An agent can follow
   [relay.md](relay.md) from nothing; the sudo steps and DNS are yours.
2. **The node's gateway.** `mulebox setup <node>` puts it in place; one sudo step gives it a user
   of its own and the 2FA secret for your authenticator app, and another its service with the
   relay's address and the home token.
3. **Pair each dev machine, at home**: `mulebox remote pair`, with a code from your authenticator
   app. Pairing goes over the ssh you already trust, never through the relay.

Or let your agent run `mulebox remote setup` for steps 2 and 3: it does what needs no root, puts
the rest into one sudo line for you to run on the node (where you type the relay's token and scan
the 2FA code), then pairs with one code from your app.

Then, for one trip or for good:

```sh
mulebox away on --always --vps vps-1    # at home, with a 2FA code: on until you turn it off
mulebox away on --for 12h --vps vps-1   # or for a time
mulebox check                           # away: as at home, through the relay
mulebox dashboard open                  # away: the dashboard, served by this machine to itself
mulebox away off                        # back home, or whenever in doubt; no code
```

## Always connected, and the relay's switch

Two things must be on: the node's own lock (its gateway) and the relay on the VPS. Each has its place:

| Where | What it switches | Code |
| --- | --- | --- |
| The node's dashboard, at home: Remote access | the node's lock, for a time or until you turn it off; adds, renames and removes relays, and says who uses which | to turn on; never to turn off |
| `mulebox dashboard open --relay` on a dev machine, or "Relay" in the icon's menu | the relay on the VPS, over your own ssh, at home and away, also while the relay is off; at home the lock with it | only at home, for the lock |
| `mulebox away on`, `off`, at home | both | to turn on |
| `sudo mulebox relay on`, `off` on the VPS | the relay | none |

**Always connected** ("Until I turn it off", `--always`) keeps the node's line to the relay open, after a restart of
the node or the VPS too. Your commands still try your home network first. What it gives up: the
node's lock no longer ends by itself, so what keeps others out is each dev machine's certificate, its list of projects
and the walls around its jobs. The relay itself is then stopped only from a dev machine or over ssh to the VPS. A node starts always connected
when its first relay is set; one that had a relay before this keeps what it had, and the page offers it once.

Turning on from the node's dashboard asks the relay first, so no code is spent on one that is off. If the node's line does not come
within 20 seconds the lock goes back to what it was, and the page says which step failed. The node cannot start the
relay, as it has no way into the VPS; a dev machine can. The page also says when the relay stops before the node's lock does.

The home token is typed on that page only when nobody on the network can read it: over HTTPS, or opened with `mulebox dashboard open`,
which goes through ssh. A page that came over plain HTTP says so in place of the field, and names the node's own terminal as the other way.
When turning on fails, the lock goes back to what it was, but never from shut to open; the page then says how it stands.

Stopping the relay from away cuts that page off too, with every other machine away and your nodes in other places. Start
brings all back in about a minute, as the lock was left as it was, unless you ticked "Shut the lock too".

A pairing lasts 90 days at most, or 30 unused. Two weeks before, the dev machine says so with its commands from
away and the node has a notice: pair again at home, with `mulebox remote pair`.

## More than one relay

One relay on one VPS is one thing that can fail. A node can have up to 8, each on a VPS of its own, each with its own name, home token, time
and switch; with one relay every page and command is as described above.

1. Set the other relay up on its VPS as the first ([relay.md](relay.md)), and make a home token there.
2. On the node's dashboard, Remote access, **Add a relay**: its address, the token, a name of your own (such as `studio`), how long, and your
   code. At the node's terminal: `mulebox-gateway ... relay add --name studio --url wss://relay.example.net`.
3. **Who uses it**, in a relay's three dots, or a machine on the Devices tab: each dev machine and each node in another place has its relay and, if
   you like, a backup. Giving a machine a relay that is on asks your code; taking one away asks none.
4. The machine asks for its new relay by itself once a day, and at once with `mulebox remote status` there, at home or away. A node in another
   place asks by itself within a day.

At home nothing changes: the node's ssh is always tried first. Away a command goes by the machine's relay, and by its backup when that one is
stopped or does not answer within 3 seconds. It stays there for 10 minutes and then tries its own again. `mulebox remote status` and this page say
which is in use. A request that may have reached the node is never sent again by the other relay, and a refusal by the node (a code, a limit, a
project) is the same by either, so the backup is not tried for it.

- `mulebox away on` opens and starts the relay this machine uses, `--relay studio` another. It says the relay's address
  beside its name before it asks your code, as the pages do: a name is changed with no code, and if the relay is at another address by then, nothing opens. `away off` closes them all, `--relay studio` that one alone.
- `--vps` is given once for each relay: `mulebox away status --relay studio --vps vps-2`. A dev machine's own page then has a row for each,
  with Start and Stop.
- Shutting one relay's lock ends only what came by that relay. Shutting the lock from away shuts it at every relay that machine uses.
- **Remove this relay** has the node leave it and forget its token at once, with no code. The machines that used it alone need another, and hear of
  it at home. The relay on its VPS stays; [uninstall it there](relay.md#undo).
- If the node cannot read one relay's files, that relay alone is shut, and the page says why: remove it and add it again.
- No relay knows of another: each is told only the tokens of the machines that use it, and one relay's token is good for nothing at the next.

## If somebody breaks into the VPS

The relay reads nothing that passes, so your jobs and files stay closed. You may be told of it: the VPS holds a decoy, a token none of
your machines has, and the node's dashboard has a notice when anybody uses it, with what to do. No notice proves nothing.
[relay.md, A decoy](relay.md#a-decoy) has the steps, and how a relay installed earlier gets one.

## What holds from away

- **Your own jobs, nothing more.** On a paired dev machine, `check`, `run`, `wait`, `status`,
  `logs`, `cancel` and `fetch` reach the node through the relay with nothing to change, and the
  queue and history of its own projects can be read; uploads and downloads go on after a dropped
  connection, as fast as the node's own upload allows. `fetch` brings only the files of jobs
  that device sent. Steering the line, holds,
  settings and the owner's commands stay at home.
- **The dashboard, on your own machine.** `mulebox dashboard open`, or "Open the dashboard" in the icon's menu, opens
  the live dashboard away from home too. Your dev machine serves the page to itself, on an address only it can reach, and the
  node's facts come through the relay encrypted; the VPS never has the page. It shows the queue, live logs, the machines
  with their graphs, and the history, all of this machine's projects alone, and cancels the jobs you sent from this machine. Its Remote access page
  shows what this machine may do from away and, with one 2FA code each, allows it a project or a project's compose jobs, or revokes another
  dev machine you lost; taking a permission back, revoking this machine and shutting the lock ask no code. The node checks
  each code itself. Settings,
  storage, statistics and steering the line stay at home. The relay's mark in the page's header says that you are away, and why
  when the node does not answer. The page's server ends by itself 15 minutes after the last page closed.
- **A question for you, with a link.** A job from away that you have not allowed (a project not on the machine's list, or
  its compose jobs) is not just refused: the agent gives you one question and a command, `mulebox dashboard open --ask
  <id>`. It opens a page with that question alone; you type a code from your authenticator app and press Allow, and the
  job that waited, 10 minutes at most, starts by itself. Not now refuses the same for 7 days. The question also stands in
  the notices, at home and away, under To answer. What you allowed from away is shown at home until you have seen it,
  with Take back, which asks no code. `mulebox remote ask` asks before a job is sent.
- **Upgrading the node.** `mulebox remote upgrade <version> --code -` has the node upgrade itself
  to a released version, with one 2FA code: it downloads the release from GitHub, installs it only
  if your signature on the release matches and the version is newer than the one it runs, waits
  for running jobs, and keeps the 60-second trial that puts the version before back. The relay
  carries only the request and its progress, never a file. A version that is not newer is refused
  before any code is asked; one not signed yet is downloaded, refused before anything is
  installed, and the node runs on as it was. The node is silent while its services restart;
  `--follow <job>` comes back to an upgrade later. At home, `mulebox setup` upgrades as before
  ([install.md](install.md#upgrading-the-node-from-away)).
- **Projects you picked.** A device uses from away only the projects on its list (`mulebox remote
  projects`, or the Remote access page, from away too); adding one asks your 2FA code once, taking one off asks none.
- **Walled jobs.** A job sent from away always runs in a container of its own, walled off from your
  home network: its only way out is a proxy of mulebox's that reaches public addresses, never your
  LAN, router or the node's own services. A compose job runs from away walled the same way,
  services included, for projects on its list that you allow (`mulebox remote projects
  --compose-on` at home, or the Remote access page from anywhere, with a code); a service that builds its image is built in a builder of the job's
  own, behind the same wall ([install.md](install.md#builds-from-away)); Apple jobs stay at home.
- **Why Apple jobs stay at home.** The wall exists because a stolen dev machine, or a copied key,
  could send a job from anywhere. On Linux, Docker gives that wall. A Mac cannot do the same for an
  Apple build: there are no macOS containers, and Xcode and the simulators need the real Mac, so an
  Apple job runs directly on it as the node's user, with its files, its keychain and your home
  network in reach. Allowing that from away would turn a stolen device into a door into your home,
  so Apple jobs run at home only. The relay would carry them like any other job; it is the job,
  not the connection, that cannot be walled off ([install.md](install.md#the-gateways-service-remote-access-from-away)).
- **Paired at home only**, over the SSH it already trusts, never through the relay, with a 2FA code
  from your authenticator app. The trust root and the 2FA secret live on the node under a user of
  their own, out of jobs' reach. A device's trust ends after 30 days unused or 90 in all, and
  `mulebox remote revoke` ends it at once, mid-stream too.
- **A relay that reads nothing**: it only joins connections and moves bytes wrapped in mulebox's
  own mutual TLS, which it cannot read or change; it keeps no payload, and answers 404 to everything else ([docs/relay.md](relay.md)).
- **A gateway that dials out**: on the node, the gateway runs as its own user and connects out to
  the relay only while remote access is on or nodes in other places are let in; nothing listens for the internet. Each request is checked
  against the device's certificate and written to an audit log, within limits you set
  (`mulebox remote-gateway limits` on the node).
