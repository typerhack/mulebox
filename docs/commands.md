# Commands

`mulebox --help` shows the commands of most days, by what you want to do; `mulebox help all` every one, with
those typed on a node or the VPS apart; `mulebox help <word>` one command, one part (`steer`, `away`) or whatever
has that word; `mulebox <command> --help` its options. `<node>` is a node's ssh name, `<id>` a job's id, which every job gets and every
command prints.

![mulebox --help: the commands of most days under Run jobs, Follow them, Steer the line, Machines, Away from home and Help](images/help-dark.png)

The ones you and your agents use:

## Run jobs

| Command | What it does |
| --- | --- |
| `mulebox init` | write `.mulebox.yml` from the project's own files |
| `mulebox check [job]` | run a job from `.mulebox.yml` (default `check`) on a node; exits with its exit code. `--detach` returns at once with the id, `--again` runs even on files already tested, `--on <node>` on that node alone, `--fewer-tests "<why>"` lets a pass with fewer tests count, `--from-stage <stage>` reruns a failed compose job in its kept containers, `--keep <path>` brings files it made back for `mulebox fetch`, `--shard <name>` runs one shard of a sharded job |
| `mulebox run -- <cmd>` | run any command there, once; `--in <service>` runs it in a compose service, `--bare` without setup and containers, `--take <path>` brings a file it made back |
| `mulebox hold <node> [-- <cmd>]` | hold a node for yourself: it waits in line, then no job starts there until your command ends or Ctrl-C; `--slots N` for part of it, `--for 30m`, `--next` to go first, `--reason` |
| `mulebox release <id>` | let go of a hold |
| `mulebox fetch <id>` | bring the files a job kept (`keep:`, `--keep <path>`) into `.mulebox/files/<id>/` |
| `mulebox warm` | get toolchains, images, caches and installs ready ahead of a job |
| `mulebox doctor` | check the project and the node before sending anything, whether each node reaches the internet too; changes nothing |
| `mulebox contract` | this project's jobs and the rules, written for agents; `--project` the jobs alone, `--new` what changed in the rules since the agent's session read them (`--since <schema>`), `--full` or `--json` every fact |
| `mulebox guide [topic]` | for agents: one topic, such as `trains` or `away`, or an error code; alone, the list of topics |

## Related tests and smart CI

| Command | What it does |
| --- | --- |
| `mulebox check related` | Run the [configured subset](features.md#related-tests) for changed files, falling back to the full job for broad changes. |
| `mulebox gate status` | Show the CI mode, where it came from and whether the workflow asks the node. This is also the default for `mulebox gate`. |
| `mulebox gate on` / `off` / `clear` | Choose smart CI, standard CI or the node default for this project. |
| `mulebox nodes` / `nodes for <job>` | Every node, or every node measured against one job: can it run there, when, and which one the order gives it. `--json`. |
| `mulebox nodes order` | Show or set which node each system's jobs go to first ([Where jobs go](install.md#where-jobs-go)). |
| `mulebox nodes pick` / `suggest` / `approve` / `decline` / `agents` | Pick the node of a waiting job, suggest another order, answer an agent's pick or suggestion, and set what agents may pick. |
| `mulebox mirrors` | Show where jobs pull Docker images from, in order: Docker Hub (`docker.io`) and [mirrors](features.md#docker-mirrors). In a project folder, also that project's own order. |
| `mulebox mirrors add` / `remove` / `move` / `set` / `clear` | Change the list for every node, or with `--project` a project's own list, which goes first. |
| `mulebox light` | Show each node's light place and which jobs are [light](features.md#light-jobs) by what their runs used. `--json`. |
| `mulebox light off` / `on <node>`, `slot` / `auto <job>` | Make an exception: a node without its light place, or a job that always takes a slot (`--project`, `--workflow` for a GitHub job). |
| `mulebox passed [job]` | In [smart CI](features.md#smart-ci), check for a matching full pass. Read the `passed` step output or use `--json` for inspection. |

## Follow jobs

| Command | What it does |
| --- | --- |
| `mulebox queue` | what is running, waiting and recently finished, why a job waits, its place and its start estimate; `--watch` full screen, `--json`; piped, only what runs and waits (`--full` for all) |
| `mulebox status <id>` | one job's state, stage, progress, last line and usual length; when waiting, its place, start estimate and what would bring it forward; an `internet:` line when its node, or the nodes it may go to, do not reach the internet; piped, no stages or usage (`--full` for all) |
| `mulebox status` | with no job: whether mulebox is on or off on this machine, since when and by whom, what of it runs here and its memory; on a dev machine also its node (reachable, on or off, what runs and waits), the relay and away mode; `--json` |
| `mulebox status --bar` | the whole queue's state as JSON for a [desktop's bar](desktop-bar.md): `--follow` a line at each change, `--menu` a tray's menu, `--waybar` Waybar's JSON, `--seen` marks failures seen |
| `mulebox wait <id>` | wait for a job and end with its result and exit code, as `check` would |
| `mulebox events --job <id>` | a job's changes of state as lines, for agents that want to be pinged |
| `mulebox logs <id>` | a job's log; `--summary` gives only the failure summary |
| `mulebox ok <id>` | answer a long job's question: all is well, let it go on |
| `mulebox projects` | every project that has run, with its folder and size on the node |
| `mulebox stats` | how long jobs ran, today, by day and in total; and, with a Docker mirror in the list, what each source of images gave |
| `mulebox history` | finished jobs, newest first, each with its kind: this project's unless `--all`, with `--result`, `--job`, `--search`, `--kind` (gate, related, ordinary, ci, upgrade, hold, or job for every agent job), `--period` (today, yesterday, 7d, 30d, first saying the count) and `--json`; a node too old for `--kind` gate, related, ordinary, upgrade or hold, or for `--period`, is said so with no rows (exit 1) |
| `mulebox usage` | the peak cores and memory each job really used, and a size that fits it |

![mulebox status with no job, on a dev machine: mulebox is on, what runs here, the node with what runs and waits, and the relay](images/status-dark.png)

## Steer the line

| Command | What it does |
| --- | --- |
| `mulebox cancel <id>` | cancel a job |
| `mulebox pause <id>`, `resume <id>` | hold a waiting job, or freeze a running one, and let it go again |
| `mulebox first`, `up`, `down`, `last <id>` | move a waiting job in line; `--code` for a third lift in a row from a dev machine's key |
| `mulebox boost <id>`, `normal <id>` | give a job the machine first (one running job per node, or as many as its `boosts` setting), and end that; `--code` as above, `--json` |
| `mulebox queue rules` | show or set the order of the line: `--mode arrival\|quick\|custom`, levels, aging, fair turns, shortest first, the quick switches; `--code` from a dev machine's key |
| `mulebox project pause`, `resume`, `paused` | hold all of a project's jobs and CI runs for a while; `--reason` says why (required for an agent), and `paused` shows who |
| `mulebox project priority <project> [level]` | a project's level in line: low, normal, high or -3 to 3 |
| `mulebox project clean`, `reset` | remove old branch folders, or a project's whole folder, on every node |
| `mulebox project retire <project>`, `unretire` | take a project you no longer watch out of the everyday lists and free its space (`--yes`; without it, what would go), and bring it back |
| `mulebox project keep <project>` | keep a project's folders, or a branch's, from the automatic cleanup |
| `mulebox storage` | what mulebox holds on each node, and what goes when; `--history` every cleanup, `clean` runs one now |
| `mulebox storage ask --size 30GB --reason "..."` | an agent, with your yes: more space for mulebox on a node |
| `mulebox storage requests`, `approve`, `decline` | answer agents' requests (`--size` for another value, `--note` for the agent) |
| `mulebox storage changes`, `undo <id>` | every setting change with who asked and who confirmed; undo the latest |
| `mulebox agents ask\|allow` | whether an agent's request waits for your yes or applies at once, recorded |

## Machines and setup

| Command | What it does |
| --- | --- |
| `mulebox setup <node>` | install or upgrade mulebox on a node from the dev machine; `--when-idle` waits for running jobs, `--queued` waits its turn in line (`--behind` behind the jobs waiting), `--now` stops them, `--worker-of <coordinator>` adds a worker, `--dev` in dev mode |
| `mulebox off [node]`, `on [node]` | [stop all of mulebox](install.md#turn-mulebox-off-and-on) on this machine, or on a node from a dev machine at home, also over a restart, and start again exactly what was on; a node waits for its running jobs first (`--now` does not), `--reason` says why (required for an agent) |
| `mulebox machine list`, `drain` (or `pause`), `resume`, `remove`, `check` | every node, online or not, resting with the fix, and one that does not reach the internet; stop one taking jobs, bring it back, forget it; run its health checks and internet check now |
| `mulebox machine config <node>` | a node's slots, dev mode, boosts at once, downloads at once (`--downloads`), room kept for its owner and disk settings, applied from its next job |
| `mulebox machine slices on`, `off`, `status` | [job slices](install.md#job-slices-linux-opt-in) on a Linux node, once `setup --slices` installed them |
| `mulebox toolchain install`, `list` | on a node: put a toolchain there ahead of the first job that pins it, and see which it has |
| `mulebox data path <name>` | in a job or a GitHub run on a node: the folder of the newest copy of what `data:` in `.mulebox.yml` keeps fresh; fetches it first when there is none young enough |
| `mulebox data list`, `fetch --project <project> <key>` | on a node: what projects keep fresh, with its age and last failure, and fetch one now |
| `mulebox cache list`, `clear <project>` | on a node: the package caches and their size, and remove a project's |
| `mulebox service status`, `restart`, `stop`, `install`, `logs` | on a node: mulebox's own services, systemd or launchd |
| `mulebox tray on`, `off`, `install`, `status`, `hide`, `show`, `autostart on\|off`, `uninstall` | mulebox's icon in this dev machine's desktop bar, off until you install it ([Linux](desktop-bar-linux.md), [macOS](install.md)) |
| `mulebox tray count [on\|off] [--json]` | whether every machine's icon shows how many jobs run when more than one does; one setting on the node, off at first |
| `mulebox device add`, `list`, `remove` | mulebox's own key on this dev machine, made by `setup`; `remove` cuts it off |
| `mulebox dashboard open` | the dashboard in your browser: at home through an ssh tunnel, away from it through the relay, served by this machine to itself ([away](away.md)) |
| `mulebox dashboard open --relay` | this dev machine's own page at the relay's switch: start or stop the relay on its VPS, also while the node cannot be reached ([away](away.md#always-connected-and-the-relays-switch)) |
| `mulebox dashboard open --ask <id>` | the page with one question alone: a permission a job from away lacks. The job's command names it ([away](away.md#what-you-allow)) |
| `mulebox dashboard password`, `firewall`, `cert` | on the node: sign-in, firewall and HTTPS for `lan` mode; `password --remove` asks for none any more |
| `mulebox dashboard password --ask "<why>"`, `--asked` | from a dev machine, for agents: ask the owner to set the password on the dashboard, and what came of it |
| `mulebox runner register`, `unregister` | add or remove a GitHub Actions runner; `--isolated` for a fresh container per job |
| `mulebox runner add`, `list`, `remove` | on a node: add a runner with a token from GitHub (on stdin), list them, remove one |
| `mulebox runner mode` | on a node: when a runner accepts a job, `listen`, `jit` or `once` ([GitHub runners](github-runners.md#three-modes)) |
| `mulebox runner mirror list`, `reset` | on a node: its copies of isolated runners' repositories, for fast checkouts, and start one again |
| `mulebox runner caches`, `size` | let a runner use a project's package caches; the cores and memory its run counts as |
| `mulebox skill install`, `update`, `status` | the agent skill in your Claude config folders |
| `mulebox feedback guide`, `draft`, `post` | how to report a problem, then report a problem as a GitHub issue, scrubbed of private data first |
| `mulebox version` | this mulebox's version |

## Remote access

[Away from home](away.md) says how to set it up. On the VPS, `sudo mulebox` works once the relay is installed.

| Command | What it does |
| --- | --- |
| `mulebox remote setup` | at home: remote access set up step by step, the root steps as one sudo line for you, then pairing |
| `mulebox remote pair`, `list`, `status`, `revoke` | pair this dev machine at home for remote access, with your authenticator app; see and revoke paired devices |
| `mulebox remote projects` | the projects a device may use from away; adding one asks your code, `--compose-on` allows its compose jobs |
| `mulebox remote add-node` | at home: add a node in another place, which works through the relay ([A node in another place](install.md#a-node-in-another-place)) |
| `mulebox remote nodes on`, `off`, `status` | let your nodes in other places in through the relay, or not, apart from away mode |
| `mulebox remote ask [PROJECT] [--compose]` | from away: the question your user answers to allow a project, or its compose jobs, and the command that opens it (`--json`) |
| `mulebox remote upgrade <version> --code -` | from away: the node upgrades itself to a signed release when idle (`--node`, `--detach`, `--follow <job>`, `--json`) |
| `mulebox away on`, `off`, `status` | from the dev machine, at home: remote access on for a time (`--for 12h`) or until you turn it off (`--always`), the node's gateway and the relay together, with your 2FA code; off at once, with none (away it stops the relay alone); and where it stands; with several relays `--relay <name>` is that one alone, its address said before the code is asked ([more than one](away.md#more-than-one-relay)) |
| `mulebox remote-gateway away on`, `off`, `status`, `nodes`, `limits` | on the node: the gateway's lock alone, for dev machines or for nodes in other places, and the limits per device; turning it on or raising a limit asks your 2FA code |
| `mulebox relay plan`, `install`, `check`, `uninstall` | on your VPS: every change before it is made, then the relay behind its nginx or Caddy; check it end to end ([docs/relay.md](relay.md)) |
| `mulebox relay on`, `off`, `status` | on your VPS, on and off with `sudo`: switch the relay by hand (`on --for 3h`: it stops by itself), and see who is connected |
| `mulebox relay home add`, `list`, `remove` | on your VPS, with `sudo`: the line that lets a node in at the relay, shown once; which nodes it lets in; and shut one out |
| `mulebox relay cloudflare-ips` | on your VPS: bring Cloudflare's address list up to date |

The rest of `mulebox --help` (`rpc`, `worker`, `coordinator`, `runner-hook` and others) is what
mulebox runs on the nodes itself; you do not call those.
