# mulebox for coding agents

This file is written for AI coding agents. A user may tell you: "read mulebox's
docs/agents.md and set this project up" or "use mulebox here". Follow it step by step.
To test mulebox on a project and report back, see [agent-trial.md](agent-trial.md).

mulebox runs a project's builds, type checks, lint and tests on a node (Linux or Mac)
through one queue, instead of on the dev machine you are working on. You keep editing, reading,
searching and using git locally; heavy commands go through `mulebox`.

## 0. Check that mulebox works

    mulebox --version
    mulebox queue

If either fails (command not found, exit code 3 "node unreachable"), **stop and
tell the user**. Do not fall back to running heavy commands locally on your own.

Then read what applies here:

    mulebox contract          # add --json for stable keys

It prints this project's jobs and commands, what stays local, how git fits in, what is
never uploaded, the exit codes and the rules. It needs no network and is generated from
`.mulebox.yml`, so it is always current; if it disagrees with this file, trust it. Outside
a project set up for mulebox it says so, and section 2 is your next step.

If you came here through the mulebox skill: `mulebox contract` says on stderr when an
installed copy of the skill differs from this mulebox's, and its first line gives the contract
schema, which the skill names too. Either way, run `mulebox skill update`, then read the skill
again: the session loaded the old text. Tell the user. `mulebox skill status` and
`mulebox doctor` show the same.

Before a project's first job, and after changing `toolchain`, `needs` or compose files:

    mulebox doctor            # add --json for stable keys

It uploads nothing and creates no job. It validates `.mulebox.yml`, says if the folder is no git
repository with a commit yet, says whether a machine
offers the project's toolchain versions and capabilities (and which versions it has
instead), runs the worker's compose policy on the project's compose files, warns when the machine cannot
connect to a registry the project's images come from, and warns when the client and the
machine run different versions of mulebox. The compose check needs no
Docker and sees only what the files show: not values with variables, and not files named by
`include` or `extends`, so a clean result does not promise the worker will agree. It exits 0
when a job can run, also with warnings, 1 when it would not, 2 without a usable
`.mulebox.yml` or client config, and 3 when the machine is unreachable.

## 1. Everyday use (project already set up)

| You want to | Run |
| --- | --- |
| the project's full gate | `mulebox check` |
| another job from `.mulebox.yml` | `mulebox check <job>` (e.g. `mulebox check test`) |
| leave a long job running and go on working | `mulebox check [job] --detach`, also `mulebox run --detach -- <cmd...>` |
| after a fix, rerun a failed compose job from the stage that failed, in the containers its node kept | `mulebox check [job] --from-stage install\|setup\|command`, also `run` (section 1c) |
| run it on one node only, such as to see it pass there | `mulebox check [job] --on <node>`, also `run` and `warm`; names from `mulebox machine list` |
| follow a job without its log | `mulebox events --job <job-id> --json` |
| see one job's state once | `mulebox status <job-id>` (add `--json`) |
| get a detached job's result | `mulebox wait <job-id>` |
| a one-off command (one test file, one script) | `mulebox run -- <cmd> <args...>` |
| the same inside a compose service | `mulebox run --in <service> -- <cmd> <args...>` |
| the same with no containers, install or setup | `mulebox run --bare -- <cmd> <args...>` |
| change a file on the machine and get it back, such as a lockfile | `mulebox run --take <path> -- <cmd> <args...>`, e.g. `mulebox run --in api --take api/composer.lock -- composer update --no-install vendor/pkg` |
| bring back files a job made (a report, screenshots, a build) | `keep:` in `.mulebox.yml` or `--keep <path>`, then `mulebox fetch <job-id>` (section 1d) |
| see how this project works with mulebox | `mulebox contract` |
| check the project and the machine before submitting anything | `mulebox doctor` |
| see the queue | `mulebox queue`; `--json` gives every job with its place and why it waits; finished jobs are today's after the node's first boot of the day, `mulebox history` has the rest |
| past results, such as the last pass on main | `mulebox history` (this project; `--all`, `--result`, `--job`, `--search`, `--json`) |
| one JSON object at the end instead of text | `--json` on `check`, `run`, `wait`, `cancel`, `ok`, `fetch`, `hold` and `logs`: output on stderr, then `{"exit", "notices", ...the result}` on stdout |
| hold a node for your user, only when they ask (a benchmark, a look by hand) | `mulebox hold <node> --reason "<why>" -- <cmd>` (`--reason` is required for an agent); no job starts there until it ends. With no command, until Ctrl-C or `mulebox release <job-id>`, at most `--for` (2h) |
| ask for more disk space for mulebox, only with your user's yes | `mulebox storage ask --size <size> --reason "<why>"`; the owner answers on the dashboard, and your next command tells you |
| a node in dev mode, being set up | it takes only jobs sent with `--on <node>`; use that only when your user asks |
| list every project that has run on this node | `mulebox projects` |
| open the web dashboard (for a person; holds a tunnel until Ctrl-C). `check`, `queue`, `status` and `doctor` print its address when the machine has one on the LAN: pass it to the user | `mulebox dashboard open` |
| read a job's log again | `mulebox logs <job-id>`; old logs expire on the node, and it says so when one has (`mulebox status <job-id>` still has the result) |
| see why a job failed, without its whole log | `mulebox logs <job-id> --summary` |
| stop a job | `mulebox cancel <job-id>` (Ctrl-C on a running `check` also cancels) |
| see which dev machines are paired for remote access, and this one's trust | `mulebox remote list`, `mulebox remote status` (both `--json`); alone, any time |
| revoke a paired device (a lost or stolen dev machine) | `mulebox remote revoke <name>`: lowers exposure, so no code and no person needed |
| work away from home | nothing to do: on a paired dev machine, a node that does not answer at home is reached through the relay by itself (stderr says "going through the relay"), for `check`, `run`, `wait`, `status`, `logs`, `events`, `ok`, `cancel`, `fetch` (its own jobs' files) and reading `queue`, `history` and `projects`; steering the line, `hold`, project and queue settings, `stats`, `usage`, `storage` and the owner's commands work at home only (`remote.not_allowed`). `MULEBOX_ROUTE=ssh` or `relay` forces a way |
| pair this dev machine for remote access | only your user: `mulebox remote pair` at home, at a terminal, with their authenticator app. Never ask them for a 2FA code unless they want that action; a code given for one action (`--code`) is for that one |
| see or switch away mode (remote access on for a time) | at home: `mulebox away status --json` alone; `mulebox away off` alone, any time (it lowers exposure; from away it stops the relay and passes, the node's lock ending at its time); `mulebox away on --for 12h` only when your user wants it on, with their code. Setting remote access up: [install.md, Remote access, in order](install.md#remote-access-in-order) |

- The job's output arrives on stdout as if it ran locally; mulebox's own status lines go to
  stderr and start with `mulebox:`.
- A failed job ends with a short summary on stderr: the failed stage if known, the exit
  code, and its last lines without progress output and container logs. Earlier lines that read
  as the failure, up to 6, stand above them, before a `[...]` line: a test runner's stack and
  totals can fill the last lines. It is the last thing
  printed, after the container logs, so the end of the output is where the error is. Read that
  first; open the full log only if it is not enough.
- `--take <path>` (repeat it for more files) copies a file back into your project once the
  command passed, written in place. Paths are relative to the folder with `.mulebox.yml`. It
  waits, so not with `--detach`; it never brings back a file mulebox never sends (`.env`, keys,
  `exclude:`); a file the command did not leave is named, and the exit code is then 1. Use it for
  lockfiles a package manager rewrites, rather than running the package manager locally.
- The exit code is the job's exit code. mulebox's own codes:

| Code | Meaning | What to do |
| --- | --- | --- |
| 0 / job's code | the job ran; read its output like a local run | fix the code if it failed |
| 2 | config or usage error (`.mulebox.yml`, not in a git worktree, no commit yet) | fix the config |
| 3 | node unreachable, or the live view lost the connection | tell the user; if a job id was printed, `mulebox wait <id>` later |
| 4 | the node refused the request, for example no machine offers what `needs` asks for | read the message; tell the user |
| 5 | the job could not start (toolchain would not install, compose file refused, images out of reach on the network), so no project code ran | not a failed check: read the reason in the log; `mulebox doctor` checks most causes. A fault of the node's own already sent it back in line once; `mulebox machine list` shows what is wrong there and the fix |
| 8 | the command passed, but did not prove its tests ran: a runner ran none, or fewer than the last pass on the branch, else the default branch (section 1b) | a real failure: fix the tests; if they were removed on purpose, `mulebox check --fewer-tests "<why>"` |
| 75 | the job was interrupted on the node (restart, crash) | run it again once |
| 76 | `stopped: stuck`: it did nothing and nobody answered its question (section 1a) | not a failed check, it says nothing about the code: run it again and watch it |
| 124 | the job hit a hard `timeout_min`, which only a node older than 0.37 applies | look for a hang; a current machine sends check-ins instead |
| 130 | cancelled | - |

- **Errors say their code and a fix.** When mulebox itself cannot do what was asked, it prints
  two lines on stderr, `mulebox: error [<code>]: <message>` and `mulebox: fix: <what to do>`,
  and exits with the code above. Do the fix, or tell the user when it is theirs (the node is
  off, a node to set up), before running the command again. A command given `--json` prints
  the same on stdout too: `{"error": {"code", "message", "fix", "exit"}}`. A fix names the
  command where one exists; the message may give a closer fix than the table's default. Codes
  are never renamed; `mulebox contract` lists them as `errors` (common/error_codes.py). A job
  that could not start (exit 5) ends its log the same way, `mulebox: the job could not start:
  [<code>] ...` and a `mulebox: fix:` line, and the failure summary keeps both.

| Error code | Exit | Meaning | Default fix |
| --- | --- | --- | --- |
| `config.missing` | 2 | no .mulebox.yml here or in a folder above | `mulebox init` writes one for this project |
| `config.invalid` | 2 | .mulebox.yml is not valid | correct the key the message names; `mulebox doctor` checks the whole file |
| `config.client` | 2 | this dev machine's client.toml is missing or not valid | `mulebox setup <host>` writes it; or correct the key the message names |
| `usage.invalid` | 2 | the command was not used as it can be | `mulebox <command> --help` shows how |
| `project.snapshot` | 2 | the worktree could not be packed for the node | run it in the project's git worktree, after its first commit |
| `project.not_git` | 2 | the folder is not in a git worktree | run it in the project's git checkout |
| `project.no_commit` | 2 | the repository has no commit yet | commit once, then run it again |
| `project.too_large` | 2 | the worktree is over the node's upload limit | leave build output and data out of git (.gitignore), or name them in `exclude:` |
| `node.unreachable` | 3 | the node did not answer; the job was not run | `mulebox doctor`, then ask your user to check that the node is on and reachable |
| `node.timeout` | 3 | the node took too long to answer | run it again; if it keeps happening, `mulebox doctor` |
| `node.connection_lost` | 3 | the live view lost the node; the job goes on there | `mulebox wait <job-id>` gets its result |
| `node.protocol` | 4 | the node's answer could not be read | `mulebox doctor` compares the versions; `mulebox setup <host>` brings the node up |
| `node.refused` | 4 | the node refused the request | read the message; if it is not clear, tell your user |
| `node.too_old` | 4 | the node's mulebox is too old for what was asked | `mulebox setup <host>` upgrades it to this dev machine's mulebox |
| `node.internal` | 4 | the node failed on the request | run it again once; if it fails again, `mulebox feedback guide` |
| `request.invalid` | 4 | the node found the request not valid | `mulebox <command> --help`; if the command is right, `mulebox feedback guide` |
| `request.not_found` | 4 | what the request names does not exist on the node | check the name: `mulebox queue` lists jobs, `mulebox machine list` nodes, `mulebox projects` projects |
| `request.conflict` | 4 | the request does not fit the state it found | `mulebox queue` shows the state now; try again once it changed |
| `request.too_large` | 4 | the request is over the node's size limit | send less: fewer or smaller files |
| `job.not_found` | 4 | the node has no job with that id | `mulebox queue` lists the jobs; an id is printed by `check --detach` |
| `job.no_files` | 4 | the job has no kept files to fetch | name them with `keep:` in .mulebox.yml or `--keep <path>`, then run the job again; kept files stay 7 days (`files_days`) |
| `job.no_node` | 4 | no node offers what the job needs, so it would wait forever | `mulebox doctor` shows what each node offers; change `needs:`, or ask your user to set a node up for it |
| `job.too_big` | 4 | no node has room for the job's `size:` | lower `size:` in .mulebox.yml; `mulebox machine list` shows each node's cores |
| `node.unknown` | 4 | no node has that name | `mulebox machine list` names the nodes |
| `setup.failed` | 1 | setting up or upgrading the node did not finish | fix what the message names and run the same `mulebox setup` again |
| `feedback.failed` | 2 | the feedback draft or post could not be made | read the message; `mulebox feedback guide` has the steps |
| `start.failed` | 5 | the node could not start the job; no project code ran | run it again; if it fails the same way, `mulebox machine check <node>` |
| `toolchain.failed` | 5 | a pinned toolchain is missing or would not install | pin a version the node has (the log lists them), or check that the version exists |
| `compose.refused` | 5 | the node refuses something in the compose files | `mulebox doctor` shows what the node refuses; change the compose files |
| `docker.failed` | 5 | a Docker command failed on the node | `mulebox machine check <node>`; if Docker is down, ask your user to start it there |
| `images.unreachable` | 5 | the node could not fetch an image over the network | ask your user to check the node's network; `mulebox doctor` checks the registries |
| `install.failed` | 5 | the project's `install:` failed, so its code did not run | read the install output above it; fix the lockfile or the `install:` line |
| `xcode.missing` | 5 | the Xcode a job pins is not on the Mac node | `mulebox doctor` lists each Mac's Xcodes; pin one of them with `xcode:` |
| `simulator.missing` | 5 | no simulator runtime the job asks for is on the node | `mulebox doctor` lists the runtimes; pin one of them |
| `download.failed` | 5 | a download the job needs failed | run it again; if it repeats, ask your user to check the node's network |
| `job.spec` | 5 | the node could not use the job's settings | `mulebox doctor` checks .mulebox.yml against the node |
| `job.workspace` | 5 | the node could not set up the job's folder | run it again; if it repeats, `mulebox machine check <node>` |
| `job.executor` | 5 | the node could not start the job's process | `mulebox machine check <node>`; ask your user for `mulebox service logs worker` there |
| `node.config` | 2 | this node's node.toml is missing or not valid | correct the key the message names in node.toml; `mulebox setup <host>` from a dev machine writes it |
| `node.store` | 2 | the coordinator's store could not be opened | `mulebox service status` on the node; `mulebox setup <host>` from a dev machine on the newest mulebox installs or upgrades it |
| `node.unsafe_path` | 1 | mulebox refused a path outside its roots or unsafe to touch | nothing to force: mulebox only writes inside its roots; `mulebox feedback guide` if a path of its own was refused |
| `service.failed` | 1 | a mulebox service could not be installed or controlled | `mulebox service status` and `mulebox service logs <name>` show why |
| `worker.link` | 1 | the worker could not reach its coordinator | check `coordinator` in node.toml and that `ssh <coordinator>` works from this node |
| `worker.key_refused` | 2 | a worker key asked for something it may not do | a worker key runs only `mulebox rpc`; set the worker up again with `mulebox setup <worker> --worker-of <coordinator>` |
| `worker.key_invalid` | 2 | the worker's name or public key is not valid | give its name and one ssh public key line (`ssh-ed25519 AAAA...`) on stdin |
| `device.key_refused` | 2 | a dev machine's device key asked for something it may not do | a device key runs only mulebox's requests; an owner's request takes the owner's own ssh login, which mulebox's owner commands use by themselves |
| `device.key_invalid` | 2 | the device's name or public key is not valid | `mulebox device add` on the dev machine makes and sends both |
| `remote.not_installed` | 2 | mulebox-link (dev machine) or mulebox-gateway (node) is not installed | for the owner: `mulebox setup <node>` installs both; docs/install.md, Pairing a dev machine, says what it needs |
| `remote.store` | 1 | the gateway's store on the node is missing, unsafe or cannot be run as its user | for the owner: the one sudo step in docs/install.md, Pairing a dev machine, makes the gateway's user, store and rule |
| `remote.internal` | 1 | the gateway failed in a way it did not expect | run it again once; if it fails again, `mulebox feedback guide` |
| `remote.request_invalid` | 4 | the gateway could not read the request | `mulebox doctor`: the dev machine and the node must be on the same mulebox |
| `remote.device_invalid` | 4 | the device's name, key or projects are not valid, or its key is paired under another name | `mulebox remote pair` again; `--name` takes letters, digits, dots, dashes and underscores |
| `remote.not_paired` | 4 | no paired device has that name or key | `mulebox remote list` shows the paired devices; pairing needs your user, at home |
| `remote.revoked` | 4 | the device was revoked | ask your user to pair it again at home with `mulebox remote pair` |
| `remote.trust_expired` | 4 | the device's trust ran out (30 days unused or 90 in all) | ask your user to pair it again at home with `mulebox remote pair` |
| `remote.two_factor_unset` | 2 | 2FA is not set up on the node, so no dev machine can pair yet | for the owner: the last line of the one sudo step in docs/install.md, Pairing a dev machine (`mulebox-gateway ... init`), sets it up at the node's terminal |
| `remote.code_needed` | 4 | this needs your user: a 2FA code, or the QR code at a terminal | ask your user only if they want this done; they run `mulebox remote pair` themselves, or give you one code for this one action (`--code`) |
| `remote.relay_switch` | 1 | the relay on the VPS could not be switched by `mulebox away` | for your user: `sudo "$(command -v mulebox)" relay install` again on the VPS writes the rule that lets `mulebox away` switch it with no password; `mulebox relay check <name> --vps <vps>` says what else is wrong |
| `remote.vps_unknown` | 2 | `mulebox away` does not know the VPS of the relay | give its ssh name once: `mulebox away on --vps <ssh name>` |
| `remote.code_wrong` | 4 | the 2FA code was wrong or already used | ask your user for the code the app shows now; a code works once, for its 30 s |
| `remote.code_locked` | 4 | too many wrong 2FA codes: none is taken for 15 minutes | wait the time the message gives; `mulebox remote list` works meanwhile |
| `remote.pairing_expired` | 4 | no pairing waits for a code (10 minutes passed, or another began) | `mulebox remote pair` again |
| `remote.not_allowed` | 4 | this is not open from away: only job requests of the device's own projects are (docs/design.md, What a device may do) | run it at home, where the dev machine reaches the node over ssh |
| `remote.project_not_allowed` | 4 | this device may not use that project from away | a device uses from away the projects it ran at home; run it at home, or ask your user to pair it again at home after that project ran there |
| `remote.apple_refused` | 4 | a job sent from away cannot run on macOS: a Mac has no container to wall it off from the home network | run it at home, where the dev machine reaches the node over ssh |
| `remote.compose_refused` | 4 | a compose job cannot be sent from away yet: its services use the node's Docker engine, which reaches the home network | run it at home, or send from away a job of the project without `compose:` |
| `remote.limit` | 4 | this device is at one of its limits from away (sessions, uploads at once, watch streams or queued jobs) | wait for one of its jobs or streams to end; for the owner: `mulebox remote-gateway limits` on the node shows and changes them |
| `remote.away_off` | 3 | away mode is off, so the node holds no connection to the relay | ask your user: away mode is turned on at home (`mulebox remote-gateway away on` on the node) |
| `remote.session_ended` | 3 | the session reached its longest time (24 hours) | run the command again: it opens a new session |
| `remote.session` | 3 | the session with the node broke: its inner TLS failed or the connection was cut | run the command again; if it fails each time, the relay or a network on the way changes the bytes, and nothing reaches the node |
| `remote.entry_down` | 1 | the gateway could not reach the coordinator on the node | for the owner: `mulebox service status` on the node, then `mulebox service restart coordinator`; its service holds the remote entry in /var/lib/mulebox-remote (docs/install.md, The gateway's service) |
| `relay.unreachable` | 3 | the relay did not answer, or its address is not valid | check this network reaches the relay's address (`mulebox remote status`), then again |
| `relay.refused` | 3 | the relay refused the connection (over its limits, or not accepted by the node) | wait a minute and run it again |
| `relay.not_root` | 2 | this relay command changes the VPS and needs root | for the owner, on the VPS: `sudo "$(command -v mulebox)" relay <command> ...` |
| `relay.unsupported` | 2 | the relay runs on a Linux VPS with systemd | use a Linux VPS with systemd (docs/relay.md) |
| `relay.web_server` | 2 | no single web server (nginx or Caddy) serves the VPS's ports 80 and 443, or its configuration fails its own check | `--web-server nginx` or `--web-server caddy` names it; mulebox installs none |
| `relay.name_taken` | 4 | another site of the web server already serves the relay's name | give the relay a name of its own, such as a new subdomain |
| `relay.conflict` | 4 | a file mulebox did not write is where install would write | move that file away if it is not needed, or add the site by hand from `mulebox relay plan --print` |
| `relay.dns` | 4 | the relay's name has no DNS record, or points elsewhere | for the owner: an A record for the name to the VPS (docs/relay.md), then `mulebox relay plan` again |
| `relay.plan_changed` | 4 | the VPS changed since the plan given to install was made | `mulebox relay plan` again, read it, then `install --expect <its digest>` |
| `relay.check` | 1 | a check of `mulebox relay check` failed | each failed check names its own fix; `mulebox relay check` again after it |
| `relay.name` | 2 | the relay's name is not a domain name, or no public address was found to make one | give `--name m.example.com`, or `--ip <the VPS's public IPv4>` for a name under sslip.io |
| `relay.not_installed` | 2 | the relay is not installed on this machine | for the owner, on the VPS: `mulebox relay install`; docs/relay.md |
| `relay.config` | 2 | the relay's settings file is not valid | correct the key the message names in /etc/mulebox-relay/relay.json; `mulebox-relay check` checks it |
| `relay.web_check` | 1 | the web server's own check refused the relay's site; every change was put back | read the web server's message; `sudo nginx -t` or `caddy validate --config /etc/caddy/Caddyfile` shows it again |
| `relay.certificate` | 1 | the relay's certificate could not be had | check that the name's DNS record points at the VPS and port 80 reaches it; or give `--cert` and `--key` (docs/relay.md) |
| `relay.home` | 4 | no home has that name, or one has it already | `mulebox relay home list` shows the homes; `--replace` gives one a new token |
| `relay.state` | 1 | the relay's folder or homes file is missing or unsafe | for the owner: `mulebox relay install` again makes /var/lib/mulebox-relay (mode 700, the relay's user) |
| `relay.listen` | 1 | the relay could not listen on its address | another program holds the port: give `mulebox relay install --port <port>` |
| `relay.failed` | 1 | a step of the relay's install or service failed | read the message; `mulebox relay status` and `journalctl -u mulebox-relay` on the VPS show the relay's state |
| `dashboard.lan` | 2 | the dashboard's LAN mode is not ready | set `lan_range` and `lan_address` under [dashboard] in node.toml |
| `dashboard.listen` | 1 | the dashboard could not listen on its address | the service tries again by itself; if it keeps failing, another program holds the port: `mulebox service logs dashboard` |
| `runner.usage` | 2 | the runner command was not used as it can be | `mulebox runner <command> --help` shows how |
| `runner.failed` | 1 | a runner operation failed on the node | `mulebox runner list`; `mulebox service logs worker` on the node shows why |
| `runner.download` | 1 | the GitHub runner could not be downloaded or checked | run it again; if it repeats, ask your user to check the node's network |
| `runner.place` | 1 | an isolated runner's container could not be made or run | `mulebox machine check <node>`; Docker must answer on the node |
| `runner.refused_run` | 1 | the runner refused a run not from its own accounts | nothing on this runner: such a run belongs on GitHub's machines |
| `github.failed` | 4 | `gh` or GitHub refused or could not answer | `gh auth status` shows the login; the account must be an admin of the repository |
| `hook.failed` | 1 | a runner hook could not hold a build slot | re-run the job on GitHub; `mulebox service logs worker` on the node shows why |
| `hook.refused` | 1 | the coordinator refused the runner's slot | `mulebox queue` and `mulebox machine list` show what the node holds; re-run the job |
| `hook.ended` | 1 | the runner's reservation ended before it got a slot | re-run the job on GitHub; `mulebox queue` shows what ended it |
| `hook.timeout` | 1 | the runner waited too long for a build slot | `mulebox queue` shows what holds the slots; raise MULEBOX_HOOK_TIMEOUT_MIN if it should wait longer |
| `mulebox.internal` | 1 | mulebox failed in a way it did not expect | run it again with MULEBOX_DEBUG=1 for the trace, then `mulebox feedback guide` |

- **Where a job runs.** Nodes take jobs from the line by themselves: one that offers what the
  job needs and has a free slot, the better-ranked first (`priority` in node.toml), then the node
  that ran the branch's last job, as it has the project's folder and dependencies set up, then
  the one with more free slots; each waits for that one a few seconds at most. To see a job pass
  on one node, `--on <node>` (`check`, `run`, `warm`) sends it there alone: it waits for that
  node, is refused at once if no node has that name or it lacks what the job needs (exit 4), and
  only a result from that node counts as already tested.
- **Long jobs run detached.** `mulebox check --detach` uploads the snapshot, prints the job
  id on stdout and exits; the upload has to finish first, the queueing does not. No job depends
  on your session: one whose client went away, attached or not, runs to its end, and its result
  waits for you. `mulebox wait <job-id>` returns what an attached
  `check` would have: the same log on stdout, the same failure summary and the same exit
  code, whenever you ask, also after the job ended. From the project it also gives the stale
  warning. Ctrl-C on `wait` stops the waiting, not the job. A dead node still ends it
  `interrupted`, and `mulebox cancel` still stops it. If you no longer want it, cancel it.
- **Watching a job.** `mulebox events --job <job-id> --json` prints one JSON line per state
  change, with no log text but for `last_line` in a `check_in`, and exits when the job ends, with the job's exit code. A dropped
  connection is resumed for 30 minutes with nothing repeated and the final line kept; if it
  gives up (exit 3), run it again, a finished job still gives its result. In Claude Code, the
  Monitor tool can follow this command, so each line reaches you while you do other work.

```json
{"estimate_s": 214.0, "event": "queued", "job_id": "job-...", "position": 2, "running_ahead": ["job-..."], "state": "queued", "v": 1, "waiting_for": null}
{"event": "started", "job_id": "job-...", "machine": "build-1", "state": "running", "v": 1}
{"cpu_pct": 212.5, "elapsed_s": 1800.2, "event": "check_in", "idle_s": 4.1, "job_id": "job-...", "net_kib_s": 0.3, "number": 1, "output_idle_s": 41.0, "last_line": "Compiling app", "stage": "command", "state": "running", "v": 1}
{"done": 136, "event": "progress", "job_id": "job-...", "number": 4, "pct": 40, "runner": "cargo", "source": "tests", "state": "running", "text": "about 40% (cargo: 136 tests so far of the 340 its last pass ran)", "total": 340, "v": 1, "whole": 52}
{"event": "stuck", "job_id": "job-...", "last_line": "Running migrations...", "limit_s": 120.0, "number": 1, "quiet_s": 190.0, "since": 1763201000.0, "stage": "command", "state": "running", "text": "Looks stuck: no output, no CPU and no data moving for 3m 10s in stage command. Last line: \"Running migrations...\".", "v": 1, "verdict": "stuck"}
{"duration_s": 212.4, "event": "finished", "exit_code": 2, "job_id": "job-...", "outcome": "failed", "stage": "setup", "state": "finished", "stop_reason": null, "v": 1}
```

  `branch_busy` names the job holding this job's branch: a branch runs one job at a time, and
  other branches run beside it, so use a branch per task to work in parallel.
  `waiting_for` is set only when nothing can run the job; a job simply in line has `running_ahead`,
  the jobs on the machines now. When every node for it rests (design.md, A node that rests),
  `waiting_for` says what is wrong on each and the fix, such as "build-1 is resting: 1.2 GB free
  ...; free space on build-1: `mulebox storage clean` ...": send the job `--on` another node that
  offers what it needs if there is one, tell the user the rest (the fix is theirs), and after a fix run
  `mulebox machine check <node>`, so the node takes the job at once. A job its node could not set
  up goes back in line once by itself, with a line in its log; that is not your code.
  `estimate_s` needs 3 past passed runs. A `stage` event comes as the job enters each stage. Ignore events and keys you do not know. In `finished`, `stage`
  is where a job that ended badly failed, null when that is not known. `exit_code` is the code
  the command exits with (5 could not start, 76 stopped, 124 for a hard timeout, 130 cancelled,
  75 interrupted). `outcome` can be `stopped`, then `stop_reason` says why. `finished` also has
  `tests` (what ran, test proof) and `keep` and `files` (for `mulebox fetch`) when the job has
  them. A waiting reason or fix after "for the owner:" is the owner's to do: tell the user. Questions are in
  section 1a. `mulebox status <job-id>` answers once and exits 0 whatever the job did.
- mulebox uploads a snapshot of your worktree: tracked and untracked files that git does
  not ignore. Secret files are never uploaded (`.env*`, `.envrc`, `.netrc`, `.npmrc`,
  `.git-credentials`, `.pypirc`, `.ssh/`, `.aws/`, `.secret/`, `secrets/`, `*.pem`, `*.key`,
  `*.p12`, `*.pfx`, ssh keys). If a job needs a value from such a
  file, give it a throwaway value in `.mulebox.yml` `env:` instead. The exception is a
  template tracked in git (`.env.example`, `.env.sample`, `.env.template`, `.env.dist`),
  which is uploaded so `setup` can build `.env` from it. Keep real values out of templates.
- If you edit files while a job runs, mulebox prints a "stale" warning at the end: the
  result belongs to the snapshot, not to your current files. Run it again. Paths in
  `ignore_changes:` (same patterns as `exclude:`) are still sent but do not count: an edit
  there, such as a changelog line, keeps the result, and `check` gives it back without a rerun.
  List only files no job reads: a test that reads a listed file would pass on old content.
- Jobs wait in one queue shared by every project and by GitHub Actions. Waiting is normal;
  do not cancel and resubmit to "speed it up". While queued, `check` prints its position and,
  once a job has at least 3 passed runs with stage rows, an estimate of how long it runs once
  started (the median of its last 20 with the same command). There is no estimate of the time in line. At position 2 or later,
  or for a job that usually takes 5 minutes or more, it suggests `--detach` for next time. A
  line such as
  `queued, position 1; waiting: no node for this job is online` is different:
  nothing will start until a person fixes it, so tell the user. The owner may have set order
  rules (a project's or a branch's level, fair turns, shortest first) or moved a job by hand;
  then `mulebox status`
  and `mulebox queue` add a `place:` line, and `--json` `place_reason` and `order`, saying why
  the job is where it is. The rules are the owner's: do not change them to get ahead.

A job goes through stages: `toolchain` (only when it installs a pinned one), `prepare`, `environment`, `images`, `services`, `install`, `setup`,
`command`, `cleanup`. `mulebox status <job-id>` shows them; with `--json`, `steps` has when each started
and ended, its exit code and the last line of a failed one. The first four need no action
from a project. `usual` is what earlier passed runs of this job with this command took, whole and per
stage, or nothing if there is no history yet. A run that lost its connection while fetching does not count. Say "usually about 4 min" if that helps. It is
not progress, so never turn it into a percentage. Once a job has ended badly, the reply, the
failure summary and the `finished` event name the failed stage.

Image pull progress is summarised, so a quiet log during a pull is normal (section 2a).

A node keeps a job's log for 30 days unless its owner chose otherwise. After that
`mulebox logs <id>` says the log has expired, and the job's result and stages remain.

The coordinator and the workers must be upgraded together: stage rows, toolchain reports and
detached jobs need both. If `mulebox doctor` reports different versions, tell the user.

## 1a. Time limits

No job has a time limit. A job that is working finishes, however long it takes, whether anyone
is there or not.

- **`timeout_min` is a question, not a limit.** Every `timeout_min` of a running job (default 30),
  `mulebox events` prints a `check_in` event, and an attached `check` or `wait` prints the same:
  elapsed time, stage, seconds since the last output and that line, the job's own CPU, and the
  machine's CPU and network, null when they cannot be read, and its progress where something
  tells (below).
- **Progress.** While a job runs, `progress` in `mulebox status --json`'s `activity`, the
  check-ins and a `progress` event at each tenth gives `pct` and `source`: `counter` is the test
  runner's own count (pytest's `[ 45%]`, Playwright's `[120/340]`); `tests` the tests seen against
  the last passing run; `stages` the stages against their usual length. The last two are
  estimates and say so in `text`. `whole`, when there, is the whole job's share (an estimate, from
  at least 3 passed runs; null without them), which the dashboard shows; `pct` stays the figure of
  its source. Quote `text` to your user as it is. No `progress` means nothing tells (no runner's
  count, no last pass, fewer than 3 passed runs): that is normal, and you never make up a
  percentage from `usual` or the time so far. An estimate never says 100% while the job runs.
- **Answer it.** `mulebox ok <job-id>` says the job is fine, and `mulebox cancel <job-id>` stops
  it. `mulebox status <job-id>` shows the same at any time.
- **Only a stuck job stops.** That takes both: its question unanswered for one more
  `timeout_min`, and no activity for that long, or for 15 minutes if that is shorter
  (`unattended_idle_min` in `node.toml`). So with the default it is asked at 30 minutes and stopped
  at 60; with `timeout_min: 1`, at 1 and 2. It then shows `stopped: stuck`
  and exits 76, which is not a failed check: it says nothing about the code.
- **Activity** is the job's, not the machine's: new output, its own processes using at least 1% of
  a core or reading and writing 4 KiB/s (sockets too, so a slow download counts; not on a Mac
  node), its compose services using at least a tenth of a core together, or their traffic
  reaching 4 KiB/s. A `docker run` or `docker build` of the job's own is seen only through its
  output. While a job cannot be measured, and during `images`, nothing counts as idle; such a job
  stops only after 24 hours with its question unanswered (`unattended_max_hours`).
- **A job that looks stuck is said early.** Once a running job has done nothing for
  `stuck_after_min` (2; `[limits]` in the coordinator's `node.toml`, and a project may set more in
  `.mulebox.yml`, for all jobs or one), it gets a verdict with its evidence: `slow` (only a slow
  download or a trickle of data moves), `waiting` (its last line says it waits, such as a retry;
  `stuck` after five times the limit), `asking` (its last line wants input, which a job never
  gets) or `stuck`. `mulebox events` prints a `stuck` event, an attached `check` or `wait` a
  warning, and `mulebox status` a line; `moving` says it works again. It stops nothing. For
  `asking` and `stuck`, read `mulebox logs <job-id>`, then cancel it or keep waiting; never send
  the same job again while it runs.
- **A queued job is never stopped, and a job goes on if its client goes away**, however that
  happens. Ctrl-C and `mulebox cancel` stop it.
- **Three ways to wait:** follow it (`mulebox check`, or `mulebox events --job <job-id> --json`), be
  pinged when it ends (`mulebox check --detach`, then `mulebox wait <job-id>` as a background
  command), or check later (`mulebox status <job-id>`).
- **Results wait for you.** A job that finished with nobody following is reported once, on stderr,
  by your next `mulebox` command in the project, so `--json` output stays clean. Do not retest.
- **`mulebox check` does not repeat itself.** On the same files, uncommitted changes included,
  and the same settings, it gives the result of the last 24 hours with its exit code, or joins
  the same job if it is queued or running. A cancelled or stopped job does not count, nor does a failure from before a mulebox upgrade, which may have been a fault in mulebox. `--again`
  forces a run.
- **GitHub runner reservations** are not touched by any of this: GitHub owns those jobs.

## 1b. Proof that tests ran

A pass counts only if its log shows its tests ran. When a job ends, the node reads the summary
lines of pytest, vitest, jest, Pest, PHPUnit, cargo, mocha, Playwright, XCTest, Swift Testing and
`go test -v`, and keeps the counts with the job, for every outcome.

- **None ran.** A pass where a runner said it ran no test (pytest's `no tests ran`, a filter that
  matched nothing) fails with exit 8.
- **Fewer than before.** A pass where a runner ran fewer tests than the last pass of the same job
  on the same branch, or on the default branch for a branch with no pass yet, fails with exit 8.
  More tests, or a runner new to the job, are fine.
- **On purpose.** `mulebox check --fewer-tests "<why>"` lets this one run pass with fewer, and
  keeps the reason with the job, where the user sees it. It always runs the job again.
- **No summary.** A job whose log shows no runner's summary (a build, lint, a runner mulebox does
  not read) is not checked. `tests: required` fails such a pass with exit 8 too.
- **Off.** `tests: false`, on the project or on one job, turns all of it off.
- `mulebox run` is held only to "none ran", as its command changes from run to run. `mulebox warm`
  and GitHub runs are not counted.

The end line of a job says how many ran (`38 tests ran (pytest 38)`), and on exit 8 what it was
compared with and what to do; `mulebox status --json` and `events` give them as `tests`. The
command's own exit code stays there as `tests.command_exit`.

## 1c. Rerun from the failed stage

A compose job that failed in `install`, `setup` or its command keeps its containers, network,
ports and job folder on its node for `keep_failed_min` minutes (15 by default, a node setting),
holding no slot; their memory counts as used. Its failure summary says so and gives the command:

    its containers are kept on build-1 for 15 min: after a fix, `mulebox check --from-stage command` reruns it from command, with no new images, services or stages before it

- **`mulebox check --from-stage <stage>`** (also `mulebox run --from-stage`) takes over the last
  kept job of the same project, job name and branch, on the node that keeps it. `<stage>` is
  `install`, `setup` or `command`: `setup` skips `install`, `command` skips both. The new files go
  into the branch's folder as for any job. It always runs: it never gives back an earlier result.
- **From the start, with a note**, when nothing is kept (its time is up, another job of the
  branch started, the node restarted), when the compose files, a Dockerfile they build, a
  lockfile, `setup`, `install`, the toolchain or `env:` changed, or when a kept container
  stopped. The client and the log say why; the job still gives a result.
- **What a rerun sees.** Containers that run the project's code from a mount see the new code.
  A service that copies the code into its image at build time still runs the old code: use a
  plain `mulebox check` for it.
- **A quick check, not the last word.** A rerun's pass counts as a result of its files, but
  `github_status` posts nothing for it, `check` does not give it back later, and `usual` does
  not count it. Finish with a plain `mulebox check` before telling the user a change passes.
- Not kept: a job that passed, could not start (exit 5), was cancelled, interrupted or stopped
  stuck, failed before its containers were up, was passed but turned into exit 8 by its test
  counts, or runs with `isolation: container`.

## 1d. Files back

Files a job makes on the node, such as a coverage report, Playwright's report and screenshots,
or a build, come back when you name them:

    keep: [coverage/, playwright-report/, test-results/**/*.png]   # every job
    jobs:
      e2e:
        run: npx playwright test
        keep: [playwright-report/, test-results/]                  # this job's own list

- An entry is a file, a folder (with or without `/`) or a pattern, relative to the folder with
  `.mulebox.yml`: `*` stays inside one folder, `**` reaches any depth. At most 20; nothing
  outside the project, nothing under `.mulebox/`. `--keep <path>` on `check` or `run` adds one
  for that run (repeat it for more).
- They are kept on every outcome, passed or failed, once the job's command ran. Links are named
  and never followed. Up to the node's `keep_files_max` (200 MB a job): past it the smallest go
  in first and the rest are named. What matched nothing is named too.
- The job's end says what was kept and gives the command:

      3 files kept (2.1 MB), 1 left out: mulebox fetch job-01J...

- **`mulebox fetch <job-id>`** puts them in `.mulebox/files/<job-id>/` in the project, by their
  project paths; fetching again replaces that folder, never more. mulebox makes `.mulebox/`
  with a `.gitignore` of `*`, and snapshots never send it. `-o <dir>` puts them in
  `<dir>/<job-id>/`. The node keeps them `files_days` (7) days; then `fetch` exits 4 with
  `job.no_files`.
- `--take` is the other way back, for a file you keep in the project such as a lockfile: it
  writes it in place, and only after a pass.

## 1e. Shards: one job across slots

A long suite can be split into named shards that run side by side, on free slots of one node or
on several nodes, and come back as one result:

    jobs:
      test:
        shards:
          unit: pytest tests/unit
          api: pytest tests/api
          e2e: npx playwright test

- 2 to 16 shards, each named with 1 to 20 lowercase letters, digits and `-`, in place of `run`.
  Everything else of the job (setup, install, compose, ports, size, tests, keep) is each shard's.
- `mulebox check test` sends one job per shard, named `test:unit` and so on, with one upload.
  Each waits in the line like a job, and its tests are held to the same shard's last pass. On a
  node, the first shard uses the branch's folder and the others a folder of their own beside it,
  so the shards of one branch run at once.
- Every shard runs to its end, even when one fails. As each ends, its log is printed in one
  block; the end gives a line per shard, the tests of all of them, and the summary of each
  failed shard. The exit code is the first failing shard's own, else the worst of mulebox's
  codes (8, 124, 76, 75, 5, 130), else 0. `--json` gives `shards` in the end object.
- Each shard's notices (its place in line, a check-in, a stuck warning) are printed as they
  come, named after it; its log in one block when it ends.
- `--detach` prints a group id (`grp-...`): `mulebox wait` (also `--json`), `status`, `logs`
  (also `--follow` and `--summary`), `cancel` and `fetch` take it like a job id (`fetch` puts
  each shard's files in `<group>/<shard>/`).
- `keep:` applies to every shard; a shard that makes none of it says it kept nothing. Only files
  a job wrote or changed are kept, never one an earlier run left in the node's folder.
- `mulebox check test --shard api` runs one shard alone, as a job `test:api` in the same folder
  the group gives it, to work on one failure. `--from-stage` and `--take` are for one job: use
  them with `--shard`.
- A sharded check always runs: it is never answered from an earlier result.

## 2. Setting up a project (`.mulebox.yml`)

Do this once per repository, on a branch, following the project's own rules for commits
and pull requests.

1. **Learn how the project is checked today.** Read its README, AGENTS.md / CLAUDE.md,
   `package.json` scripts (or Makefile, composer.json, pyproject.toml), and the CI
   workflow in `.github/workflows/`. Find: the one command that is the full gate, the
   install step, the Node/pnpm (or other) versions, the services it needs (database,
   Docker), and the environment variables CI sets.
2. **Write `.mulebox.yml`** in the repository root. `mulebox init` writes a first version from
   the project's files, and `mulebox init --print` shows it without writing; then correct it
   with what step 1 found. It takes the compose files and the Node version the project's CI uses
   (`.github/workflows/`), and runs Composer and PHP tests in the compose service built from that
   folder. For an Xcode project or a Swift package it writes `xcodebuild test` or `swift test`
   (section 2c). It cannot know CI's environment variables. The fields:

```yaml
project: example-app            # letters, digits, '.', '_', '-'
toolchain:                      # exact versions, quoted; only node and pnpm install themselves
  node: "22.22.3"
  pnpm: "11.22.0"
  # xcode: "16.2"               # Mac nodes only; the node must have it, a job never installs it
                                # anything else (python, php) is refused: the node's own is used
needs: []                       # worker capabilities, e.g. [playwright]
env:                            # throwaway CI values only, never real secrets
  CI: "1"
  NEXT_TELEMETRY_DISABLED: "1"
  APP_URL: http://localhost:3000
  DATABASE_URL: mongodb://localhost:27017/example_app_ci_${MULEBOX_JOB_SLUG}
setup: pnpm install --frozen-lockfile
jobs:
  check: pnpm check              # required: the full gate
  test: pnpm exec vitest run
  typecheck: pnpm typecheck
timeout_min: 30                 # how often a running job checks in; not a limit (section 1a)
stuck_after_min: 5              # optional: quiet longer than the node's 2 min before it looks stuck
exclude: [reports/]             # extra paths never uploaded (secrets are excluded already)
ignore_changes: ["*.md", docs/] # sent, but an edit there keeps a passed result (below)
fresh: [.next/types, .next/dev/types] # generated paths every job starts without (below)
github_status: true             # post `check`'s result to the pushed commit on GitHub (below)
isolation: container            # run each job in a confined container (below); default none
image: ghcr.io/example/ci:1     # an isolated job's own image; default mulebox's
os: any                         # linux, macos or any; default linux, macos for xcode or simulator
tests: required                 # true (default), false, or required: a pass must show a summary (1b)
size: {cores: 4, memory: 6GB}   # optional: what a job needs, for placement only (below)
```

   `size:` (for all jobs, or under one job) lets a node fit jobs by cores and memory rather
   than one per slot. It caps nothing: a job that uses more slows the jobs beside it. Set it only
   from measurements, `mulebox usage --project <name>` (the "fits every run" column), and only
   when the user asks; `mulebox doctor` warns when it is far from what the job used. A job with
   none counts as one slot. A size no node can give is refused at once (exit 4), and a job held
   back by its size says "waiting for room" in `mulebox status`.

   `os:` says which nodes may run the project's jobs. Without it a job runs only on a Linux
   node, or a Mac node when it needs `xcode` or `simulator`, as a project's folder set up on one
   system does not run on the other. `os: any` for a project that runs the same on both. A job
   no online node fits is refused at once (exit 4) with the system it needs.

   `github_status: true` makes `mulebox check` post its result as the commit status
   `mulebox/<job>` (`success`, `failure`, or `error` when the job gave no result), so a pull
   request shows it and it can be a required check. Only when the files sent are exactly a pushed
   commit: no change in the worktree, no untracked file, and a remote-tracking branch holds HEAD;
   else nothing is posted and `check` says why. Not with `--detach`. It goes out through the dev
   machine's own `gh`, which must be signed in with write access to the repository.

   `isolation: container` runs each job in a fresh container of its own on a Linux node with
   Docker: it sees the project's folder, its package caches and the node's toolchains
   (read-only), and not the node's home folder, keys, other projects or Docker. Use it for code
   nobody has read. It runs in mulebox's image (Ubuntu with git, a compiler, Python), built once
   per node by the first such job, or in `image:`, which then brings its own tools: the node's
   toolchains may not run in another system. In a compose project mulebox brings the services
   up on the node, and the job reaches them by name (`db:5432`) or, as usual, at
   `localhost:$MULEBOX_PORT_...` (forwarded inside the container when its image has `python3`).
   `docker compose exec`, `logs`, `ps` and `restart` of the job's own services work; anything
   that would make a container, image or volume (`docker run`, `build`, `cp`, Testcontainers) is
   refused with a message (docs/design.md, Isolation per job). The project's git repository is
   read-only there: git reads work, a commit or fetch does not. Its compose files may read
   nothing of the node outside the project and its caches: bind mounts (read-only too, except
   `/etc/localtime` and `/etc/timezone`), `env_file:`, `secrets:`, `configs:` and a build's
   context and Dockerfile stay inside the project, or the job is refused before it starts
   (`compose.refused`). A service that mounts a folder below the project's (`./storage`) is not
   started or restarted from inside the job; one that mounts the project's folder itself is.

   A node's owner can make every job there isolated (`isolation = "container"` in node.toml),
   with or without this field. Leave the field out to take what the node gives; write
   `isolation: none` only for a project that cannot run in a container: on a node with that
   floor its jobs are refused, and the message says why.

   Rules for the values:
   - **Databases are per job.** A database a job shares with anything else, such as one
     already running on the node or reached by address, needs `${MULEBOX_JOB_SLUG}`
     (the job id in lowercase with `_`, safe in database names) in every name, prefix or schema.
     A database in a compose service of the job itself is that job's alone and gone afterwards,
     so its name is free, and a project's fixed name works.
     Env values may use `${MULEBOX_JOB_ID}`, `${MULEBOX_JOB_SLUG}` and earlier `env:`
     entries, in the order the file lists them; nothing else is expanded and no shell runs. An
     entry that uses a later one is a config error, caught before any upload (exit 2, also from
     `mulebox contract` and `mulebox doctor`). A name the file does not explain may come from the
     machine's `job_env`, so `doctor` warns about it; if nothing sets it the job cannot start
     (exit 5). Never point a job at a database
     that already exists on the node.
   - Values are strings: quote numbers (`CI: "1"`). `PATH`, `HOME`, `USER`, `SHELL` and
     `MULEBOX*` cannot be set.
   - **No real secrets.** Use obviously fake values (`ci-secret-at-least-32-characters`).
     If a check truly needs a real credential, stop and ask the user.
   - **Toolchain versions** must match what the project uses (`.nvmrc`, `packageManager`,
     `engines`, the CI workflow). If the node lacks one, the first job that needs it
     installs it, once, which can take minutes on a slow network, and the job's log says so. If
     that fails, the job exits 5 with the reason and the versions the machine has. Switch to a
     listed version only if it matches the project; otherwise tell the user.
   - `setup` runs before a job in the same shell, so what it exports reaches the job; a `cd`
     in it does not, the job's command starts in the project's folder. Keep it to dependency
     install. It is
     skipped when nothing it depends on changed: its text, the toolchain, the env and the
     manifests, lockfiles and version files at the root or one folder down (`package.json`,
     `pnpm-lock.yaml`, `pyproject.toml`, `requirements.txt`, `go.mod`, `Podfile`, `VERSION`, `.nvmrc` and the
     like; the list is `SETUP_INPUTS` in `worker/project_home.py`). If `setup` reads any other
     file, change its text to make it run again. Its output must be something git ignores; if it
     is not, the next job loses it and `setup` runs again. A compose job always runs `setup`.
   - `install` is for dependencies in any project, with or without containers. It runs after the
     containers are up and before `setup`, so `docker compose exec -T api composer install` runs
     in the project's own image, and it is skipped like `setup` is, also in a compose job, as
     nothing it makes lives in a container. It also depends on the compose files and any
     `Dockerfile`; an image tag that moves on its registry is not noticed. What reads like a lost
     network is tried again, up to 3 times. If it fails the job exits 5, as it never ran: fix the
     lockfile or the network, not the code. Use `setup` for what must happen in every job's fresh
     containers, such as loading a database.
   - With an `install` or `setup` and pnpm (a pinned `pnpm` or `cache-pnpm`), a job turns off pnpm's
     check before each `pnpm run`, also in containers: the packages are settled, and that check can
     start a long, silent install.
   - `mulebox warm [job]` runs a job up to its command: toolchains, images, caches, `install` and
     `setup`. Use it ahead of a long wait or a slow link; it takes a build slot like any job.
   - **A branch keeps its folder.** Jobs of a branch run in one folder on the node, with
     the project's ignored files kept between them. Only one job of a branch runs at a time.
     `mulebox projects` shows the folders and sizes. If a job only fails or passes because of what
     an earlier job left there, `mulebox project reset <project> --branch <name> --yes` starts that
     branch clean. Leave `mulebox project clean` to the user.
   - **Generated files that go out of date start fresh.** A tool's output kept in the folder can
     describe code that is gone: Next.js's `.next/types` for a removed route makes the type check
     fail on code that no longer exists. Name such paths in `fresh:` (files or folders, no
     patterns, at most 20), and the node removes them before every job; the log says
     `started without ...`. List what a build makes again, not what `setup` installs, as `setup`
     is not run again for it. `mulebox init` adds the Next.js ones. It needs nodes on 1.59.0 or
     later; with older ones the job is refused with "upgrade the node". A dev machine on an older
     mulebox refuses the file (`[config.invalid]`, unknown key): upgrade it too.
   - **A job can differ from the defaults.** Instead of a command, give it a mapping; a job
     left as a plain command keeps the top-level `setup` and `compose:`.

     ```yaml
     jobs:
       check: pnpm check
       lint:
         run: pnpm lint
         setup: pnpm install --frozen-lockfile --ignore-scripts  # or false for no setup
         install: false                  # the top-level install runs in a service
         compose: false                  # no containers for this job
       e2e:
         run: pnpm exec vite --port "$MULEBOX_PORT_VITE" & pnpm exec playwright test
         ports: [vite]
     ```

     `ports: [vite]` on a job gives it `MULEBOX_PORT_VITE`, a free port for a process of the job
     itself, such as a dev server a browser test starts. Bind to `127.0.0.1` with that port;
     never a fixed number, another job may hold it. Use it in the job's commands or in `env:`. A
     name may not end in a number, and the port is the job's until it is cleaned up. Another
     job has no such variable, so `env:` entries built on it are left out there.

     With `compose: false` the job needs no Docker on its machine. It keeps the top-level `install`
     and `setup` unless it says otherwise, except a top-level `install` that runs `docker compose`,
     `docker exec` or `docker run`: with no containers it could not work, so the job goes without it.
     The order is always `install`, then `setup`, then the command; a `cd` in `setup` does not
     reach the command. `env:` entries built on `MULEBOX_PORT_...`, directly or through an earlier
     entry, are not set for that job; it says so only when it has containers or `ports:` of its
     own, as one with neither has nothing such an entry could point to. `mulebox run` always uses the top-level values.
     `ports:` needs a node on 0.40 or later: an older worker refuses the job at
     the start, with exit 5.
   - A job may span several lines (`check: |`). The first line that fails ends it, as in a
     GitHub Actions `run:` step.
   - If the project runs containers for its checks, use `compose:` (section 2a). Never run
     `docker compose up` in a job: nothing would remove the containers afterwards.
3. **Verify it.** Run `mulebox doctor`, then `mulebox check`. It must pass on a clean main branch, with the same
   result as the project's CI. Then prove a broken change fails the same way it would
   locally: add an obvious type error, run `mulebox check typecheck` (or `check`), confirm
   it fails with that error and a non-zero exit code, and **revert the change**.
4. <a id="agent-rule"></a>**Add the agent rule** to the project's AGENTS.md (or CLAUDE.md if that is where the
   rules live). Show the user the exact text before committing it:

```markdown
## Builds and tests: use mulebox

Run builds, type checks, lint and tests through mulebox, never directly on this machine:

- full gate: `mulebox check`, or `mulebox check --detach` for a long run, then
  `mulebox wait <job-id>`
- one job from `.mulebox.yml`: `mulebox check <job>`
- one-off command (single test file, script): `mulebox run -- <cmd...>`

Keep git, search, reading files and diffs local. If mulebox is unreachable (exit 3), stop
and tell the user instead of running the command locally. `mulebox contract` prints how
this project works with mulebox.
```

   Keep checks that read git history out of `jobs:`. A job runs on a snapshot of files in a
   repository of mulebox's own, without your project's history, so `commitlint`, `git diff origin/main...`, "changed files only" scripts and
   anything else that asks git stay local, where the history is. They are light anyway.
5. **Commit** `.mulebox.yml` and the rule on a branch and open a pull request if that is
   the project's workflow. Report to the user: the jobs you defined, the check time, and
   anything you could not set up.

## 2a. Projects that need containers (`compose:`)

```yaml
project: example-app
compose: [docker-compose.yml, docker-compose.ci.yml]   # merged in this order; needs docker
env:
  APP_URL: http://127.0.0.1:${MULEBOX_PORT_API_8000}   # service api, container port 8000
install: docker compose exec -T api composer install
jobs:
  check: docker compose exec -T api php artisan test --parallel
  migrate: docker compose exec -T api php artisan migrate --seed --force
timeout_min: 30
```

mulebox starts the containers (`docker compose up --detach --wait`) before `install`, inside
the job. Every job gets its own containers, networks and volumes. All of them are removed
when the job ends, however it ends; pulled images and build layers stay as cache. An image
the project builds gets a tag of this job only, whatever `image:` says, so reach it through
the service name (`docker compose exec`), not by a tag in `docker run`.

- **`docker compose exec -T <service> ...`** works as it is, from any folder. Use `-T`: a job
  has no terminal. Do not add `-f` or `-p`, and do not run `up` or `down`. For one test,
  `mulebox run --in api -- php artisan test --filter Login` is the same thing, shorter.
- **Ports always move.** Each published port is bound to `127.0.0.1` on a port chosen for the
  job, whatever the compose file says, and the log names it. Use the variable
  `MULEBOX_PORT_<SERVICE>_<PORT>` in `env:` or in commands, never a number from the compose
  file. Letters are uppercased and other characters become `_`; UDP ports end in `_UDP`.
  Between containers nothing changes: use the service name and the container port.
- **`env:` reaches compose**, for `${VAR}` in compose files, as it reaches commands. A service
  only sees what its `environment:` passes on, as always. `UID` and `GID` are set, so
  `user: "${UID}:${GID}"` works.
- **The node's `job_env` reaches services** (settings such as `NODE_OPTIONS` for a
  slow network), and your commands. A value in a service's `environment:` or `env_file:`
  wins; a value in `.mulebox.yml` `env:` replaces it for the whole job, and may add to it
  with `${NODE_OPTIONS}`. It does not reach a `RUN` line of an image build.
- **Open files.** A service with no `ulimits.nofile` of its own gets 65536, soft and hard:
  containers can start at 1024, and a database under test then dies with "Too many open
  files". A value in the compose file always wins, so set one if a service needs more.
- **`.env*` files are not uploaded**, apart from tracked templates, so `env_file: .env.ci`
  fails on the node. Move those throwaway values into `env:` and `environment:`.
- **Root-owned files** in the checkout are fine: mulebox cleans them up.
- **A hardcoded database address** such as `localhost:27017` in a test works without changing the
  code: run the tests in a service that shares the database's network, in a CI-only compose
  file. `network_mode: service:mongo` is allowed, as it stays inside the job's project, and that
  service then reaches the database on `localhost`. From a command on the machine the address
  is `127.0.0.1` and `MULEBOX_PORT_...`.
- **CI scripts that use `COMPOSE_PROJECT_NAME`** work: mulebox sets it, with `COMPOSE_FILE`, for
  the whole job, and `env:` cannot change it. So read it, as in
  `${COMPOSE_PROJECT_NAME}_default` for the job's network. A script that writes a fixed project
  or container name will not find the job's containers: use `docker compose exec` or the variable.
- **`up --wait` needs every service to stay up** and, if it has a healthcheck, become healthy.
  A service that exits on purpose should be a `depends_on` with
  `condition: service_completed_successfully`, or moved into a job command. A healthcheck
  that depends on `setup` having run cannot pass, because setup comes after.
- **A healthcheck must test the real server.** On a fresh volume the MySQL and MariaDB images
  first run a temporary server for their init scripts, then restart it, and `mysqladmin ping`
  on the socket passes during that first one. Ping over TCP, which the temporary server does not
  listen on: `test: ["CMD", "mysqladmin", "ping", "-h", "127.0.0.1", "--protocol=TCP"]`. Then
  `setup` meets the real server, with no retry loop.
- When a job fails, its log ends with the state and last lines of its containers.
- Images are pulled and built by `docker compose up --no-start`, then `up --detach --wait`
  starts them, so a job's stages can tell the two apart. Layer-by-layer pull progress is left
  out of the log. It shows `Image ... Pulled` and `mulebox: at least 640.0 MB of image layers
  downloaded`, every 100 MB. No news for a while during a pull is normal on a slow network.

These are refused with the reason, because they reach past the job:

- the host's namespaces (`network_mode`, `pid`, `ipc`, `uts`, `userns_mode`, `cgroup` set to
  `host`) and those of containers outside the project (`container:...`). `service:...` of the
  same project is fine;
- `privileged`, privileged hooks, `devices` (also under `deploy.resources`), `device_cgroup_rules`,
  `gpus`, `cgroup_parent`,
  `runtime`, `provider`, `use_api_socket`, `external_links`;
- `cap_add` beyond Docker's defaults and `SYS_NICE`, `SYS_PTRACE`, `IPC_LOCK`; `security_opt`
  other than `no-new-privileges`;
- `volumes_from` of anything but a service of the project;
- builds with `network: host`, `privileged`, `entitlements`, `ssh` or `cache_to`;
- `external` networks, volumes, secrets or configs; networks not on the bridge driver;
  volumes not on the local driver or on a host device;
- anything under `/run` or `/var/run`, any Unix socket, or a folder holding a known runtime's socket (Docker, containerd, CRI-O,
  podman, k3s, BuildKit), in any bind or file secret, read-only or not; writable bind
  mounts outside the checkout, except this job's package caches (section 2a-1), and any bind
  outside it whose source does not exist on the node (mulebox never creates one
  there).

This stops a CI file's assumptions from reaching past the job. It does not contain a hostile
project: a job can run any command and Docker access is root-equivalent, so a node
is only for projects its owner trusts.

`env:` may not set what changes how a job starts: `BASH_ENV`, `ENV`, `SHELLOPTS`, `BASHOPTS`,
`PS4`, `IFS`, `GCONV_PATH` and `BASH_FUNC_*` for any project, and for a `compose:` project
`LD_PRELOAD`, `LD_AUDIT`, `LD_LIBRARY_PATH` and
`COMPOSE_*` and `DOCKER_*`, except `DOCKER_BUILDKIT` and `DOCKER_DEFAULT_PLATFORM`. A job that
sets one fails at the start, whichever client sent it.

`container_name`
is dropped, with a note in the log; use the service name. Put CI-only changes in a separate
compose file rather than changing how the project runs locally.

If mulebox says no node offers `docker`, tell the user: a person has to add it
to the node's `capabilities`. If it says the machine's mulebox is too old, it has to
be upgraded. `compose-v1` in `needs` comes with `compose:`; nobody sets it.

## 2a-1. Package caches

Installs are slow on a slow network, and a compose job's containers start empty. Ask for a cache in `needs`
and downloads stay on the node between jobs of this project. It is off unless the
project asks.

```yaml
needs: [cache-pnpm, cache-composer, cache-npm, cache-pip]
```

| `needs` | Folder on the node | Set for commands on the machine |
| --- | --- | --- |
| `cache-pnpm` | `<cache>/packages/<project>/pnpm` | `pnpm_config_store_dir`, `npm_config_store_dir`, `MULEBOX_CACHE_PNPM` |
| `cache-composer` | `<cache>/packages/<project>/composer` | `COMPOSER_CACHE_DIR`, `MULEBOX_CACHE_COMPOSER` |
| `cache-npm` | `<cache>/packages/<project>/npm` | `npm_config_cache`, `MULEBOX_CACHE_NPM` |
| `cache-pip` | `<cache>/packages/<project>/pip` | `PIP_CACHE_DIR`, `MULEBOX_CACHE_PIP` |
| `cache-cocoapods` | `<cache>/packages/<project>/cocoapods` | `CP_CACHE_DIR`, `CP_HOME_DIR`, `MULEBOX_CACHE_COCOAPODS` |
| `cache-spm` | `<cache>/packages/<project>/spm` | `MULEBOX_CACHE_SPM` only: pass it yourself (section 2c) |

Commands on the machine need nothing more. **A container sees a cache only if the compose
file mounts it**, and that mount is yours to write. `MULEBOX_CACHE_<TOOL>` is the folder, and
it is the one writable path outside the checkout that compose may mount. Put this in a
CI-only compose file:

```yaml
# docker-compose.ci.yml, listed last in `compose:`
services:
  api:
    user: "${UID}:${GID}"
    environment:
      COMPOSER_CACHE_DIR: /cache/composer
    volumes:
      - ${MULEBOX_CACHE_COMPOSER}:/cache/composer
  web:
    user: "${UID}:${GID}"
    environment:
      pnpm_config_store_dir: ${MULEBOX_CACHE_PNPM}
    volumes:
      - ${MULEBOX_CACHE_PNPM}:${MULEBOX_CACHE_PNPM}
```

- **Replacing an external cache volume.** mulebox refuses `external: true`, and a cache does
  not change that, because every project on the machine would share such a volume. Add the
  `cache-*` need, and in a CI-only compose file mount the cache on the same container path:

  ```yaml
  # docker-compose.yml, unchanged: composer_cache:/root/.composer/cache, external: true
  # docker-compose.ci.yml
  services:
    api:
      volumes:
        - ${MULEBOX_CACHE_COMPOSER}:/root/.composer/cache
  ```

  With `compose: [docker-compose.yml, docker-compose.ci.yml]` the later mount replaces the
  volume on that path, and Compose drops the volume once no service uses it, so the check
  passes and the project's main file stays as it is. Every service that used the volume
  needs this. If mulebox still says the volume is external, one of them was missed.
- **pnpm: use the same path in the container and on the machine**, as above, if `setup` runs
  on the machine and a job runs in a container, or the other way round. pnpm records its
  store's path in `node_modules`. When the path differs, it throws `node_modules` away and
  installs again. For the same reason, use one toolchain version for both.
- **Who writes.** Run the service as root or as `"${UID}:${GID}"`. Any other user cannot write
  to the folder and the install fails with a permission error. After a compose job
  mulebox hands what root wrote back to the machine's user.
- **The first job after turning a cache on starts empty** and downloads everything again, even if
  earlier jobs had the packages elsewhere. On a slow connection, plan for that one long run.
- **On a slow connection** a large download can take most of a job: a browser for Playwright is
  about 180 MiB, restarts from zero if the connection drops, and is kept once one job has it; and `corepack` fetches pnpm on every job, outside any cache. Prefer versions
  already on the machine, and run `mulebox doctor` first: it says whether registries are reachable.
- A pnpm install across mounts copies packages instead of linking them. That is slower than
  a link and far faster than a download.
- A service that uses one of these variables fails at the start if the project does not ask
  for that cache: the variable is empty. For running the same file on a dev machine, give it a
  default, as in `${MULEBOX_CACHE_PNPM:-/tmp/example-app-pnpm}`.

**What sharing means.** Every branch of a project on a machine shares its cache: every job of
this project on this machine, on any branch, reads and
writes the same folder, and the job's log says so. A job can therefore leave something behind
that a later job of this project gets: a change on a branch can reach the next run of main. pnpm
checks each package against the hash in the lockfile; Composer checks a download only where
the lockfile has a hash, and many entries have none. Another project has its own folder, and
compose refuses a mount of it. A project's name comes from its `.mulebox.yml`, so two
projects with the same `project:` share a cache. As everywhere on a node, this is
for projects its owner trusts, not a defence against a hostile one: a job with Docker
access can reach any folder.

If a cache looks wrong, a person clears it on the node, with no job of that project
running: `mulebox cache clear <project>`. `mulebox cache list` shows the sizes. Caches are
never cleaned by themselves. Do this only when the user asks: do not ssh in yourself.

## 2b. Browser tests (Playwright)

Add `playwright` to `needs`. The node must offer it: that means a person has
installed the system libraries browsers use. mulebox then sets `PLAYWRIGHT_BROWSERS_PATH` to
one folder on the node, so a browser is downloaded once, not for every job.

```yaml
needs: [playwright]
env:
  BASE_URL: http://127.0.0.1:${MULEBOX_PORT_API_8000}
jobs:
  e2e: pnpm exec playwright install chromium && pnpm exec playwright test
```

`playwright install chromium` does nothing once that version is there. A machine that cannot
reach the browser download (a VPN exit can be refused) needs that version copied into the shared
folder `~/.mulebox/cache/playwright/`, with its `INSTALLATION_COMPLETE` file, from a machine that
can. Browsers of other
versions stay, so keep it in the job: it is what keeps the version in step with the project's lockfile. Do not use
`install --with-deps`: it needs root, which a job does not have. That goes for a project's own
install script too: if `pnpm test:e2e:install` or a CI step says `--with-deps`, call
`playwright install chromium` from the job directly instead of the script. The system libraries
are already there, since a machine only offers `playwright` once a person installed them. Browsers run on the
node, not in a container, so they reach containers through `127.0.0.1` and the
`MULEBOX_PORT_...` variable. Read the URL from the environment in `playwright.config`, and
do not let Playwright's `webServer` start something on a fixed port.

## 2c. Apple platforms (Mac nodes)

A project that builds for macOS, iOS, watchOS, tvOS or visionOS runs on a Mac node. Pin its
Xcode as a toolchain; the node must have it, as a job never installs Xcode. For tests in a
simulator, add `simulator` to `needs`, or pin the runtime: each job gets a simulator of its own,
made before its commands and removed on every outcome, with its id in `$MULEBOX_SIMULATOR`.

```yaml
toolchain:
  xcode: "16.2"
  simulator: "iOS 18.2"         # optional; without it, the newest iOS runtime the node has
needs: [cache-spm]               # cache-cocoapods too, for a Podfile
jobs:
  test: >-
    xcodebuild test -scheme App -destination "id=$MULEBOX_SIMULATOR"
    -derivedDataPath "$MULEBOX_DERIVED_DATA" -packageCachePath "$MULEBOX_CACHE_SPM"
    CODE_SIGNING_ALLOWED=NO
```

Do not boot, erase or delete simulators yourself, and do not pick one by name
(`name=iPhone 16`): another job can be using it. A pinned Xcode or runtime the node lacks
exits 5, naming the ones it has; `mulebox doctor` lists each Mac's Xcodes, SDKs and runtimes.

`$MULEBOX_DERIVED_DATA` is a folder in the job's own folder, set on every Mac job: pass it to
`xcodebuild -derivedDataPath`, so jobs never share build products and the folder goes with the
job. Without it xcodebuild writes to the node user's own DerivedData. SwiftPM reads no setting
for its cache either: pass `-packageCachePath "$MULEBOX_CACHE_SPM"` to xcodebuild, or
`--cache-path "$MULEBOX_CACHE_SPM"` to `swift build` and `swift test`. CocoaPods finds its cache
by itself (`CP_CACHE_DIR` for downloads, `CP_HOME_DIR` for its spec index, never the node user's
`~/.cocoapods`); a private spec repository is added there by the project's `setup`
(`pod repo add`). Every branch shares it, and CocoaPods empties a cache another version
wrote, so keep the project's branches on one CocoaPods version (a `Gemfile.lock` pins it, run as
`bundle exec pod install`). A simulator test needs no signing, hence `CODE_SIGNING_ALLOWED=NO`.

## 3. Moving GitHub Actions to mulebox runners

A repository's CI can run on the node through the same queue. Do this only when
the user asks for it. On a **public repository** only an isolated runner may serve it
(`mulebox runner register --isolated`, a fresh container per job): anyone can open a pull
request, GitHub takes its workflow from that pull request, so it can name the runner itself,
whatever the main branch's workflow says. If the repository is public, or is about to be, tell
the user and ask before registering anything.

1. **Register a runner** (needs `gh` logged in with admin rights on the repository):

       mulebox runner register --repo <owner>/<repo>

   It installs a runner on the node as a service with the labels `self-hosted`,
   `Linux`, `X64`, `mulebox`. It takes only runs that the account `gh` is signed in as
   started; a run by anyone else (a bot such as `dependabot[bot]` too) fails at its first
   step unless the user names it with `--actors`. Send such runs to GitHub's machines in the
   workflow, as forks are below.
2. **Point the workflow at it.** In `.github/workflows/*.yml`:

```yaml
jobs:
  check:
    runs-on: >-
      ${{ fromJSON(github.event_name == 'pull_request'
      && github.event.pull_request.head.repo.full_name != github.repository
      && '["ubuntu-latest"]'
      || vars.CI_RUNS_ON || '["self-hosted","Linux","X64","mulebox"]') }}
```

   With the `CI_RUNS_ON` repository variable the user can switch back (for example to
   `["ubuntu-latest"]`) without a code change. Keep the first lines: a pull request from a
   fork must never reach this runner. Its code would run as the node's user, with
   Docker. On a public repository, ask the user before registering a runner at all, and then
   only `--isolated`; a job there has no Docker, `services:` or `container:`.
3. **Linux differences to check:**
   - The node is Linux, not macOS: Docker is Docker Engine, not Docker Desktop.
     Containers that write into the checkout leave root-owned files. Run them with the
     runner's user id (`user: "${UID}:${GID}"`) or clean them up in a final step: `compose:`
     cleanup covers mulebox jobs, not GitHub runner jobs.
   - Steps that install system packages with `sudo` will fail: the runner has no sudo.
     Ask the user to install such packages on the node once.
   - Use per-run database names, as in section 2.
   - Do not hardcode the node's paths or host name in the workflow.
   - **A GitHub job does not get the machine's `[job_env]`**, which mulebox gives its own jobs
     (on a slow link it often holds `NODE_OPTIONS`, for example
     `--network-family-autoselection-attempt-timeout=5000`). A step that passes in `mulebox run`
     and times out in the runner may need that: set it in the workflow's `env:`. To read a CI
     job's steps and output use `mulebox logs <its job id>` (the dashboard has it too) or
     `gh run view --log`; do not read the runner's folders through a job.
   - **Containers a workflow starts itself** (`docker run`, its own `docker compose`) get Docker
     Engine's default limit of 1024 open files, not the 65536 mulebox gives a job's `compose:`
     services, and Docker Desktop's higher default hides this on a Mac. A database runs out and
     crashes mid-test (MongoDB: `Too many open files`, then exit 139). Set it on the container:
     `docker run --ulimit nofile=64000:64000 ...`, or `ulimits: nofile:` in that compose file.
     mulebox does not change Docker's own settings on the machine.
   - **pnpm on a slow connection:** use corepack (`corepack enable` after `actions/setup-node`,
     with `COREPACK_ENABLE_DOWNLOAD_PROMPT=0`) rather than `pnpm/action-setup`. Corepack takes
     the version and hash from `packageManager`, and on a self-hosted runner its cache in
     `~/.cache/node/corepack` stays between runs, so pnpm is fetched once. `pnpm/action-setup`
     downloads on every run, and can fetch a different version than `packageManager` pins.
   - **A CI job can take longer than `mulebox check`** on the same tree: it shares the machine
     with whatever holds the other slots (another CI job or an agent's), and `actions/checkout`
     starts from a clean folder, so tool caches kept in the tree (ESLint, TypeScript build
     info) start cold unless the workflow restores them. A `mulebox check` keeps its project
     home between jobs.
4. **Verify** with a pull request: the job is picked up by the mulebox runner (its log
   starts with `mulebox: waiting for a build slot` or goes straight on), passes, and a
   deliberately failing commit fails.
5. If the project had a runner on the dev machine before, tell the user it can be stopped; do
   not remove it yourself.

## 4. Reporting what mulebox could not handle

If mulebox itself got in the way, and the user wants it reported, `mulebox feedback guide` prints
the whole procedure. In short:

    mulebox feedback draft <id> [<id> ...] --summary "what happened" \
        --title "short title" --grep "error|FAIL" -o draft.md            # sends nothing
    mulebox feedback post draft.md                                        # opens the issue

The draft holds every job id given, with its result, stages and the mulebox that ran it: the
people who run mulebox trace a report by them. `--grep` adds the log lines matching a pattern with
the lines around them, `--log` the last lines (`--log-lines N`). Leave out the job id when no job
is involved, such as an unreachable machine, and copy what mulebox printed: some notices are in
no log. **Show the user the final file and get their approval before posting.** Read it yourself
too: the scrub replaces names, private links, addresses and secrets, but cannot recognise private
code, customer data or internal names. `post` needs `feedback_repo` in `client.toml`; it refuses a
file that still holds something the scrub would remove, and says on which line and what kind.
Among what it refuses: this project's name, folder and branch, the user's names, and every
project, branch and machine name the node knows, so a client's project posts like any other,
with its details kept out.

## 5. Things you must not do

- Do not run heavy commands locally when mulebox is unavailable; tell the user.
- Do not ssh into the node to change, install or delete things.
- Do not put real secrets, real hosts or personal paths into `.mulebox.yml` or workflows.
- Do not use or modify databases that already exist on the node.
- Do not cancel other people's jobs.
- Do not steer the line or the nodes (`pause`, `resume`, `first`, `up`, `down`, `last`, `boost`,
  `normal`, `machine drain|resume|config`, `project pause|resume`, `storage clean`) unless your
  user asks; when a waiting reason or a fix names one, tell the user. When asked, give
  `--reason "<what for, how long>"` (required for an agent on `pause`, `machine drain`,
  `project pause` and `hold`): your agent name, session, dev machine and project are recorded
  beside it, and shown wherever the pause holds work up.
