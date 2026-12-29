# Away from home

At home your dev machine reaches the node over ssh. Away from home the same commands go through a
relay, a small program on a VPS you already have. They change over by themselves when the node does
not answer at home. SSH never leaves your network, and nothing at home listens for the internet: the
node connects out to the relay.

The relay only joins connections and moves bytes it cannot read. [What the relay can
see](#what-the-relay-can-see) says what that leaves it.

You need a VPS with a web server on it, a node that already runs your jobs, and an authenticator app on
your phone. This page has the usual case, one relay. [More than one](#more-than-one-relay) comes last.

## Set it up, once

Do this at home, in this order.

1. **Put the relay on your VPS.** `mulebox relay plan` there shows every change first, and
   `mulebox relay install` makes them. Then `sudo mulebox relay home add home` prints a line for your
   node, once: keep it for the next step. [relay.md](relay.md) has each command, and what to do for
   [another web server or none](relay.md#which-setup-do-you-have).
2. **Set up the node.** On the dev machine, `mulebox remote setup` does what needs no root and gives you
   one sudo line for the rest. Run that line at the node's own terminal. It asks for the line of step 1
   and shows a QR code for your authenticator app.
3. **Pair the dev machine.** `mulebox remote setup --code <code>`, with a code from the app. Every other
   dev machine is paired with `mulebox remote pair`, at home too.
4. **Start the relay.** `mulebox away on --vps vps-1`, with the VPS's ssh name, which is asked for only
   this once.

Your agent can do most of it: steps 1 and 2 read and check by themselves, and the sudo lines, DNS and
codes are yours. [install.md](install.md#remote-access-in-order) has every step on its own, by hand,
with who does it.

A node is **always connected** from its first relay on: it keeps its line to the relay open until you
turn it off. If you would rather open it for each trip, `mulebox away off` now and
`mulebox away on --for 12h` before you leave.

## Away

```sh
mulebox doctor              # what works from here, what to allow first
mulebox check               # as at home, through the relay; it says so
mulebox dashboard open      # the dashboard, served by this machine to itself
mulebox remote status       # what is allowed, which relay is in use
```

These work from away:

- **Your own jobs.** `check`, `run`, `wait`, `status`, `logs`, `cancel` and `fetch`. Uploads and
  downloads go on after a dropped connection, as fast as the node's own upload allows. When the network
  changes under a command that waits, it finds its way again, home first.
- **Reading.** The queue, history and machines, for the projects this machine may use.
- **[The dashboard](#the-dashboard-from-away)**, and [upgrading the node](#upgrade-the-node-from-away).

These work only at home:

- **Steering.** Moving, pausing and boosting jobs, `hold`, settings, storage and statistics.
- **Pairing**, and opening the node's lock.
- **Apple jobs.** Every job from away runs in a container [walled off from your home
  network](#why-a-job-from-away-is-walled). A Mac has none for an Apple build.

### What you allow

A dev machine may use from away only the projects on its list. A project's compose jobs are allowed on
their own, as they start more. Both ask a code from your app; taking either back asks none.

At home, `mulebox remote projects` does it, or the dashboard under Remote access, Devices. Away, there are
two ways:

- **A question with a link.** A job you have not allowed is not just refused. The agent gives you one
  question and a command, `mulebox dashboard open --ask <id>`. It opens a page with that question alone.
  Type a code and press **Allow**, and the job that waited starts by itself. It waits 10 minutes; after that, or with
  `--detach`, send it again once you allowed it. The question stands for 7 days, and **Not now** refuses the same for 7 days. `mulebox remote ask` asks
  before a job is sent.
- **The Remote access page** of the dashboard you opened away.

What you allowed from away is shown on the node's dashboard until you have seen it, with **Take back**.

![A question about a project, with a field for the code, Allow and Not now](images/question-dark.png)

### The dashboard from away

`mulebox dashboard open`, or "Open the dashboard" in the icon's menu, works away from home too. Your
dev machine serves the page to itself, on an address only it can reach. The node's facts come through
the relay encrypted, and the VPS never has the page.

It shows the queue, live logs, the machines with their graphs, and the history, for this machine's
projects. You can cancel the jobs you sent from this machine. The page's server ends by itself 15
minutes after the last page closed.

Its **Remote access** page shows what this machine may do and allows more. It also revokes another dev
machine you lost, with a code. Revoking this one, or shutting the node's lock, asks none.

![Remote access on a dev machine away from home: the relay's switch, what is allowed, and the other devices](images/away-remote-dark.png)

### Upgrade the node from away

`mulebox remote upgrade <version> --code -` has the node upgrade itself to a released version, with one
code. The node downloads it from GitHub and installs it only if the owner's signature on the release matches and
the version is newer than its own. It waits for running jobs, and puts the version before back if the
new one does not hold for its first minute. The node is silent while its services restart; `--follow <job>`
comes back to it. [install.md](install.md#upgrading-the-node-from-away) has the rest.

## Always connected, and the relay's switch

Two things must be on: the **node's lock**, which the commands call away mode, and the **relay** on the
VPS. Each has its place:

| Where | What it switches | Code |
| --- | --- | --- |
| `mulebox away on` and `off`, at home | both | to turn on, unless the lock is open already |
| The node's dashboard, Remote access, at home | the node's lock, for a time or until you turn it off | to turn on |
| `mulebox dashboard open --relay` on a dev machine, or "Relay" in the icon's menu | the relay, at home and away, also while it is off; at home the lock with it | only for the lock |
| `sudo mulebox relay on` and `off`, on the VPS | the relay | none |

Turning off never asks a code. When in doubt, `mulebox away off`: at home it shuts both, and away it
stops every relay this machine knows, which ends every remote session at once. A relay it could not stop then, such as one
whose VPS this machine was not told, is an error that names it and what stops it.

![The relay's switch on a dev machine: the relay is off, with how long to run it and Start the relay](images/relay-switch-dark.png)

- **Always connected** (`--always`, or "Until I turn it off") lasts through a restart of the node or the
  VPS. What you give up: the lock no longer ends by itself. What then keeps others out is each
  machine's certificate, its list of projects and the wall around its jobs. A node that had a relay
  before 1.218 keeps the times it had; its page offers this once.
- **For a time** (`--for 12h`, 7 days at most) ends both by themselves. On a node that is always
  connected it puts an end to that too.
- **The relay stopped, and you are away.** `mulebox dashboard open` then opens on the relay's switch.
  Starting it needs this machine's own ssh login to the VPS, and no code. The node is back in about a
  minute, if its lock was left open.
- **The lock shut, and you are away.** Only home opens it. So "Shut the lock too", beside Stop, means no
  way back until then.
- **The node cannot start the relay**, as it has no way into the VPS. Its dashboard asks the relay
  before it takes your code. If the node does not connect within 20 seconds, the lock goes back to what
  it was and the page says which step failed.

Nodes [in other places](install.md#a-node-in-another-place) use the relay too. While you let them in,
`mulebox away off` at home shuts your dev machines out and leaves the relay running for them. No time stops
the relay then, so the relay's switch refuses a start for a time and offers "Until I turn it off".

**A pairing ends** after 30 days unused, or 90 in all. Two weeks before the 90 days, the dev machine
says so with its commands, and the node's dashboard has a notice. Pair again at home, with
`mulebox remote pair`.

## What the relay can see

Every message is encrypted from your dev machine to the node, with keys made when you paired. The
relay, the web server in front of it, the VPS's owner and a CDN can see which machines connect, from
which address, when and how much. They can delay or cut a connection. They cannot read a job, a log
or a file, change one, or make one up. The relay keeps no traffic, and answers 404 to everything
else.

The node checks each request against the certificate of the machine that sent it, and writes it down:
Remote access, Audit log. `mulebox remote revoke <name>` ends a lost machine's access at once, also in
the middle of a transfer.

**If somebody breaks into the VPS**, your jobs and files stay closed, and you may be told. The VPS
holds a decoy, a token that none of your machines has. When anybody uses it, the node's dashboard has a
notice with what to do. It is an alarm for one thing only: no notice does not mean that nobody was in.
[relay.md](relay.md#a-decoy) has the steps, and how a relay installed earlier gets one.

### Why a job from away is walled

A stolen dev machine, or a copied key, could send a job from anywhere. So a job from away always runs
in a container of its own. Its only way out is a proxy that reaches public addresses, never your home
network, the router or the node's own services. A compose job runs behind the same wall, services
included, and an image it builds is [built there too](install.md#builds-from-away).

On Linux, Docker makes that wall. A Mac has no macOS containers, and Xcode and the simulators need the
real machine. An Apple job runs as the node's user, with its files, its keychain and your home network
in reach. That is why it stays at home.

## Upgrade a setup you have

Each part goes on working with the one before it, so nothing breaks half-way. Do it at home, in this
order:

1. **The VPS.** [Upgrade the relay](relay.md#upgrading-the-relay-the-user): the new mulebox, then install
   again with the options you used. Never `relay home add` again: a new token cuts the node off.
2. **The node.** On a dev machine, `uv tool upgrade mulebox` (or `pipx upgrade mulebox`), then
   `mulebox setup build-1`. Setup sends the dev machine's own version, so that is upgraded first.
3. **Every other dev machine**: the same two commands.

Then, on the node's dashboard under Remote access, each with one code and only if you want it:
**Keep always connected**, and **Watch for a break-in** in the relay's three dots, with the hash that
step 1 ended with.

## More than one relay

One relay on one VPS is one thing that can fail. A node can have up to 8, each on a VPS of its own, with
its own name, token, time and switch.

![Two relays on the node's dashboard, each with its name, how long it is on and its switch](images/remote-several-dark.png)

1. Set the other relay up on its VPS like the first ([relay.md](relay.md)), and make a home token there.
2. On the node's dashboard, Remote access, **Add a relay**: its address, the token, a name of your own
   such as `studio`, how long, and your code.
3. **Who uses it**, in a relay's three dots: each dev machine, and each node in another place, has its
   relay and, if you like, a backup. Giving a machine a relay that is on asks your code; taking one away
   asks none.
4. On that machine, `mulebox remote status`. It fetches the new relay at once; without it, within a day.
5. Give each relay's VPS once, for its switch: `mulebox away status --relay studio --vps vps-2`.

At home nothing changes. Away, a command goes by the machine's own relay. When that is stopped, or
silent for 3 seconds, it goes by the backup, stays there for 10 minutes and then tries its own again.
Two things never go to the backup: a request that may have reached the node already, and one the node
refused.

- `mulebox away on` opens the relay this machine uses, and `--relay studio` another. It says the relay's
  address beside its name before it asks your code, as a name can be changed without one. `away off` at home
  closes them all; with `--relay studio`, that one alone.
- Shutting one relay's lock ends only what came by it. Shutting the lock from away shuts it at every
  relay that machine uses.
- **Remove this relay** has the node forget it at once, with no code. A machine that used it alone needs
  another, and hears of it at home. The relay on its VPS stays until you [uninstall it](relay.md#undo).
- If the node cannot read one relay's files, that one alone is shut, and the page says why: remove it and
  add it again.
- No relay knows of another. A token of one is good for nothing at the next.
