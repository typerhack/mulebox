# Troubleshooting

Start with `mulebox doctor` in the project's folder: it changes nothing, and it says whether the
file, the machine and the connection are fine. A failed job ends with a short summary, so read
the end of its output first; `mulebox logs <job-id> --summary` shows it again. What each exit
code means: [agents.md, section 1](agents.md#1-everyday-use-project-already-set-up).

## Connecting

| What you see | What to do |
| --- | --- |
| `client.toml: file not found` | The dev machine is not set up: [install.md, section 2](install.md#2-install-on-the-dev-machine) |
| `node unreachable: cannot connect to build-1 over ssh` (exit 3) | Run `ssh build-1 true`. It must succeed and ask nothing. mulebox's ssh never prompts, so log in once by hand to accept the host key, and load a key with a passphrase into your ssh agent. Check `coordinator` in `client.toml` too: the template's `build-1` is an example |
| `mulebox setup`: `this dev machine does not know a machine called ...` | The name is not one ssh can find. Give what you would type after `ssh`: a `Host` alias from `~/.ssh/config` (with `HostName <address>` under it), an address such as `192.168.1.50`, or `alice@192.168.1.50` |
| Unreachable (exit 3) or a machine offline after a reboot or a network drop, when it worked before | Its address probably changed: give it a fixed one and update the configs, [README, Give every machine a fixed address](../README.md#give-every-machine-a-fixed-address) |
| `mulebox setup`: `cannot reach ...` | The name is known but the machine does not answer: check it is on, on this network (or VPN), and runs an ssh server |
| `mulebox setup`: `cannot log in to ... without a prompt` | The machine answers but refuses the login: copy a key with `ssh-copy-id`, then `ssh <host> true` once |
| `node.toml: file not found` from `mulebox toolchain` on the dev machine | That command belongs to the node: run it there, [install.md, Toolchains](install.md#toolchains) |
| An agent in a sandbox (such as Codex) gets exit 3 or `cannot bind` while `ssh build-1 true` works in your own terminal | Your ssh config shares one connection per host (`ControlMaster` with a `ControlPath`), and the sandbox cannot make that socket. Since 1.59.3 mulebox notices it and uses a connection of its own for the agent; upgrade the dev machine. Nothing in your ssh config needs to change |
| `mulebox doctor` warns that client and node differ | Upgrade the older side: [install.md, Upgrade](install.md#upgrade) |

## Setting up a project

| What you see | What to do |
| --- | --- |
| `no .mulebox.yml here or in any parent directory` (exit 2) | Run it from the project, or write the file: [getting-started.md](getting-started.md#3-set-up-the-project) |
| `is not inside a git worktree` (exit 2) | mulebox uploads the files git knows about, so the project needs `git init` |
| `has no commits yet` (exit 2) | Commit once, then run it again. The job records the commit it came from |
| `no node offers docker` or another need (exit 4) | A person adds it to `capabilities` in `node.toml` and restarts the worker: [install.md, Node config](install.md#node-config) |
| `toolchain node ... is not installed on this worker` (exit 5) | Install that version on the node, or pin one it lists: [install.md, Toolchains](install.md#toolchains) |
| `snapshot is ... over the 1.1 GB upload limit` | Add generated folders to `.gitignore`, or to `exclude` in `.mulebox.yml` |

## Jobs

| What you see | What to do |
| --- | --- |
| `cargo: command not found` (or `go`, `uv`, `bun`; exit 127) on the node, though it runs in your shell there | The tool is installed in a home folder (rustup's `~/.cargo/bin`), which a login shell's profile adds to `PATH` and the mulebox service does not. Confirm: `ssh <node> 'ls ~/.cargo/bin'`. Fix, on the node, no sudo: add `job_path = ["~/.cargo/bin"]` to `~/.config/mulebox/node.toml`, above the first `[table]`; it applies from the next job ([install.md, Node config](install.md#node-config)). Then send the job again |
| The job fails on the node and passes on the dev machine | The usual causes: a file git ignores or a `.env` file, which are not uploaded; a tool that is only in your login shell's `PATH` (`command not found`, exit 127, and see [getting-started.md, section 2](getting-started.md#2-decide-where-the-projects-tools-come-from)); or macOS against Linux, such as the case of a file name |
| `queued, position 1; waiting: no node for this job is online` | Nothing starts until the worker is back: see the node section below |
| Waiting with no such line | Normal: there is one line for everyone. `mulebox queue` shows it. Use `--detach` to go on working |
| A running job shows no progress: no bar on its card, no `progress` in `mulebox status <job-id> --json`'s `activity` | Normal: nothing tells how far it is. Progress needs the test runner's own count (pytest's `[ 45%]`, Playwright's `[120/340]`), or a last passing run of the same job and command to count its tests against, or at least 3 passed runs for the stages' usual lengths. It comes once the job has that history; do not work one out from `usual` ([agents.md, 1a](agents.md#1a-time-limits)) |
| A GitHub job in a slot shows no progress | It needs 3 passed runs of the same repository and job to time its steps by, or the list of steps in the job's message, which the runner writes to its diary first; and a node and coordinator on 1.82 or later (`mulebox doctor` names their versions). It comes on its own after 3 passed runs |
| Progress says "about" and seems to stand still | An estimate (`source` `tests` or `stages`), not the runner's own count. A stage past its usual length holds there, and an estimate never says 100% while the job runs. The job is judged by its check-ins, not its progress |
| `stale` warning at the end | You edited files while it ran. The result belongs to the upload, so run it again |
| Exit 75, `interrupted` | The node restarted or the worker died. Run it again once |
| Exit 76, `stopped: stuck` | The job did nothing and nobody answered its question. It says nothing about your code: find what hangs, and run it again. |
| A job's log has expired | Logs are kept for 30 days by default: [install.md, Node config](install.md#node-config) |
| Containers refused, ports or caches behave oddly | [agents.md, 2a](agents.md#2a-projects-that-need-containers-compose) lists what is refused and why, and how ports and caches work |

## The node

| Problem | What to do |
| --- | --- |
| `git is required` | `sudo apt-get install git` on the machine, then run the same `mulebox setup` again |
| `Python cannot create virtual environments here` | `sudo apt-get install python3-venv` (or `python3.12-venv`), then rerun the installer |
| `Python 3.12 or newer is required` | install a newer Python and set `MULEBOX_PYTHON`, e.g. `MULEBOX_PYTHON=python3.12` |
| `'systemctl --user' does not work` | log in as the user over ssh or a desktop session; `su`/`sudo -u` sessions have no user manager |
| Services stop after logout or do not start at boot | `loginctl show-user alice -p Linger`; if `Linger=no`, run `sudo loginctl enable-linger alice` |
| Generated or edited `node.toml` does not validate | the error names the file and the field; fix it and rerun the installer |
| A service is not running | `mulebox service status` on the node, then `mulebox service restart worker` (or the one that stopped) |
| Job or worker errors | `mulebox service logs worker coordinator` (journalctl on Linux, `~/Library/Logs/mulebox/` on a Mac); `-f` follows |
| A Mac node runs nothing after a restart | its services start when its user logs in: turn on automatic login for that user, or log in once |
| `pip` inside the venv | use `~/.mulebox/venv/bin/python -m pip ...` (the venv is built in a temp folder and moved, so its `bin/pip` script may point at the old path) |
| Old venvs and copied wheels pile up | everything in `~/.mulebox/tmp/` is safe to delete by hand |
| `compose:` services cannot reach each other (`Host is unreachable`), or a published port resets, while `docker0` containers work | NetworkManager is managing Docker's `br-*` bridges and detaches their ports. Check with `journalctl -u NetworkManager \| grep detached`; `docker network create` with no mulebox shows the same thing. Fix, as root: put `[keyfile]` and `unmanaged-devices=interface-name:br-*;interface-name:veth*` in a file in `/etc/NetworkManager/conf.d/` and reload NetworkManager. New bridges then work; profiles left from before do no harm |
| npm, pnpm or `node` fail with `ETIMEDOUT` after about 3 s while `curl` reaches the same address | connections take longer than Node's limit per address (250 ms), as they can over a VPN or a slow network. Add `NODE_OPTIONS = "--network-family-autoselection-attempt-timeout=5000"` under `[job_env]` in `node.toml` and restart the worker |

## Remote access (from away)

| What you see | What to do |
| --- | --- |
| stderr says `going through the relay` while you are at home | The node did not answer on its ssh port within 2 s. `MULEBOX_ROUTE=ssh` forces ssh; check the node is on and on this network |
| `[remote.away_off]` (exit 3) | Away mode is off on the node. Your user turns it on at home, before leaving: `mulebox away on --for 12h` on the dev machine, with a code from their authenticator app ([install.md, Remote access, in order](install.md#remote-access-in-order)) |
| `[relay.unreachable]` or `[relay.refused]` (exit 3) | Check this network reaches the relay's address (`mulebox remote status`), wait a minute and run it again. A relay switched off answers like this too: away mode ended, or `mulebox away off` ran |
| `[remote.session]` or `[remote.session_ended]` (exit 3) | Run the command again. An upload or `mulebox fetch` goes on where it stopped |
| `[remote.entry_down]` (exit 1) | The gateway cannot reach the coordinator. On the node: `mulebox service status`, then `mulebox service restart coordinator` ([install.md, The gateway's service](install.md#the-gateways-service-remote-access-from-away)) |
| `[remote.not_allowed]` | That command works at home only: steering the line, `hold`, project and queue settings, `stats`, `usage`, `storage` and the owner's commands |
| `[remote.project_not_allowed]` | This dev machine may use from away only projects it ran at home before. Run the project once at home |
| A job sent from away fails to download or clone, and its log ends with `the proxy refused:` | A job from away reaches public addresses only, through mulebox's proxy ([install.md, Using it from away](install.md#the-gateways-service-remote-access-from-away)). A mirror or registry on the LAN, git over ssh, or a tool that ignores `HTTPS_PROXY` cannot work from away: use a public source, or run it at home |
| `mulebox away on` fails with `[remote.relay_switch]`, "a password is required" | The relay's VPS has no sudo rule for `mulebox away` (a relay installed before 1.79.0): the owner runs `sudo "$(command -v mulebox)" relay install` there again, which adds it (relay.md, On and off); the gateway's lock was turned off again |
| `[remote.apple_refused]` or `[remote.compose_refused]` | An Apple job, and for now a compose job, cannot be walled off from the home network, so it runs at home only |
| No node takes a job from away: `... takes a Linux node with Docker on mulebox 1.78.0 or later` | Upgrade a Linux node with Docker (`mulebox setup <node>`), or run the job at home |
| `[remote.revoked]` or `[remote.trust_expired]` | Pair again at home: `mulebox remote pair`, at a terminal, with the authenticator app |

## Reporting a problem

`mulebox feedback draft <job-id> --summary "what happened"` writes a report with personal details
removed and sends nothing. Read it before you share it: [agents.md, section 4](agents.md#4-reporting-what-mulebox-could-not-handle).

## A machine that rests

`mulebox machine list` shows a node `resting` (it takes no job) or `no docker` (it takes only
jobs without Docker) when one of its own checks fails, with what is wrong and the fix under the
table. The checks: free space under `min_free`, a folder it cannot write, `git` missing, systemd's
user manager not answering (linger off), Docker or Xcode not answering, or three jobs of different
projects in a row that could not start (a rest of 10 minutes). Fix it, then
`mulebox machine check <name>`: the node checks again at once and takes jobs if all pass.

## A warning that a machine is low on disk

Each worker reports the free space of the fullest disk holding its folders. Under 10% of the disk,
or 10 GB on a small disk, `mulebox doctor` and every command from a project warn, and the node
cleans up by its own rules (install.md, Disk use and cleanup on its own). Under its `min_free`
(5 GB unless set) it takes no job until there is room again (the next section). Beyond its rules:
`mulebox project clean` lists the branch folders no job has used for 14 days, and `--yes` removes
them; `mulebox project reset <project> --caches` also clears a project's package caches. Docker's
images are not mulebox's to remove, so `docker system df` on the machine shows what it holds.
