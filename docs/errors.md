# Error codes

Generated from `mulebox/common/error_codes.py` by `python -m mulebox.common.error_docs`: do not
edit by hand. `mulebox guide <code>` explains one with no network, `mulebox contract --full` lists all.

mulebox prints an error as `mulebox: error [<code>]: <what happened>`, then `mulebox: fix:
<what to do>`; with `--json`, `{"error": {"code", "message", "fix", "exit", "who"}}`. The fix it prints
may be closer than the default below, so do that one first. **Who** says whether the fix is
yours, the user's (tell them, with the code and the message), or yours first and then theirs if
it does not help. An error with no code:
[troubleshooting.md](troubleshooting.md), by the words you see.

## Configuration

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `config.missing` | 2 | no .mulebox.yml here or in a folder above | `mulebox init` writes one for this project | you |
| `config.invalid` | 2 | .mulebox.yml is not valid | correct the key the message names; `mulebox doctor` checks the whole file | you |
| `config.client` | 2 | this dev machine's client.toml is missing or not valid | `mulebox setup <host>` writes it; or correct the key the message names | you |

## Using a command

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `usage.invalid` | 2 | the command was not used as it can be | `mulebox <command> --help` shows how | you |

## The project's folder

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `project.snapshot` | 2 | the worktree could not be packed for the node | run it in the project's git worktree, after its first commit | you |
| `project.not_git` | 2 | the folder is not in a git worktree | run it in the project's git checkout | you |
| `project.no_commit` | 2 | the repository has no commit yet | commit once, then run it again | you |
| `project.too_large` | 2 | the worktree is over the node's upload limit | leave build output and data out of git (.gitignore), or name them in `exclude:` | you |

## Reaching the node

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `node.unreachable` | 3 | the node did not answer; the job was not run | `mulebox doctor`, then ask your user to check that the node is on and reachable; away from home this dev machine needs remote access (`mulebox guide remote-setup`) | you, then the user |
| `node.timeout` | 3 | the node took too long to answer | run it again; if it keeps happening, `mulebox doctor` | you |
| `node.connection_lost` | 3 | the live view lost the node; the job goes on there | `mulebox wait <job-id>` gets its result | you |
| `node.protocol` | 4 | the node's answer could not be read | `mulebox doctor` compares the versions; `mulebox setup <host>` brings the node up | you |
| `node.refused` | 4 | the node refused the request | read the message; if it is not clear, tell your user | you, then the user |
| `node.too_old` | 4 | the node's mulebox is too old for what was asked | at home `mulebox setup <host>` upgrades it to this dev machine's mulebox; from away `mulebox remote upgrade <version>` does, with one code your user gives | you, then the user |
| `node.internal` | 4 | the node failed on the request | run it again once; if it fails again, `mulebox feedback guide` | you |
| `node.why_needed` | 4 | an agent picked a node, or suggested an order of nodes, and did not say why | add --why "<why>", or leave it to the order of nodes | you |
| `node.project_not_allowed` | 4 | that node is in another place and your user has not allowed this project there | send the job without --on or --prefer; or ask your user to allow it at home, with a code from their authenticator app: `mulebox remote projects --device <node> --add <project>`, or on the dashboard's Remote access page, Devices, that node, Add a project | you, then the user |
| `node.pick_refused` | 4 | your user lets no agent pick a node, or not this one | send the job without --on or --prefer; if it matters, tell your user: they change it on the dashboard, in Settings, Nodes, Where jobs go, or with `mulebox nodes agents allow` at home | you, then the user |
| `node.pick_owner` | 4 | an agent answered a pick or a suggested order that waits for your user | tell your user what and why; they answer on the dashboard, or run `mulebox nodes approve <job or system>` at their terminal | the user |
| `node.off` | 4 | mulebox was turned off on that node, so it takes nothing new; the queue, logs and results can still be read | for the owner: `mulebox on <node>` on a dev machine at home, or `mulebox on` typed on the node itself; then send it again | the user |
| `node.unknown` | 4 | no node has that name | `mulebox machine list` names the nodes | you |
| `node.config` | 2 | this node's node.toml is missing or not valid | correct the key the message names in node.toml; `mulebox setup <host>` from a dev machine writes it | you |
| `node.store` | 2 | the coordinator's store could not be opened | `mulebox service status` on the node; `mulebox setup <host>` from a dev machine on the newest mulebox installs or upgrades it | you |
| `node.unsafe_path` | 1 | mulebox refused a path outside its roots or unsafe to touch | nothing to force: mulebox only writes inside its roots; `mulebox feedback guide` if a path of its own was refused | you |

## What the node refused

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `request.invalid` | 4 | the node found the request not valid | `mulebox <command> --help`; if the command is right, `mulebox feedback guide` | you |
| `request.not_found` | 4 | what the request names does not exist on the node | check the name: `mulebox queue` lists jobs, `mulebox machine list` nodes, `mulebox projects` projects | you |
| `request.conflict` | 4 | the request does not fit the state it found | `mulebox queue` shows the state now; try again once it changed | you |
| `request.too_large` | 4 | the request is over the node's size limit | send less: fewer or smaller files | you |

## Jobs

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `job.not_found` | 4 | the node has no job with that id | `mulebox queue` lists the jobs; an id is printed by `check --detach` | you |
| `job.no_files` | 4 | the job has no kept files to fetch | name them with `keep:` in .mulebox.yml or `--keep <path>`, then run the job again; kept files stay 7 days (`files_days`) | you |
| `job.no_node` | 4 | no node offers what the job needs, so it would wait forever | `mulebox doctor` shows what each node offers; change `needs:`, or ask your user to set a node up for it | you, then the user |
| `job.too_big` | 4 | no node has room for the job's `size:` | lower `size:` in .mulebox.yml; `mulebox machine list` shows each node's cores | you |
| `job.not_yours` | 4 | the job was sent by another dev machine or is a GitHub run, so steering it is your user's call | tell your user which job and what you would change; they steer it from the dashboard or their own terminal | the user |
| `job.spec` | 5 | the node could not use the job's settings | `mulebox doctor` checks .mulebox.yml against the node | you |
| `job.workspace` | 5 | the node could not set up the job's folder | run it again; if it repeats, `mulebox machine check <node>` | you |
| `job.executor` | 5 | the node could not start the job's process | `mulebox machine check <node>`; ask your user for `mulebox service logs worker` there | you, then the user |

## Gate

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `gate.owner_only` | 4 | the node's default for smart or standard CI is the owner's to change, not a device key's | switch your project instead (`mulebox gate off`), or tell your user what you would change: it is on the dashboard, in Settings, GitHub CI | you, then the user |

## Mirrors

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `mirrors.invalid` | 2 | a Docker image source is not one: an address such as mirror.example.com, or docker.io for Docker Hub | correct the source the message names; `mulebox mirrors` shows the list | you |

## Light

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `light.no_node` | 2 | no node of that name has connected | correct the name; `mulebox light` lists the nodes | you |
| `light.no_slices` | 4 | the node cannot have a light place: its jobs do not run in slices of their own, or it is in another place | ask your user to turn job slices on for the node: `mulebox setup <node> --slices`, at home, prints the one sudo line they run; or leave it without a light place | the user |
| `light.not_named` | 2 | the job is not one set to always take a slot | nothing to do: its own runs already decide; `mulebox light` shows them | you |
| `light.changed` | 4 | the light jobs changed since the page read them | look at the list again and make the change on it | you |

## Boost

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `boost.code_needed` | 4 | a third boost in a row of one project's jobs needs your user's 2FA code | tell your user which job and what the boost would change, and ask them to run the command themselves at their terminal, where it asks the code unshown; or offer them a higher level for the project instead, which they set (`mulebox project priority <project> <level>`) | the user |

## Placement

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `placement.code_needed` | 4 | this change of the order of nodes would send more source code away from home, which takes your user's 2FA code | propose the change to your user: they make it on the dashboard, in Settings, Nodes, Where jobs go, or run the command at their terminal, where it asks the code unshown | the user |
| `placement.changed` | 4 | the order of nodes, or the nodes, changed while the code was checked, so nothing was saved | look at `mulebox nodes order`, then ask again with a new code | you |

## Order

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `order.code_needed` | 4 | the order rules and project levels are your user's: a change from a dev machine's key needs their 2FA code | propose the change to your user: they make it on the dashboard, in Settings, Order, or run the command at their terminal, where it asks the code unshown | the user |

## Retire

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `retire.blocked` | 4 | something still holds the project: a job of it waits, runs or is paused, a GitHub run is reserved, the project is paused or kept (the pin), or a failed job of it is kept for a rerun | wait for what the message names to end, or ask your user to resume or stop keeping the project; then retire it again | you, then the user |
| `retire.code_needed` | 4 | retiring this project removes kept files, which cannot be made again, so it is your user's call | tell your user which project and the kept files the preview names; they retire it on the dashboard, or run `mulebox project retire <project> --yes` at their terminal, where it asks their code unshown | the user |
| `retire.already` | 4 | the project is retired already | `mulebox projects --retired` shows it and each node's cleanup | you |
| `retire.owner_only` | 4 | retiring by itself is the owner's setting, not a device key's | tell your user what you would set: they set it on the dashboard, in Settings, Retiring | the user |

## Dev

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `dev.off` | 5 | mulebox was turned off on this machine, so nothing is sent from it | ask your user: `mulebox on` here turns it on. Until then run the project's own checks directly, as in a project without mulebox | the user |

## Power

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `power.failed` | 1 | `mulebox off` or `mulebox on` could not finish | read what it printed above, then run the same command again: it does what is left; `mulebox status` says how the machine stands | you |

## Setting up a node

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `setup.failed` | 1 | setting up or upgrading the node did not finish | fix what the message names and run the same command again | you |

## Data

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `data.fetch` | 1 | what the project keeps fresh could not be fetched, and no copy is young enough | read the message and the end of its output; try `fetch:` of `data:` by hand, then `mulebox guide data` | you |
| `data.not_here` | 1 | `mulebox data` ran on a machine that is no node | call it from a job or a GitHub run on the node; `mulebox guide data` | you |

## Feedback

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `feedback.failed` | 2 | the feedback draft or post could not be made | read the message; `mulebox feedback guide` has the steps | you |

## A job that could not start

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `start.failed` | 5 | the node could not start the job; no project code ran | run it again; if it fails the same way, `mulebox machine check <node>` | you |
| `toolchain.failed` | 5 | a pinned toolchain is missing or would not install | pin a version the node has (the log lists them), or check that the version exists | you |
| `compose.refused` | 5 | the node refuses something in the compose files | `mulebox doctor` shows what the node refuses; change the compose files | you |
| `docker.failed` | 5 | a Docker command failed on the node | `mulebox machine check <node>`; if Docker is down, ask your user to start it there | you, then the user |
| `images.unreachable` | 5 | the node could not fetch an image over the network | ask your user to check the node's network; `mulebox doctor` checks the registries | the user |
| `install.failed` | 5 | the project's `install:` failed, so its code did not run | read the install output above it; fix the lockfile or the `install:` line. A network error there (ETIMEDOUT, ECONNRESET, could not resolve) is the node's: search docs/troubleshooting.md for its words | you |
| `xcode.missing` | 5 | the Xcode a job pins is not on the Mac node | `mulebox doctor` lists each Mac's Xcodes; pin one of them with `xcode:` | you |
| `simulator.missing` | 5 | no simulator runtime the job asks for is on the node | `mulebox doctor` lists the runtimes; pin one of them | you |
| `download.failed` | 5 | a download the job needs failed | run it again; if it repeats, ask your user to check the node's network | you, then the user |

## Slices

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `slices.unavailable` | 5 | mulebox-slices did not answer on the node | `mulebox machine slices status <node>`; without it jobs run as before | you |
| `slices.refused` | 5 | mulebox-slices refused a request mulebox sent | `mulebox feedback guide`, with the code in the message | you |
| `slices.not_owner` | 5 | mulebox-slices answers only the node's owner | for the owner, on the node: run the worker as the user mulebox-slices was installed for, or install it again | the user |
| `slices.protocol` | 5 | the worker and mulebox-slices speak no version in common | `mulebox setup <host>` brings both to this mulebox | you |
| `slices.too_many` | 5 | 64 job slots are open on the node | let jobs end; the worker closes slots of jobs it no longer holds every minute | you |
| `slices.systemd` | 5 | systemd refused what mulebox-slices asked of it | ask your user for `journalctl -u mulebox-slices` on the node | the user |
| `slices.busy` | 5 | mulebox-slices had too many requests at once | nothing: the worker asks again with the next round | you |
| `slices.no_slot` | 5 | the job's slot is no longer open | nothing: the job ended, or the sweep closed its slot | you |
| `slices.unsupported` | 4 | this node cannot hold job slices: it has no systemd or no cgroup v2 | nothing to do: its jobs keep today's layout, and a boost works as before (docs/design.md, A boost that reaches every part of a job) | you |
| `slices.setup_programs` | 2 | the node has no mulebox-slices of this mulebox's version | `mulebox setup <node>` puts it in place; then `mulebox setup <node> --slices` again | you |
| `slices.setup_owner_step` | 4 | installing the slices service needs root, once, from your user | show your user the one sudo line `mulebox setup <node> --slices` printed: they run it at the node's terminal; then `mulebox setup <node> --slices` again | the user |
| `slices.setup_unsigned` | 2 | this mulebox has no signed release, whose files the owner's sudo step checks | run `mulebox setup <node> --slices` from a released mulebox | you |

## The node's services

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `service.failed` | 1 | a mulebox service could not be installed or controlled | `mulebox service status` and `mulebox service logs <name>` show why | you |

## Upgrade

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `upgrade.not_newer` | 4 | the node runs that version or a newer one, and an upgrade from away goes forward only | ask for a newer release; a downgrade is the owner's, at home with `mulebox setup` | you, then the user |
| `upgrade.not_signed` | 4 | the release has no signed manifest yet | wait for the owner to sign the release, then ask once more; never ask in a loop | you, then the user |
| `upgrade.fetch_failed` | 1 | the node could not download the release from GitHub | the message names the address and what the node got; ask again once the node reaches github.com | you |
| `upgrade.check_failed` | 4 | a signature, version or digest of the release did not match | do not retry: it may be an attack; tell the owner, who checks the release on GitHub | you, then the user |
| `upgrade.unsupported` | 4 | a part on the way is too old to upgrade from a release | for the owner: upgrade the node once at home with `mulebox setup <node>`; after that it upgrades from away too | the user |
| `upgrade.at_home` | 2 | an upgrade is asked from away only through the relay; at home it is the owner's, over ssh | for the owner, at home: `mulebox setup <node> --when-idle` | the user |
| `upgrade.no_answer` | 3 | the node did not answer for longer than an install takes, so how the upgrade ended is not known yet | `mulebox remote upgrade --follow <job>` once the node answers; never ask for the upgrade again meanwhile | you |
| `upgrade.store_copy` | 1 | the store could not be kept for an upgrade's trial, or put back after it | free disk on the node and upgrade again; the message says what was found | you |

## The worker

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `worker.link` | 1 | the worker could not reach its coordinator | for the owner of this node: check `coordinator` in node.toml and that `ssh <coordinator>` works from here; with `relay = true`, that nodes in other places are let in (`mulebox remote nodes on`, on a dev machine at home) | the user |
| `worker.key_refused` | 2 | a worker key asked for something it may not do | a worker key runs only `mulebox rpc`; set the worker up again with `mulebox setup <worker> --worker-of <coordinator>` | you |
| `worker.key_invalid` | 2 | the worker's name or public key is not valid | give its name and one ssh public key line (`ssh-ed25519 AAAA...`) on stdin | you |

## This dev machine's key

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `device.key_refused` | 2 | a dev machine's device key asked for something it may not do | a device key runs only mulebox's requests; an owner's request takes the owner's own ssh login, which mulebox's owner commands use by themselves | you, then the user |
| `device.key_invalid` | 2 | the device's name or public key is not valid | `mulebox device add` on the dev machine makes and sends both | you |

## The dashboard

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `dashboard.lan` | 2 | the dashboard's LAN mode is not ready | for the owner: set `lan_range` and `lan_address` under [dashboard] in node.toml | the user |
| `dashboard.password_wrong` | 4 | the dashboard's current password was wrong | for your user, on the dashboard; forgotten, `mulebox dashboard password` on the node sets a new one | the user |
| `dashboard.password_changed` | 4 | the dashboard's password was changed by someone else during this change | reload the page and try again | you |
| `dashboard.password_wait` | 4 | too many wrong dashboard passwords from this device: none is taken for a while | wait the time the message gives | you |
| `dashboard.password_short` | 2 | the new dashboard password is too short or too long | 10 to 1024 characters | you |
| `dashboard.listen` | 1 | the dashboard could not listen on its address | the service tries again by itself; if it keeps failing, another program holds the port: `mulebox service logs dashboard` | you |

## Tray

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `tray.failed` | 1 | the icon in the desktop's bar could not be put there, shown or hidden | `mulebox tray status` says what is there; `mulebox tray install` puts it right | you |
| `tray.not_installed` | 2 | mulebox has no icon in this desktop's bar | `mulebox tray install` | you |
| `tray.no_systemd` | 4 | this login has no systemd user services, which start and stop the icon | `mulebox status --bar --follow` prints the same facts for a bar of your own (docs/desktop-bar-linux.md) | you |
| `tray.program` | 1 | the icon's program is not to be had for this machine | the lines above say why; `mulebox tray install` tries again | you |
| `tray.unsupported` | 2 | this system's bar cannot have mulebox's icon | `mulebox status --bar` prints the same facts | you |

## GitHub runners

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `runner.usage` | 2 | the runner command was not used as it can be | `mulebox runner <command> --help` shows how | you |
| `runner.failed` | 1 | a runner operation failed on the node | `mulebox runner list`; `mulebox service logs worker` on the node shows why | you |
| `runner.download` | 1 | the GitHub runner could not be downloaded or checked | run it again; if it repeats, ask your user to check the node's network | you, then the user |
| `runner.place` | 1 | an isolated runner's container could not be made or run | `mulebox machine check <node>`; Docker must answer on the node | you |
| `runner.poll_paused` | 1 | the node stopped reading GitHub's queue for a while | nothing to do: GitHub asked to wait or the token is near its hourly limit; it goes on | you |
| `runner.refused_run` | 1 | the runner refused a run not from its own accounts | nothing on this runner: such a run belongs on GitHub's machines | you |
| `github.failed` | 4 | `gh` or GitHub refused or could not answer | `gh auth status` shows the login; the account must be an admin of the repository | you |
| `hook.failed` | 1 | a runner hook could not hold a build slot | re-run the job on GitHub; `mulebox service logs worker` on the node shows why | you |
| `hook.refused` | 1 | the coordinator refused the runner's slot | `mulebox queue` and `mulebox machine list` show what the node holds; re-run the job | you |
| `hook.ended` | 1 | the runner's reservation ended before it got a slot | re-run the job on GitHub; `mulebox queue` shows what ended it | you |
| `hook.timeout` | 1 | the runner waited too long for a build slot | `mulebox queue` shows what holds the slots; raise MULEBOX_HOOK_TIMEOUT_MIN if it should wait longer | you |
| `hook.cancelled` | 1 | GitHub cancelled the run while it waited for a build slot | nothing to do: its place in line was given up; GitHub's `timeout-minutes` counts the wait, so set it with the queue in mind | you |

## A fault in mulebox

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `mulebox.internal` | 1 | mulebox failed in a way it did not expect | run it again with MULEBOX_DEBUG=1 for the trace, then `mulebox feedback guide` | you |

## Remote access (from away)

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `remote.not_installed` | 2 | mulebox-link (dev machine) or mulebox-gateway (node) is not installed | for the owner, at home: `mulebox setup <node>` installs both; docs/install.md, Pairing a dev machine, says what it needs | the user |
| `remote.store` | 1 | the gateway's store on the node is missing, unsafe or cannot be run as its user | for the owner: the one sudo step in docs/install.md, Pairing a dev machine, makes the gateway's user, store and rule | the user |
| `remote.internal` | 1 | the gateway failed in a way it did not expect | run it again once; if it fails again, `mulebox feedback guide` | you |
| `remote.request_invalid` | 4 | the gateway could not read the request | `mulebox doctor`: the dev machine and the node must be on the same mulebox | you |
| `remote.device_invalid` | 4 | the device's name, key or projects are not valid, or its key is paired under another name | `mulebox remote pair` again; `--name` takes letters, digits, dots, dashes and underscores. A project: its name as `.mulebox.yml` has it | you |
| `remote.not_paired` | 4 | no paired device has that name or key | ask your user to pair this dev machine at home: `mulebox remote pair` at its terminal, with a code from their authenticator app. Nothing from away can; until then run nothing heavy here. A name typed wrong: `mulebox remote list` shows the names, at home | the user |
| `remote.revoked` | 4 | the device was revoked | ask your user to pair this dev machine at home: `mulebox remote pair` at its terminal, with a code from their authenticator app. Nothing from away can; until then run nothing heavy here | the user |
| `remote.trust_expired` | 4 | the device's trust ran out (30 days unused or 90 in all) | ask your user to pair this dev machine at home: `mulebox remote pair` at its terminal, with a code from their authenticator app. Nothing from away can; until then run nothing heavy here | the user |
| `remote.two_factor_unset` | 2 | 2FA is not set up on the node, so it can check no code | for the owner, at home: `mulebox 2fa setup` at a dev machine's terminal turns it on, no relay needed; `--on-page` ends on the dashboard, in Settings, 2FA. Then run this again | the user |
| `remote.two_factor_owner_step` | 4 | 2FA is off, and turning it on needs your user, once | ask your user to run `mulebox 2fa setup` at their terminal, at home, or show them the one sudo line it printed for the node's terminal; `mulebox 2fa status` says when it is on, then run this again | the user |
| `remote.two_factor_unsupported` | 4 | the queue's node cannot keep the 2FA secret out of its jobs' reach: it does not run Linux | nothing to do: tell your user that 2FA needs the queue on a Linux node | you, then the user |
| `remote.two_factor_set` | 4 | 2FA is set up already | nothing to do: `mulebox 2fa status`; for a new phone your user resets it at the node (docs/install.md, Two-factor codes) | you, then the user |
| `remote.setup_key_wrong` | 4 | that is not the one-time key of the 2FA setup | for your user: type the key again as their terminal shows it | the user |
| `remote.setup_key_expired` | 4 | no one-time key of the 2FA setup is waiting: it was used, ran out (15 minutes) or had five wrong tries | for your user: `mulebox 2fa setup --on-page` again gives a new key | the user |
| `remote.code_needed` | 4 | this needs your user: a 2FA code, or the QR code at a terminal | ask your user, only if they want this done, for the code their authenticator app shows now, and run the same command with `--code <code>`; or they run it themselves at a terminal. One code is for one action | the user |
| `remote.setup_programs` | 2 | the node has no mulebox-gateway of this mulebox's version | `mulebox setup <node>` puts it in place; then `mulebox remote setup` again | you |
| `remote.no_relay` | 2 | no relay is named for remote access | ask your user whether a relay is set up on their VPS, and its name: `mulebox remote setup --relay <name>`, at home; if not, docs/relay.md starts one with `mulebox relay plan` on the VPS | the user |
| `remote.setup_owner_step` | 4 | the steps of remote access that need root wait for your user | show your user the one sudo line `mulebox remote setup` printed: they run it at the node's terminal, type the relay's home token and scan the 2FA code; then `mulebox remote setup` again | the user |
| `remote.setup_unsigned` | 2 | this mulebox has no signed release, whose files the owner's sudo step checks | run `mulebox remote setup` from a released mulebox | you |
| `remote.relay_switch` | 1 | the relay on the VPS could not be switched by `mulebox away` | for your user: `sudo "$(command -v mulebox)" relay install` again on the VPS writes the rule that lets `mulebox away` switch it with no password; `mulebox relay check <name> --vps <vps>` says what else is wrong | the user |
| `remote.relay_held` | 4 | nodes in other places keep the relay on, so it cannot be started for a time | start it until it is turned off, or for your user, at home: `mulebox remote nodes off` first, which cuts those nodes off | you, then the user |
| `remote.vps_unknown` | 2 | `mulebox away` does not know the VPS of the relay | ask your user which ssh name the relay's VPS has, and give it once: `mulebox away on --vps <ssh name>` | the user |
| `remote.code_wrong` | 4 | the 2FA code was wrong or already used | ask your user for the code the app shows now; a code works once, for its 30 s | the user |
| `remote.code_locked` | 4 | too many wrong 2FA codes: none is taken for 15 minutes, from away twice as long each time in a row, up to a day | wait the time the message gives, then ask your user for one new code; a wait is not shortened by trying | you, then the user |
| `remote.pairing_expired` | 4 | no pairing waits for a code (10 minutes passed, or another began) | `mulebox remote pair` again | you |
| `remote.not_allowed` | 4 | this is not open from away: only job requests of the device's own projects are | nothing turns this on: from away a dev machine sends, follows, cancels and fetches its own jobs and reads the queue. Tell your user what you wanted done; steering, settings and the owner's commands work at home, where this dev machine reaches the node over ssh | you, then the user |
| `remote.project_not_allowed` | 4 | this device may not use that project from away | ask your user for one code from their authenticator app, then `mulebox check --code <code>`: it adds the project from here, once; or at home `mulebox remote projects --add <project>` | the user |
| `remote.apple_refused` | 4 | a job sent from away cannot run on macOS: a Mac has no container to wall it off from the home network | nothing turns this on: send it at home, where the dev machine reaches the node over ssh, and tell your user it waits for that; the project's Linux jobs run from away | you, then the user |
| `remote.compose_refused` | 4 | compose jobs from away are off for this device and project: the owner allows them per project, and such a job then runs walled | ask your user to allow it, once, with a code from their authenticator app: at home `mulebox remote projects --compose-on <project>`; or on the dashboard's page Remote access, Devices, this device, the project, Compose from away, which `mulebox dashboard open` shows from away too where the node's gateway takes it (the refusal says so). Then send the job again; until then it runs only at home | the user |
| `remote.ask_declined` | 4 | your user was asked to allow this from away and said not now; the same is refused, without asking them again, for 7 days | go on without this job, or run it at home; if your user changes their mind, they allow it on the page Remote access (`mulebox dashboard open`), which holds at once | you, then the user |
| `remote.ask_unknown` | 4 | there is no such question to the owner, or it is another dev machine's; one ends 7 days after it was last asked | send the job again: the refusal gives a new question where one is needed | you |
| `remote.compose_build` | 4 | a compose job from away builds an image (`build:`) and the node that claimed it cannot build walled: its builder rule is missing or its probe failed | ask your user: at home, `mulebox setup <node>` prints the one sudo line that installs the rule, which they run on the node; `mulebox doctor` says when builds from away work, then send the job again. Until then it runs only at home | the user |
| `remote.registry_private` | 4 | a compose job from away pulls images only from registries at public addresses | nothing turns this on: name an image from a public registry, or send the job at home | you |
| `remote.limit` | 4 | this device is at one of its limits from away (sessions, uploads at once, watch streams or queued jobs) | wait for one of this dev machine's jobs or streams to end, then run it again; if it stays in the way, tell your user: they raise it with a code, at home, on the dashboard's page Remote access, Settings, or with `mulebox remote-gateway limits` on the node | you, then the user |
| `remote.away_off` | 3 | away mode is off, so the node holds no connection to the relay, or the relay is stopped | at home the node only did not answer in time: wait a moment and run it again. Away, tell your user: away mode is off or has ended, and only `mulebox away on`, on a dev machine at home, turns it on, with a code from their authenticator app. Jobs already sent go on; send no more until then, and build nothing here | you, then the user |
| `remote.nodes_off` | 3 | nodes in other places are switched off on the coordinator's node, so the gateway lets none in | for the owner, at home: `mulebox remote nodes on`, with a code from the authenticator app; the node then connects by itself | the user |
| `remote.node_name` | 4 | a node at home and a node in another place cannot have one name, as jobs belong to a node by its name | for the owner: revoke it (`mulebox remote revoke <name>`) and add it again under another name | the user |
| `remote.gateway_old` | 4 | the node's gateway is from before what was asked | for the owner, at home: `mulebox setup <node>` upgrades the node and its gateway; until then `mulebox away on --for 12h` works as before | the user |
| `remote.relay_not_given` | 4 | this machine does not use that relay | `mulebox remote status` at home asks the node which relay this dev machine uses and says it; for the owner: the node's dashboard, Remote access, Who uses which, gives it another | you, then the user |
| `remote.relay_unset` | 2 | no relay is set on the node yet, or none with that id | for the owner, at home: add it on the node's dashboard, Remote access, or `mulebox remote setup`; docs/relay.md installs one | the user |
| `remote.relay_changed` | 4 | the relay is not at the address you were shown beside its name | nothing was opened and no code was used: look at the relays again (`mulebox away status`, or the dashboard's Remote access), as a name may be another relay's now, then ask once more | you |
| `remote.relay_off` | 1 | the relay is off, or no longer knows this node's home token | for the owner: `mulebox dashboard open --relay` on a dev machine starts the relay; if it runs, `sudo mulebox relay home list` on the VPS shows whether it still knows the node | the user |
| `remote.relay_unreachable` | 1 | the node could not reach the relay | `mulebox relay check <name>` from a dev machine says what is wrong on the way; and check that the node has internet | you |
| `remote.session_ended` | 3 | the session reached its longest time (24 hours) | run the command again: it opens a new session | you |
| `remote.session` | 3 | the session with the node broke: its inner TLS failed or the connection was cut | run the command again; if it fails each time, the relay or a network on the way changes the bytes, and nothing reaches the node | you |
| `remote.entry_down` | 1 | the gateway could not reach the coordinator on the node | for the owner: `mulebox status` on the node says whether mulebox is off there (`mulebox on` turns it on); if it is on, `mulebox service restart coordinator` there; its service holds the remote entry in /var/lib/mulebox-remote (docs/install.md, The gateway's service). Then send the job again | the user |

## The relay

| Code | Exit | What it means | Fix | Who |
| --- | --- | --- | --- | --- |
| `relay.unreachable` | 3 | the relay did not answer, or its address is not valid | check that this machine is online, then run it again, once or twice. If it stays, tell your user: the relay may be stopped; `mulebox relay status` on the VPS, which works from anywhere, says so and `sudo mulebox relay on` starts it | you, then the user |
| `relay.refused` | 3 | the relay refused the connection (over its limits, or not accepted by the node) | wait a minute and run it again, once or twice. If it stays, tell your user: the node may have lost its connection to the relay; `mulebox relay status` on the VPS, which works from anywhere, says which homes are connected | you, then the user |
| `relay.not_root` | 2 | this relay command changes the VPS and needs root | for the owner, on the VPS: `sudo mulebox relay <command> ...`; until the relay is installed there, `sudo "$(command -v mulebox)" relay ...` | the user |
| `relay.unsupported` | 2 | the relay runs on a Linux VPS with systemd | use a Linux VPS with systemd (docs/relay.md) | you |
| `relay.web_server` | 2 | no single web server (nginx or Caddy) serves the VPS's ports 80 and 443, or its configuration fails its own check | `--web-server nginx` or `--web-server caddy` names it; mulebox installs none | you |
| `relay.name_taken` | 4 | another site of the web server already serves the relay's name | give the relay a name of its own, such as a new subdomain | you |
| `relay.conflict` | 4 | a file mulebox did not write is where install would write | move that file away if it is not needed, or add the site by hand from `mulebox relay plan --print` | you |
| `relay.dns` | 4 | the relay's name has no DNS record, or points elsewhere | for the owner: an A record for the name to the VPS (docs/relay.md), then `mulebox relay plan` again | the user |
| `relay.plan_changed` | 4 | the VPS changed since the plan given to install was made | `mulebox relay plan` again, read it, then `install --expect <its digest>` | you |
| `relay.check` | 1 | a check of `mulebox relay check` failed | each failed check names its own fix; `mulebox relay check` again after it | you |
| `relay.name` | 2 | the relay's name is not a domain name, or no public address was found to make one | give `--name m.example.com`, or `--ip <the VPS's public IPv4>` for a name under sslip.io | you |
| `relay.not_installed` | 2 | the relay is not installed on this machine | for the owner, on the VPS: `mulebox relay install`; docs/relay.md | the user |
| `relay.config` | 2 | the relay's settings file is not valid | correct the key the message names in /etc/mulebox-relay/relay.json; `mulebox-relay check` checks it | you |
| `relay.web_check` | 1 | the web server's own check refused the relay's site; every change was put back | read the web server's message; `sudo nginx -t` or `caddy validate --config /etc/caddy/Caddyfile` shows it again | you |
| `relay.certificate` | 1 | the relay's certificate could not be had | check that the name's DNS record points at the VPS and port 80 reaches it; or give `--cert` and `--key` (docs/relay.md) | you |
| `relay.home` | 4 | no home has that name, or one has it already | `mulebox relay home list` shows the homes; `--replace` gives one a new token | you |
| `relay.state` | 1 | the relay's folder or homes file is missing or unsafe | for the owner: `mulebox relay install` again makes /var/lib/mulebox-relay (mode 700, the relay's user) | the user |
| `relay.listen` | 1 | the relay could not listen on its address | another program holds the port: give `mulebox relay install --port <port>` | you |
| `relay.docker` | 1 | the relay in Docker cannot be had: Docker missing or not running, or no image for this version | for the owner: install and start Docker, or give `--image`; or install the relay as a program (leave out `--docker`); docs/relay.md, In Docker | the user |
| `relay.failed` | 1 | a step of the relay's install or service failed | read the message; `mulebox relay status` and `journalctl -u mulebox-relay` on the VPS show the relay's state | you |
