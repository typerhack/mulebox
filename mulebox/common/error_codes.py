"""Every error code mulebox prints, with its exit code, meaning and default fix: one table.

design.md, Errors with a code and a fix. Codes are dotted words, `area.what`. A released code
is never renamed or reused; a new case gets a new code. docs/errors.md (error_docs.py) and
`mulebox contract` are made from this table, and tests/common/test_error_codes.py ties every
code the code names to it. The exit codes are the contract's (client/report.py); a code refines one, never
replaces it.
"""

from __future__ import annotations

from dataclasses import dataclass

USAGE, UNREACHABLE, REFUSED, FAILED, NOT_STARTED = 2, 3, 4, 1, 5


@dataclass(frozen=True)
class Code:
    name: str
    exit: int
    meaning: str
    fix: str


_ALL = (
    Code("config.missing", USAGE, "no .mulebox.yml here or in a folder above",
         "`mulebox init` writes one for this project"),
    Code("config.invalid", USAGE, ".mulebox.yml is not valid",
         "correct the key the message names; `mulebox doctor` checks the whole file"),
    Code("config.client", USAGE, "this dev machine's client.toml is missing or not valid",
         "`mulebox setup <host>` writes it; or correct the key the message names"),
    Code("usage.invalid", USAGE, "the command was not used as it can be",
         "`mulebox <command> --help` shows how"),
    Code("project.snapshot", USAGE, "the worktree could not be packed for the node",
         "run it in the project's git worktree, after its first commit"),
    Code("project.not_git", USAGE, "the folder is not in a git worktree",
         "run it in the project's git checkout"),
    Code("project.no_commit", USAGE, "the repository has no commit yet",
         "commit once, then run it again"),
    Code("project.too_large", USAGE, "the worktree is over the node's upload limit",
         "leave build output and data out of git (.gitignore), or name them in `exclude:`"),
    Code("node.unreachable", UNREACHABLE, "the node did not answer; the job was not run",
         "`mulebox doctor`, then ask your user to check that the node is on and reachable"),
    Code("node.timeout", UNREACHABLE, "the node took too long to answer",
         "run it again; if it keeps happening, `mulebox doctor`"),
    Code("node.connection_lost", UNREACHABLE,
         "the live view lost the node; the job goes on there",
         "`mulebox wait <job-id>` gets its result"),
    Code("node.protocol", REFUSED, "the node's answer could not be read",
         "`mulebox doctor` compares the versions; `mulebox setup <host>` brings the node up"),
    Code("node.refused", REFUSED, "the node refused the request",
         "read the message; if it is not clear, tell your user"),
    Code("node.too_old", REFUSED, "the node's mulebox is too old for what was asked",
         "`mulebox setup <host>` upgrades it to this dev machine's mulebox"),
    Code("node.internal", REFUSED, "the node failed on the request",
         "run it again once; if it fails again, `mulebox feedback guide`"),
    Code("request.invalid", REFUSED, "the node found the request not valid",
         "`mulebox <command> --help`; if the command is right, `mulebox feedback guide`"),
    Code("request.not_found", REFUSED, "what the request names does not exist on the node",
         "check the name: `mulebox queue` lists jobs, `mulebox machine list` nodes, "
         "`mulebox projects` projects"),
    Code("request.conflict", REFUSED, "the request does not fit the state it found",
         "`mulebox queue` shows the state now; try again once it changed"),
    Code("request.too_large", REFUSED, "the request is over the node's size limit",
         "send less: fewer or smaller files"),
    Code("job.not_found", REFUSED, "the node has no job with that id",
         "`mulebox queue` lists the jobs; an id is printed by `check --detach`"),
    Code("job.no_files", REFUSED, "the job has no kept files to fetch",
         "name them with `keep:` in .mulebox.yml or `--keep <path>`, then run the job again; "
         "kept files stay 7 days (`files_days`)"),
    Code("job.no_node", REFUSED, "no node offers what the job needs, so it would wait forever",
         "`mulebox doctor` shows what each node offers; change `needs:`, or ask your user "
         "to set a node up for it"),
    Code("job.too_big", REFUSED, "no node has room for the job's `size:`",
         "lower `size:` in .mulebox.yml; `mulebox machine list` shows each node's cores"),
    Code("job.not_yours", REFUSED, "the job was sent by another dev machine or is a GitHub "
         "run, so steering it is your user's call", "tell your user which job and what you "
         "would change; they steer it from the dashboard or their own terminal"),
    Code("gate.owner_only", REFUSED, "the node's default for smart or standard CI is the "
         "owner's to change, not a device key's", "switch your project instead (`mulebox gate "
         "off`), or tell your user what you would change"),
    Code("mirrors.invalid", USAGE, "a Docker image source is not one: an address such as "
         "mirror.example.com, or docker.io for Docker Hub", "correct the source the message "
         "names; `mulebox mirrors` shows the list"),
    Code("light.no_node", USAGE, "no node of that name has connected", "correct the name; "
         "`mulebox light` lists the nodes"),
    Code("light.no_slices", REFUSED, "the node cannot have a light place: its jobs do not run in "
         "slices of their own, or it is in another place", "turn job slices on for the node first "
         "(docs/install.md), or leave it without one"),
    Code("light.not_named", USAGE, "the job is not one set to always take a slot", "nothing to "
         "do: its own runs already decide; `mulebox light` shows them"),
    Code("light.changed", REFUSED, "the light jobs changed since the page read them",
         "look at the list again and make the change on it"),
    Code("boost.code_needed", REFUSED, "a third boost in a row of one project's jobs needs "
         "your user's 2FA code", "tell your user which job and what the boost would change, and "
         "ask them to run the command themselves at their terminal, where it asks the code "
         "unshown; or offer them a higher level for the project instead, which they set "
         "(`mulebox project priority <project> <level>`)"),
    Code("placement.code_needed", REFUSED, "this change of the order of nodes would send more "
         "source code away from home, which takes your user's 2FA code", "propose the change to "
         "your user; they run the command at their terminal, where it asks the code unshown"),
    Code("node.why_needed", REFUSED, "an agent picked a node, or suggested an "
         "order of nodes, and did not say why",
         "add --why \"<why>\", or leave it to the order of nodes"),
    Code("node.project_not_allowed", REFUSED, "that node is in another place and your user has not "
         "allowed this project there", "send the job without --on or --prefer; for the owner, at "
         "home: `mulebox remote projects --device <node> --add <project>`, with a code from the "
         "authenticator app"),
    Code("node.pick_refused", REFUSED, "your user lets no agent pick a node, or not this one",
         "send the job without --on or --prefer; tell your user if it matters"),
    Code("node.pick_owner", REFUSED, "an agent answered a pick or a suggested order that "
         "waits for your user", "tell your user what and why; they answer on the dashboard, or run "
         "`mulebox nodes approve <job or system>` at their terminal"),
    Code("placement.changed", REFUSED, "the order of nodes, or the nodes, changed while the code "
         "was checked, so nothing was saved", "look at `mulebox nodes order`, then ask again with "
         "a new code"),
    Code("order.code_needed", REFUSED, "the order rules and project levels are your user's: a "
         "change from a dev machine's key needs their 2FA code", "propose the change to your "
         "user; they make it on the dashboard, or run the command at their terminal, where it "
         "asks the code unshown"),
    Code("retire.blocked", REFUSED, "something still holds the project: a job of it waits, "
         "runs or is paused, a GitHub run is reserved, the project is paused or kept (the pin), "
         "or a failed job of it is kept for a rerun", "wait for what the message names to end, "
         "or ask your user to resume or stop keeping the project; then retire it again"),
    Code("retire.code_needed", REFUSED, "retiring this project removes kept files, which cannot "
         "be made again, so it is your user's call", "tell your user which project and the kept "
         "files the preview names; they retire it on the dashboard, or run `mulebox project "
         "retire <project> --yes` at their terminal, where it asks their code unshown"),
    Code("retire.already", REFUSED, "the project is retired already",
         "`mulebox projects --retired` shows it and each node's cleanup"),
    Code("retire.owner_only", REFUSED, "retiring by itself is the owner's setting, not a "
         "device key's", "tell your user what you would set; they set it in the dashboard's "
         "settings window, under Retiring"),
    Code("node.unknown", REFUSED, "no node has that name",
         "`mulebox machine list` names the nodes"),
    Code("setup.failed", FAILED, "setting up or upgrading the node did not finish",
         "fix what the message names and run the same command again"),
    Code("data.fetch", FAILED, "what the project keeps fresh could not be fetched, and no copy is young enough",
         "read the message and the end of its output; try `fetch:` of `data:` by hand, then "
         "`mulebox guide data`"),
    Code("data.not_here", FAILED, "`mulebox data` ran on a machine that is no node",
         "call it from a job or a GitHub run on the node; `mulebox guide data`"),
    Code("feedback.failed", USAGE, "the feedback draft or post could not be made",
         "read the message; `mulebox feedback guide` has the steps"),
    # A job that could not start (exit 5): the worker's last word in its log (common/start_note.py).
    Code("start.failed", NOT_STARTED, "the node could not start the job; no project code ran",
         "run it again; if it fails the same way, `mulebox machine check <node>`"),
    Code("toolchain.failed", NOT_STARTED, "a pinned toolchain is missing or would not install",
         "pin a version the node has (the log lists them), or check that the version exists"),
    Code("compose.refused", NOT_STARTED, "the node refuses something in the compose files",
         "`mulebox doctor` shows what the node refuses; change the compose files"),
    Code("docker.failed", NOT_STARTED, "a Docker command failed on the node",
         "`mulebox machine check <node>`; if Docker is down, ask your user to start it there"),
    Code("images.unreachable", NOT_STARTED, "the node could not fetch an image over the network",
         "ask your user to check the node's network; `mulebox doctor` checks the registries"),
    Code("install.failed", NOT_STARTED, "the project's `install:` failed, so its code did not run",
         "read the install output above it; fix the lockfile or the `install:` line. A network "
         "error there (ETIMEDOUT, ECONNRESET, could not resolve) is the node's: search "
         "docs/troubleshooting.md for its words"),
    Code("xcode.missing", NOT_STARTED, "the Xcode a job pins is not on the Mac node",
         "`mulebox doctor` lists each Mac's Xcodes; pin one of them with `xcode:`"),
    Code("simulator.missing", NOT_STARTED, "no simulator runtime the job asks for is on the node",
         "`mulebox doctor` lists the runtimes; pin one of them"),
    Code("download.failed", NOT_STARTED, "a download the job needs failed",
         "run it again; if it repeats, ask your user to check the node's network"),
    Code("job.spec", NOT_STARTED, "the node could not use the job's settings",
         "`mulebox doctor` checks .mulebox.yml against the node"),
    Code("job.workspace", NOT_STARTED, "the node could not set up the job's folder",
         "run it again; if it repeats, `mulebox machine check <node>`"),
    Code("job.executor", NOT_STARTED, "the node could not start the job's process",
         "`mulebox machine check <node>`; ask your user for `mulebox service logs worker` there"),
    # mulebox-slices, the root service that keeps each job in a slice of its own (M16.14): the
    # worker's words for its refusals (worker/slices_client.py); a job then runs as before.
    Code("slices.unavailable", NOT_STARTED, "mulebox-slices did not answer on the node",
         "`mulebox machine slices status <node>`; without it jobs run as before"),
    Code("slices.refused", NOT_STARTED, "mulebox-slices refused a request mulebox sent",
         "`mulebox feedback guide`, with the code in the message"),
    Code("slices.not_owner", NOT_STARTED, "mulebox-slices answers only the node's owner",
         "run the worker as the user mulebox-slices was installed for, or install it again"),
    Code("slices.protocol", NOT_STARTED, "the worker and mulebox-slices speak no version in common",
         "`mulebox setup <host>` brings both to this mulebox"),
    Code("slices.too_many", NOT_STARTED, "64 job slots are open on the node",
         "let jobs end; the worker closes slots of jobs it no longer holds every minute"),
    Code("slices.systemd", NOT_STARTED, "systemd refused what mulebox-slices asked of it",
         "ask your user for `journalctl -u mulebox-slices` on the node"),
    Code("slices.busy", NOT_STARTED, "mulebox-slices had too many requests at once",
         "nothing: the worker asks again with the next round"),
    Code("slices.no_slot", NOT_STARTED, "the job's slot is no longer open",
         "nothing: the job ended, or the sweep closed its slot"),
    # The node's own commands and services, read by its owner.
    Code("node.config", USAGE, "this node's node.toml is missing or not valid",
         "correct the key the message names in node.toml; `mulebox setup <host>` from a dev "
         "machine writes it"),
    Code("node.store", USAGE, "the coordinator's store could not be opened",
         "`mulebox service status` on the node; `mulebox setup <host>` from a dev machine on "
         "the newest mulebox installs or upgrades it"),
    Code("node.unsafe_path", FAILED, "mulebox refused a path outside its roots or unsafe to touch",
         "nothing to force: mulebox only writes inside its roots; `mulebox feedback guide` if a "
         "path of its own was refused"),
    Code("service.failed", FAILED, "a mulebox service could not be installed or controlled",
         "`mulebox service status` and `mulebox service logs <name>` show why"),
    Code("upgrade.not_newer", REFUSED, "the node runs that version or a newer one, and an "
         "upgrade from away goes forward only", "ask for a newer release; a downgrade is the "
         "owner's, at home with `mulebox setup`"),
    Code("upgrade.not_signed", REFUSED, "the release has no signed manifest yet",
         "wait for the owner to sign the release, then ask once more; never ask in a loop"),
    Code("upgrade.fetch_failed", FAILED, "the node could not download the release from GitHub",
         "the message names the address and what the node got; ask again once the node "
         "reaches github.com"),
    Code("upgrade.check_failed", REFUSED, "a signature, version or digest of the release did "
         "not match", "do not retry: it may be an attack; tell the owner, who checks the release "
         "on GitHub"),
    Code("upgrade.unsupported", REFUSED, "a part on the way is too old to upgrade from a release",
         "upgrade the node once at home with `mulebox setup`"),
    Code("upgrade.at_home", USAGE, "an upgrade is asked from away only through the relay; at "
         "home it is the owner's, over ssh", "at home: `mulebox setup <node> --when-idle`"),
    Code("upgrade.no_answer", UNREACHABLE, "the node did not answer for longer than an install "
         "takes, so how the upgrade ended is not known yet", "`mulebox remote upgrade --follow "
         "<job>` once the node answers; never ask for the upgrade again meanwhile"),
    Code("upgrade.store_copy", FAILED, "the store could not be kept for an upgrade's trial, or "
         "put back after it", "free disk on the node and upgrade again; the message says what "
         "was found"),
    Code("worker.link", FAILED, "the worker could not reach its coordinator",
         "check `coordinator` in node.toml and that `ssh <coordinator>` works from this node; "
         "with `relay = true`, that nodes in other places are let in (`mulebox remote nodes`)"),
    Code("worker.key_refused", USAGE, "a worker key asked for something it may not do",
         "a worker key runs only `mulebox rpc`; set the worker up again with "
         "`mulebox setup <worker> --worker-of <coordinator>`"),
    Code("worker.key_invalid", USAGE, "the worker's name or public key is not valid",
         "give its name and one ssh public key line (`ssh-ed25519 AAAA...`) on stdin"),
    Code("device.key_refused", USAGE, "a dev machine's device key asked for something it may "
         "not do", "a device key runs only mulebox's requests; an owner's request takes the "
         "owner's own ssh login, which mulebox's owner commands use by themselves"),
    Code("device.key_invalid", USAGE, "the device's name or public key is not valid",
         "`mulebox device add` on the dev machine makes and sends both"),
    Code("remote.not_installed", USAGE, "mulebox-link (dev machine) or mulebox-gateway (node) "
         "is not installed", "for the owner: `mulebox setup <node>` installs both; docs/install.md, "
         "Pairing a dev machine, says what it needs"),
    Code("remote.store", FAILED, "the gateway's store on the node is missing, unsafe or cannot "
         "be run as its user", "for the owner: the one sudo step in docs/install.md, Pairing a "
         "dev machine, makes the gateway's user, store and rule"),
    Code("remote.internal", FAILED, "the gateway failed in a way it did not expect",
         "run it again once; if it fails again, `mulebox feedback guide`"),
    Code("remote.request_invalid", REFUSED, "the gateway could not read the request",
         "`mulebox doctor`: the dev machine and the node must be on the same mulebox"),
    Code("remote.device_invalid", REFUSED, "the device's name, key or projects are not valid, "
         "or its key is paired under another name", "`mulebox remote pair` again; `--name` "
         "takes letters, digits, dots, dashes and underscores"),
    Code("remote.not_paired", REFUSED, "no paired device has that name or key",
         "`mulebox remote list` shows the paired devices; pairing needs your user, at home"),
    Code("remote.revoked", REFUSED, "the device was revoked",
         "ask your user to pair it again at home with `mulebox remote pair`"),
    Code("remote.trust_expired", REFUSED, "the device's trust ran out (30 days unused or 90 "
         "in all)", "ask your user to pair it again at home with `mulebox remote pair`"),
    Code("remote.two_factor_unset", USAGE, "2FA is not set up on the node, so it can check no "
         "code", "for the owner: `mulebox 2fa setup` at their terminal turns it on, no relay "
         "needed; `--on-page` ends on the dashboard, in Settings, 2FA"),
    Code("remote.two_factor_owner_step", REFUSED, "2FA is off, and turning it on needs your "
         "user, once", "ask your user to run `mulebox 2fa setup` at their terminal, or show them "
         "the one sudo line it printed for the node's terminal; `mulebox 2fa status` says when it "
         "is on"),
    Code("remote.two_factor_unsupported", REFUSED, "the queue's node cannot keep the 2FA secret "
         "out of its jobs' reach: it does not run Linux", "nothing to do: tell your user that 2FA "
         "needs the queue on a Linux node"),
    Code("remote.two_factor_set", REFUSED, "2FA is set up already", "nothing to do: `mulebox 2fa "
         "status`; for a new phone your user resets it at the node (docs/install.md, Two-factor "
         "codes)"),
    Code("remote.setup_key_wrong", REFUSED, "that is not the one-time key of the 2FA setup",
         "for your user: type the key again as their terminal shows it"),
    Code("remote.setup_key_expired", REFUSED, "no one-time key of the 2FA setup is waiting: it "
         "was used, ran out (15 minutes) or had five wrong tries", "for your user: `mulebox 2fa "
         "setup --on-page` again gives a new key"),
    Code("remote.code_needed", REFUSED, "this needs your user: a 2FA code, or the QR code at a "
         "terminal", "ask your user only if they want this done; they give you one code from "
         "their authenticator app for this one action (`--code`), or run the command "
         "themselves at a terminal"),
    Code("remote.setup_programs", USAGE, "the node has no mulebox-gateway of this mulebox's "
         "version", "`mulebox setup <node>` puts it in place; then `mulebox remote setup` again"),
    Code("remote.no_relay", USAGE, "no relay is named for remote access",
         "ask your user whether a relay is set up on their VPS, and its name: `mulebox remote "
         "setup --relay <name>`; if not, docs/relay.md starts one with `mulebox relay plan`"),
    Code("remote.setup_owner_step", REFUSED, "the steps of remote access that need root wait "
         "for your user", "show your user the one sudo line `mulebox remote setup` printed: they "
         "run it at the node's terminal, type the relay's home token and scan the 2FA code; then "
         "`mulebox remote setup` again"),
    Code("remote.setup_unsigned", USAGE, "this mulebox has no signed release, whose files the "
         "owner's sudo step checks", "run `mulebox remote setup` from a released mulebox"),
    Code("slices.unsupported", REFUSED, "this node cannot hold job slices: it has no systemd "
         "or no cgroup v2", "nothing to do: its jobs keep today's layout, and a boost works as "
         "before (docs/design.md, A boost that reaches every part of a job)"),
    Code("slices.setup_programs", USAGE, "the node has no mulebox-slices of this mulebox's "
         "version", "`mulebox setup <node>` puts it in place; then `mulebox setup <node> "
         "--slices` again"),
    Code("slices.setup_owner_step", REFUSED, "installing the slices service needs root, once, "
         "from your user", "show your user the one sudo line `mulebox setup <node> --slices` "
         "printed: they run it at the node's terminal; then `mulebox setup <node> --slices` again"),
    Code("slices.setup_unsigned", USAGE, "this mulebox has no signed release, whose files the "
         "owner's sudo step checks", "run `mulebox setup <node> --slices` from a released "
         "mulebox"),
    Code("remote.relay_switch", FAILED, "the relay on the VPS could not be switched by `mulebox "
         "away`", "for your user: `sudo \"$(command -v mulebox)\" relay install` again on the VPS "
         "writes the rule that lets `mulebox away` switch it with no password; `mulebox relay "
         "check <name> --vps <vps>` says what else is wrong"),
    Code("remote.vps_unknown", USAGE, "`mulebox away` does not know the VPS of the relay",
         "give its ssh name once: `mulebox away on --vps <ssh name>`"),
    Code("remote.code_wrong", REFUSED, "the 2FA code was wrong or already used",
         "ask your user for the code the app shows now; a code works once, for its 30 s"),
    Code("remote.code_locked", REFUSED, "too many wrong 2FA codes: none is taken for 15 "
         "minutes", "wait the time the message gives; `mulebox remote list` works meanwhile"),
    Code("remote.pairing_expired", REFUSED, "no pairing waits for a code (10 minutes passed, or "
         "another began)", "`mulebox remote pair` again"),
    Code("remote.not_allowed", REFUSED, "this is not open from away: only job requests of the "
         "device's own projects are (docs/design.md, What a device may do)",
         "run it at home, where the dev machine reaches the node over ssh"),
    Code("remote.project_not_allowed", REFUSED, "this device may not use that project from away",
         "your user picks a device's projects at home (`mulebox remote projects`); away, one "
         "code from them adds this one: ask once, then `mulebox check --code <code>`"),
    Code("remote.apple_refused", REFUSED, "a job sent from away cannot run on macOS: a Mac has "
         "no container to wall it off from the home network", "run it at home, where the dev "
         "machine reaches the node over ssh"),
    Code("remote.compose_refused", REFUSED, "this device may not send this project's compose "
         "jobs from away: the owner gives that per project, and such a job then runs walled",
         "ask your user: at home, `mulebox remote projects --compose-on <project>` with one "
         "code; or run it at home"),
    Code("remote.compose_build", REFUSED, "a compose job from away builds an image (`build:`) "
         "and the node that claimed it cannot build walled: its builder rule is missing or its "
         "probe failed", "ask your user: `mulebox setup <node>` prints the one line that "
         "installs the rule, `mulebox doctor` says whether builds from away work; or run it at "
         "home"),
    Code("remote.registry_private", REFUSED, "a compose job from away pulls images only from "
         "registries at public addresses", "run it at home, or use a public registry"),
    Code("remote.limit", REFUSED, "this device is at one of its limits from away (sessions, "
         "uploads at once, watch streams or queued jobs)", "wait for one of its jobs or streams "
         "to end; for the owner: `mulebox remote-gateway limits` on the node shows and changes "
         "them"),
    Code("remote.away_off", UNREACHABLE, "away mode is off, so the node holds no connection to "
         "the relay", "at home the node only did not answer in time: wait a moment and run it again. "
         "Away from home, ask your user: away mode is turned on at home (`mulebox remote-gateway "
         "away on` on the node)"),
    Code("remote.nodes_off", UNREACHABLE, "nodes in other places are switched off on the "
         "coordinator's node, so the gateway lets none in", "for the owner: `mulebox remote "
         "nodes on` at home, with a code from the authenticator app"),
    Code("remote.node_name", REFUSED, "a node at home and a node in another place cannot have "
         "one name, as jobs belong to a node by its name", "for the owner: revoke it (`mulebox "
         "remote revoke <name>`) and add it again under another name"),
    Code("remote.session_ended", UNREACHABLE, "the session reached its longest time (24 hours)",
         "run the command again: it opens a new session"),
    Code("remote.session", UNREACHABLE, "the session with the node broke: its inner TLS failed or "
         "the connection was cut", "run the command again; if it fails each time, the relay or "
         "a network on the way changes the bytes, and nothing reaches the node"),
    Code("remote.entry_down", FAILED, "the gateway could not reach the coordinator on the node",
         "for the owner: `mulebox service status` on the node, then `mulebox service restart "
         "coordinator`; its service holds the remote entry in /var/lib/mulebox-remote "
         "(docs/install.md, The gateway's service)"),
    Code("relay.unreachable", UNREACHABLE, "the relay did not answer, or its address is not valid",
         "check this network reaches the relay's address (`mulebox remote status`), then again"),
    Code("relay.refused", UNREACHABLE, "the relay refused the connection (over its limits, or "
         "not accepted by the node)", "wait a minute and run it again"),
    Code("relay.not_root", USAGE, "this relay command changes the VPS and needs root",
         'for the owner, on the VPS: `sudo "$(command -v mulebox)" relay <command> ...`'),
    Code("relay.unsupported", USAGE, "the relay runs on a Linux VPS with systemd",
         "use a Linux VPS with systemd (docs/relay.md)"),
    Code("relay.web_server", USAGE, "no single web server (nginx or Caddy) serves the VPS's "
         "ports 80 and 443, or its configuration fails its own check",
         "`--web-server nginx` or `--web-server caddy` names it; mulebox installs none"),
    Code("relay.name_taken", REFUSED, "another site of the web server already serves the "
         "relay's name", "give the relay a name of its own, such as a new subdomain"),
    Code("relay.conflict", REFUSED, "a file mulebox did not write is where install would write",
         "move that file away if it is not needed, or add the site by hand from `mulebox relay "
         "plan --print`"),
    Code("relay.dns", REFUSED, "the relay's name has no DNS record, or points elsewhere",
         "for the owner: an A record for the name to the VPS (docs/relay.md), then `mulebox relay plan` again"),
    Code("relay.plan_changed", REFUSED, "the VPS changed since the plan given to install was "
         "made", "`mulebox relay plan` again, read it, then `install --expect <its digest>`"),
    Code("relay.check", FAILED, "a check of `mulebox relay check` failed",
         "each failed check names its own fix; `mulebox relay check` again after it"),
    Code("relay.name", USAGE, "the relay's name is not a domain name, or no public address was "
         "found to make one", "give `--name m.example.com`, or `--ip <the VPS's public IPv4>` "
         "for a name under sslip.io"),
    Code("relay.not_installed", USAGE, "the relay is not installed on this machine",
         "for the owner, on the VPS: `mulebox relay install`; docs/relay.md"),
    Code("relay.config", USAGE, "the relay's settings file is not valid",
         "correct the key the message names in /etc/mulebox-relay/relay.json; `mulebox-relay "
         "check` checks it"),
    Code("relay.web_check", FAILED, "the web server's own check refused the relay's site; "
         "every change was put back", "read the web server's message; `sudo nginx -t` or "
         "`caddy validate --config /etc/caddy/Caddyfile` shows it again"),
    Code("relay.certificate", FAILED, "the relay's certificate could not be had",
         "check that the name's DNS record points at the VPS and port 80 reaches it; or give "
         "`--cert` and `--key` (docs/relay.md)"),
    Code("relay.home", REFUSED, "no home has that name, or one has it already",
         "`mulebox relay home list` shows the homes; `--replace` gives one a new token"),
    Code("relay.state", FAILED, "the relay's folder or homes file is missing or unsafe",
         "for the owner: `mulebox relay install` again makes /var/lib/mulebox-relay (mode 700, "
         "the relay's user)"),
    Code("relay.listen", FAILED, "the relay could not listen on its address",
         "another program holds the port: give `mulebox relay install --port <port>`"),
    Code("relay.docker", FAILED, "the relay in Docker cannot be had: Docker missing or not "
         "running, or no image for this version",
         "for the owner: install and start Docker, or give `--image`; or install the relay as "
         "a program (leave out `--docker`); docs/relay.md, In Docker"),
    Code("relay.failed", FAILED, "a step of the relay's install or service failed",
         "read the message; `mulebox relay status` and `journalctl -u mulebox-relay` on the VPS "
         "show the relay's state"),
    Code("dashboard.lan", USAGE, "the dashboard's LAN mode is not ready",
         "set `lan_range` and `lan_address` under [dashboard] in node.toml"),
    Code("dashboard.password_wrong", REFUSED, "the dashboard's current password was wrong",
         "for your user, on the dashboard; forgotten, `mulebox dashboard password` on the node "
         "sets a new one"),
    Code("dashboard.password_changed", REFUSED, "the dashboard's password was changed by "
         "someone else during this change", "reload the page and try again"),
    Code("dashboard.password_wait", REFUSED, "too many wrong dashboard passwords from this "
         "device: none is taken for a while", "wait the time the message gives"),
    Code("dashboard.password_short", USAGE, "the new dashboard password is too short or too "
         "long", "10 to 1024 characters"),
    Code("dashboard.listen", FAILED, "the dashboard could not listen on its address",
         "the service tries again by itself; if it keeps failing, another program holds the "
         "port: `mulebox service logs dashboard`"),
    Code("tray.failed", FAILED, "the icon in the desktop's bar could not be put there, shown or "
         "hidden", "`mulebox tray status` says what is there; `mulebox tray install` puts it right"),
    Code("tray.not_installed", USAGE, "mulebox has no icon in this desktop's bar",
         "`mulebox tray install`"),
    Code("tray.no_systemd", REFUSED, "this login has no systemd user services, which start and "
         "stop the icon", "`mulebox status --bar --follow` prints the same facts for a bar of "
         "your own (docs/desktop-bar-linux.md)"),
    Code("tray.program", FAILED, "the icon's program is not to be had for this machine",
         "the lines above say why; `mulebox tray install` tries again"),
    Code("tray.unsupported", USAGE, "this system's bar cannot have mulebox's icon",
         "`mulebox status --bar` prints the same facts"),
    Code("runner.usage", USAGE, "the runner command was not used as it can be",
         "`mulebox runner <command> --help` shows how"),
    Code("runner.failed", FAILED, "a runner operation failed on the node",
         "`mulebox runner list`; `mulebox service logs worker` on the node shows why"),
    Code("runner.download", FAILED, "the GitHub runner could not be downloaded or checked",
         "run it again; if it repeats, ask your user to check the node's network"),
    Code("runner.place", FAILED, "an isolated runner's container could not be made or run",
         "`mulebox machine check <node>`; Docker must answer on the node"),
    Code("runner.poll_paused", FAILED, "the node stopped reading GitHub's queue for a while",
         "nothing to do: GitHub asked to wait or the token is near its hourly limit; it goes on"),
    Code("runner.refused_run", FAILED, "the runner refused a run not from its own accounts",
         "nothing on this runner: such a run belongs on GitHub's machines"),
    Code("github.failed", REFUSED, "`gh` or GitHub refused or could not answer",
         "`gh auth status` shows the login; the account must be an admin of the repository"),
    Code("hook.failed", FAILED, "a runner hook could not hold a build slot",
         "re-run the job on GitHub; `mulebox service logs worker` on the node shows why"),
    Code("hook.refused", FAILED, "the coordinator refused the runner's slot",
         "`mulebox queue` and `mulebox machine list` show what the node holds; re-run the job"),
    Code("hook.ended", FAILED, "the runner's reservation ended before it got a slot",
         "re-run the job on GitHub; `mulebox queue` shows what ended it"),
    Code("hook.timeout", FAILED, "the runner waited too long for a build slot",
         "`mulebox queue` shows what holds the slots; raise MULEBOX_HOOK_TIMEOUT_MIN if it "
         "should wait longer"),
    Code("hook.cancelled", FAILED, "GitHub cancelled the run while it waited for a build slot",
         "nothing to do: its place in line was given up; GitHub's `timeout-minutes` counts the "
         "wait, so set it with the queue in mind"),
    Code("mulebox.internal", FAILED, "mulebox failed in a way it did not expect",
         "run it again with MULEBOX_DEBUG=1 for the trace, then `mulebox feedback guide`"),
)
CODES: dict[str, Code] = {code.name: code for code in _ALL}

# The node's wire codes (interfaces-m1.md), as a reply from a coordinator older than 1.44 has
# only these: each read as the code it stands for.
FROM_WIRE = {"not_found": "request.not_found", "bad_request": "request.invalid",
             "conflict": "request.conflict", "no_worker": "job.no_node",
             "too_large": "request.too_large", "internal": "node.internal"}


def fix_for(name: str) -> str:
    return CODES[name].fix if name in CODES else CODES["mulebox.internal"].fix
