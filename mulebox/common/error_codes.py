"""Every error code mulebox prints, with its exit code, meaning and default fix: one table.

design.md, Errors with a code and a fix. Codes are dotted words, `area.what`. A released code
is never renamed or reused; a new case gets a new code. docs/errors.md (error_docs.py) and
`mulebox contract` are made from this table, and tests/common/test_error_codes.py ties every
code the code names to it. The exit codes are the contract's (client/report.py); a code refines one, never
replaces it. Those of remote access and the relay are in error_codes_remote.py.

A fix is passed on word for word by an agent. One that needs a person says what is off, who turns it
on and exactly where, from which place that works, and what to do after.
"""

from __future__ import annotations

from mulebox.common.error_code import (  # noqa: F401 - the exits and `who` are read from here
    FAILED,
    NOT_STARTED,
    REFUSED,
    UNREACHABLE,
    USAGE,
    Code,
    who,
)
from mulebox.common.error_codes_remote import REMOTE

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
    Code("node.unreachable", UNREACHABLE,
         "the node did not answer; the job was not run",
         "`mulebox doctor`, then ask your user to check that the node is on and reachable; "
         "away from home this dev machine needs remote access (`mulebox guide remote-setup`)"),
    Code("node.timeout", UNREACHABLE, "the node took too long to answer",
         "run it again; if it keeps happening, `mulebox doctor`"),
    Code("node.connection_lost", UNREACHABLE,
         "the live view lost the node; the job goes on there",
         "`mulebox wait <job-id>` gets its result"),
    Code("node.protocol", REFUSED, "the node's answer could not be read",
         "`mulebox doctor` compares the versions; `mulebox setup <host>` brings the node up"),
    Code("node.refused", REFUSED, "the node refused the request",
         "read the message; if it is not clear, tell your user"),
    Code("node.too_old", REFUSED,
         "the node's mulebox is too old for what was asked",
         "at home `mulebox setup <host>` upgrades it to this dev machine's mulebox; from away "
         "`mulebox remote upgrade <version>` does, with one code your user gives"),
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
    Code("gate.owner_only", REFUSED,
         "the node's default for smart or standard CI is the owner's to change, not a device "
         "key's",
         "switch your project instead (`mulebox gate off`), or tell your user what you would "
         "change: it is on the dashboard, in Settings, GitHub CI"),
    Code("mirrors.invalid", USAGE, "a Docker image source is not one: an address such as "
         "mirror.example.com, or docker.io for Docker Hub", "correct the source the message "
         "names; `mulebox mirrors` shows the list"),
    Code("light.no_node", USAGE, "no node of that name has connected", "correct the name; "
         "`mulebox light` lists the nodes"),
    Code("light.no_slices", REFUSED,
         "the node cannot have a light place: its jobs do not run in slices of their own, or "
         "it is in another place",
         "ask your user to turn job slices on for the node: `mulebox setup <node> --slices`, "
         "at home, prints the one sudo line they run; or leave it without a light place"),
    Code("light.not_named", USAGE, "the job is not one set to always take a slot", "nothing to "
         "do: its own runs already decide; `mulebox light` shows them"),
    Code("light.changed", REFUSED, "the light jobs changed since the page read them",
         "look at the list again and make the change on it"),
    Code("boost.code_needed", REFUSED, "a third boost in a row of one project's jobs needs "
         "your user's 2FA code", "tell your user which job and what the boost would change, and "
         "ask them to run the command themselves at their terminal, where it asks the code "
         "unshown; or offer them a higher level for the project instead, which they set "
         "(`mulebox project priority <project> <level>`)"),
    Code("placement.code_needed", REFUSED,
         "this change of the order of nodes would send more source code away from home, which "
         "takes your user's 2FA code",
         "propose the change to your user: they make it on the dashboard, in Settings, Nodes, "
         "Where jobs go, or run the command at their terminal, where it asks the code unshown"),
    Code("node.why_needed", REFUSED, "an agent picked a node, or suggested an "
         "order of nodes, and did not say why",
         "add --why \"<why>\", or leave it to the order of nodes"),
    Code("node.project_not_allowed", REFUSED,
         "that node is in another place and your user has not allowed this project there",
         "send the job without --on or --prefer; or ask your user to allow it at home, with a "
         "code from their authenticator app: `mulebox remote projects --device <node> --add "
         "<project>`, or on the dashboard's Remote access page, Devices, that node, Add a "
         "project"),
    Code("node.pick_refused", REFUSED,
         "your user lets no agent pick a node, or not this one",
         "send the job without --on or --prefer; if it matters, tell your user: they change it "
         "on the dashboard, in Settings, Nodes, Where jobs go, or with `mulebox nodes agents "
         "allow` at home"),
    Code("node.pick_owner", REFUSED, "an agent answered a pick or a suggested order that "
         "waits for your user", "tell your user what and why; they answer on the dashboard, or run "
         "`mulebox nodes approve <job or system>` at their terminal"),
    Code("placement.changed", REFUSED, "the order of nodes, or the nodes, changed while the code "
         "was checked, so nothing was saved", "look at `mulebox nodes order`, then ask again with "
         "a new code"),
    Code("order.code_needed", REFUSED,
         "the order rules and project levels are your user's: a change from a dev machine's "
         "key needs their 2FA code",
         "propose the change to your user: they make it on the dashboard, in Settings, Order, "
         "or run the command at their terminal, where it asks the code unshown"),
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
    Code("retire.owner_only", REFUSED,
         "retiring by itself is the owner's setting, not a device key's",
         "tell your user what you would set: they set it on the dashboard, in Settings, "
         "Retiring"),
    Code("node.off", REFUSED, "mulebox was turned off on that node, so it takes nothing new; the "
         "queue, logs and results can still be read",
         "for the owner: `mulebox on <node>` on a dev machine at home, or `mulebox on` typed on the "
         "node itself; then send it again"),
    Code("dev.off", NOT_STARTED, "mulebox was turned off on this machine, so nothing is sent from it",
         "ask your user: `mulebox on` here turns it on. Until then run the project's own checks "
         "directly, as in a project without mulebox"),
    Code("power.failed", FAILED, "`mulebox off` or `mulebox on` could not finish",
         "read what it printed above, then run the same command again: it does what is left; "
         "`mulebox status` says how the machine stands"),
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
    Code("slices.not_owner", NOT_STARTED,
         "mulebox-slices answers only the node's owner",
         "for the owner, on the node: run the worker as the user mulebox-slices was installed "
         "for, or install it again"),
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
    Code("upgrade.unsupported", REFUSED,
         "a part on the way is too old to upgrade from a release",
         "for the owner: upgrade the node once at home with `mulebox setup <node>`; after that "
         "it upgrades from away too"),
    Code("upgrade.at_home", USAGE,
         "an upgrade is asked from away only through the relay; at home it is the owner's, "
         "over ssh",
         "for the owner, at home: `mulebox setup <node> --when-idle`"),
    Code("upgrade.no_answer", UNREACHABLE, "the node did not answer for longer than an install "
         "takes, so how the upgrade ended is not known yet", "`mulebox remote upgrade --follow "
         "<job>` once the node answers; never ask for the upgrade again meanwhile"),
    Code("upgrade.store_copy", FAILED, "the store could not be kept for an upgrade's trial, or "
         "put back after it", "free disk on the node and upgrade again; the message says what "
         "was found"),
    Code("worker.link", FAILED,
         "the worker could not reach its coordinator",
         "for the owner of this node: check `coordinator` in node.toml and that `ssh "
         "<coordinator>` works from here; with `relay = true`, that nodes in other places are "
         "let in (`mulebox remote nodes on`, on a dev machine at home)"),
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
    Code("dashboard.lan", USAGE,
         "the dashboard's LAN mode is not ready",
         "for the owner: set `lan_range` and `lan_address` under [dashboard] in node.toml"),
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
CODES: dict[str, Code] = {code.name: code for code in (*_ALL, *REMOTE)}

# The node's wire codes (interfaces-m1.md), as a reply from a coordinator older than 1.44 has
# only these: each read as the code it stands for.
FROM_WIRE = {"not_found": "request.not_found", "bad_request": "request.invalid",
             "conflict": "request.conflict", "no_worker": "job.no_node",
             "too_large": "request.too_large", "internal": "node.internal"}


def fix_for(name: str) -> str:
    return CODES[name].fix if name in CODES else CODES["mulebox.internal"].fix
