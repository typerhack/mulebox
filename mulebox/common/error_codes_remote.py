"""The error codes of remote access (from away) and of the relay: a part of the one table in
error_codes.py, whose rules hold here. Refusals that know the project and the device say a closer
fix (away_allow.py)."""

from __future__ import annotations

from mulebox.common.error_code import FAILED, REFUSED, UNREACHABLE, USAGE, Code

REMOTE = (
    Code("remote.not_installed", USAGE,
         "mulebox-link (dev machine) or mulebox-gateway (node) is not installed",
         "for the owner, at home: `mulebox setup <node>` installs both; docs/install.md, "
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
         "takes letters, digits, dots, dashes and underscores. A project: its name as "
         "`.mulebox.yml` has it"),
    Code("remote.not_paired", REFUSED,
         "no paired device has that name or key",
         "ask your user to pair this dev machine at home: `mulebox remote pair` at its "
         "terminal, with a code from their authenticator app. Nothing from away can; until "
         "then run nothing heavy here. A name typed wrong: `mulebox remote list` shows the "
         "names, at home"),
    Code("remote.revoked", REFUSED,
         "the device was revoked",
         "ask your user to pair this dev machine at home: `mulebox remote pair` at its "
         "terminal, with a code from their authenticator app. Nothing from away can; until "
         "then run nothing heavy here"),
    Code("remote.trust_expired", REFUSED,
         "the device's trust ran out (30 days unused or 90 in all)",
         "ask your user to pair this dev machine at home: `mulebox remote pair` at its "
         "terminal, with a code from their authenticator app. Nothing from away can; until "
         "then run nothing heavy here"),
    Code("remote.two_factor_unset", USAGE,
         "2FA is not set up on the node, so it can check no code",
         "for the owner, at home: `mulebox 2fa setup` at a dev machine's terminal turns it on, "
         "no relay needed; `--on-page` ends on the dashboard, in Settings, 2FA. Then run this "
         "again"),
    Code("remote.two_factor_owner_step", REFUSED,
         "2FA is off, and turning it on needs your user, once",
         "ask your user to run `mulebox 2fa setup` at their terminal, at home, or show them "
         "the one sudo line it printed for the node's terminal; `mulebox 2fa status` says when "
         "it is on, then run this again"),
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
    Code("remote.code_needed", REFUSED,
         "this needs your user: a 2FA code, or the QR code at a terminal",
         "ask your user, only if they want this done, for the code their authenticator app "
         "shows now, and run the same command with `--code <code>`; or they run it themselves "
         "at a terminal. One code is for one action"),
    Code("remote.setup_programs", USAGE, "the node has no mulebox-gateway of this mulebox's "
         "version", "`mulebox setup <node>` puts it in place; then `mulebox remote setup` again"),
    Code("remote.no_relay", USAGE,
         "no relay is named for remote access",
         "ask your user whether a relay is set up on their VPS, and its name: `mulebox remote "
         "setup --relay <name>`, at home; if not, docs/relay.md starts one with `mulebox relay "
         "plan` on the VPS"),
    Code("remote.setup_owner_step", REFUSED, "the steps of remote access that need root wait "
         "for your user", "show your user the one sudo line `mulebox remote setup` printed: they "
         "run it at the node's terminal, type the relay's home token and scan the 2FA code; then "
         "`mulebox remote setup` again"),
    Code("remote.setup_unsigned", USAGE, "this mulebox has no signed release, whose files the "
         "owner's sudo step checks", "run `mulebox remote setup` from a released mulebox"),
    Code("remote.relay_switch", FAILED, "the relay on the VPS could not be switched by `mulebox "
         "away`", "for your user: `sudo \"$(command -v mulebox)\" relay install` again on the VPS "
         "writes the rule that lets `mulebox away` switch it with no password; `mulebox relay "
         "check <name> --vps <vps>` says what else is wrong"),
    Code("remote.relay_held", REFUSED, "nodes in other places keep the relay on, so it cannot be started for a "
         "time", "start it until it is turned off, or for your user, at home: `mulebox remote nodes off` first, "
         "which cuts those nodes off"),
    Code("remote.vps_unknown", USAGE,
         "`mulebox away` does not know the VPS of the relay",
         "ask your user which ssh name the relay's VPS has, and give it once: `mulebox away on "
         "--vps <ssh name>`"),
    Code("remote.code_wrong", REFUSED, "the 2FA code was wrong or already used",
         "ask your user for the code the app shows now; a code works once, for its 30 s"),
    Code("remote.code_locked", REFUSED,
         "too many wrong 2FA codes: none is taken for 15 minutes, from away twice as long each time "
         "in a row, up to a day",
         "wait the time the message gives, then ask your user for one new code; a wait is not "
         "shortened by trying"),
    Code("remote.pairing_expired", REFUSED, "no pairing waits for a code (10 minutes passed, or "
         "another began)", "`mulebox remote pair` again"),
    Code("remote.not_allowed", REFUSED,
         "this is not open from away: only job requests of the device's own projects are",
         "nothing turns this on: from away a dev machine sends, follows, cancels and fetches "
         "its own jobs and reads the queue. Tell your user what you wanted done; steering, "
         "settings and the owner's commands work at home, where this dev machine reaches the "
         "node over ssh"),
    Code("remote.project_not_allowed", REFUSED,
         "this device may not use that project from away",
         "ask your user for one code from their authenticator app, then `mulebox check --code "
         "<code>`: it adds the project from here, once; or at home `mulebox remote projects "
         "--add <project>`"),
    Code("remote.apple_refused", REFUSED,
         "a job sent from away cannot run on macOS: a Mac has no container to wall it off from "
         "the home network",
         "nothing turns this on: send it at home, where the dev machine reaches the node over "
         "ssh, and tell your user it waits for that; the project's Linux jobs run from away"),
    Code("remote.compose_refused", REFUSED,
         "compose jobs from away are off for this device and project: the owner allows them "
         "per project, and such a job then runs walled",
         "ask your user to allow it, once, with a code from their authenticator app: at home "
         "`mulebox remote projects --compose-on <project>`; or on the dashboard's page Remote "
         "access, Devices, this device, the project, Compose from away, which `mulebox dashboard "
         "open` shows from away too where the node's gateway takes it (the refusal says so). Then "
         "send the job again; until then it runs only at home"),
    Code("remote.ask_declined", REFUSED,
         "your user was asked to allow this from away and said not now; the same is refused, without "
         "asking them again, for 7 days",
         "go on without this job, or run it at home; if your user changes their mind, they allow it on "
         "the page Remote access (`mulebox dashboard open`), which holds at once"),
    Code("remote.ask_unknown", REFUSED,
         "there is no such question to the owner, or it is another dev machine's; one ends 7 days "
         "after it was last asked",
         "send the job again: the refusal gives a new question where one is needed"),
    Code("remote.compose_build", REFUSED,
         "a compose job from away builds an image (`build:`) and the node that claimed it "
         "cannot build walled: its builder rule is missing or its probe failed",
         "ask your user: at home, `mulebox setup <node>` prints the one sudo line that "
         "installs the rule, which they run on the node; `mulebox doctor` says when builds "
         "from away work, then send the job again. Until then it runs only at home"),
    Code("remote.registry_private", REFUSED,
         "a compose job from away pulls images only from registries at public addresses",
         "nothing turns this on: name an image from a public registry, or send the job at home"),
    Code("remote.limit", REFUSED,
         "this device is at one of its limits from away (sessions, uploads at once, watch "
         "streams or queued jobs)",
         "wait for one of this dev machine's jobs or streams to end, then run it again; if it "
         "stays in the way, tell your user: they raise it with a code, at home, on the "
         "dashboard's page Remote access, Settings, or with `mulebox remote-gateway limits` on "
         "the node"),
    Code("remote.away_off", UNREACHABLE,
         "away mode is off, so the node holds no connection to the relay, or the relay is "
         "stopped",
         "at home the node only did not answer in time: wait a moment and run it again. Away, "
         "tell your user: away mode is off or has ended, and only `mulebox away on`, on a dev "
         "machine at home, turns it on, with a code from their authenticator app. Jobs already "
         "sent go on; send no more until then, and build nothing here"),
    Code("remote.nodes_off", UNREACHABLE,
         "nodes in other places are switched off on the coordinator's node, so the gateway "
         "lets none in",
         "for the owner, at home: `mulebox remote nodes on`, with a code from the "
         "authenticator app; the node then connects by itself"),
    Code("remote.node_name", REFUSED, "a node at home and a node in another place cannot have "
         "one name, as jobs belong to a node by its name", "for the owner: revoke it (`mulebox "
         "remote revoke <name>`) and add it again under another name"),
    Code("remote.gateway_old", REFUSED, "the node's gateway is from before what was asked",
         "for the owner, at home: `mulebox setup <node>` upgrades the node and its gateway; until "
         "then `mulebox away on --for 12h` works as before"),
    Code("remote.relay_not_given", REFUSED, "this machine does not use that relay",
         "`mulebox remote status` at home asks the node which relay this dev machine uses and says it; for "
         "the owner: the node's dashboard, Remote access, Who uses which, gives it another"),
    Code("remote.relay_unset", USAGE, "no relay is set on the node yet, or none with that id",
         "for the owner, at home: add it on the node's dashboard, Remote access, or `mulebox remote "
         "setup`; docs/relay.md installs one"),
    Code("remote.relay_changed", REFUSED, "the relay is not at the address you were shown beside its name",
         "nothing was opened and no code was used: look at the relays again (`mulebox away status`, or the "
         "dashboard's Remote access), as a name may be another relay's now, then ask once more"),
    Code("remote.relay_off", FAILED, "the relay is off, or no longer knows this node's home token",
         "for the owner: `mulebox dashboard open --relay` on a dev machine starts the relay; if it "
         "runs, `sudo mulebox relay home list` on the VPS shows whether it still knows the node"),
    Code("remote.relay_unreachable", FAILED, "the node could not reach the relay",
         "`mulebox relay check <name>` from a dev machine says what is wrong on the way; and check "
         "that the node has internet"),
    Code("remote.session_ended", UNREACHABLE, "the session reached its longest time (24 hours)",
         "run the command again: it opens a new session"),
    Code("remote.session", UNREACHABLE, "the session with the node broke: its inner TLS failed or "
         "the connection was cut", "run the command again; if it fails each time, the relay or "
         "a network on the way changes the bytes, and nothing reaches the node"),
    Code("remote.entry_down", FAILED,
         "the gateway could not reach the coordinator on the node",
         "for the owner: `mulebox status` on the node says whether mulebox is off there (`mulebox on` "
         "turns it on); if it is on, `mulebox service restart coordinator` there; its service holds the remote entry in /var/lib/mulebox-remote "
         "(docs/install.md, The gateway's service). Then send the job again"),
    Code("relay.unreachable", UNREACHABLE,
         "the relay did not answer, or its address is not valid",
         "check that this machine is online, then run it again, once or twice. If it stays, "
         "tell your user: the relay may be stopped; `mulebox relay status` on the VPS, "
         "which works from anywhere, says so and `sudo mulebox relay on` starts it"),
    Code("relay.refused", UNREACHABLE,
         "the relay refused the connection (over its limits, or not accepted by the node)",
         "wait a minute and run it again, once or twice. If it stays, tell your user: the node "
         "may have lost its connection to the relay; `mulebox relay status` on the VPS, "
         "which works from anywhere, says which homes are connected"),
    Code("relay.not_root", USAGE, "this relay command changes the VPS and needs root",
         "for the owner, on the VPS: `sudo mulebox relay <command> ...`; until the relay is installed "
         'there, `sudo "$(command -v mulebox)" relay ...`'),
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
)
