# Installation

You need a Linux machine with systemd, git and Python 3.12 or newer, which your dev machine reaches
over ssh with a key, at an address that does not change (below). A Mac can be a node too, beside Linux
nodes or alone ([A Mac as a node](install.md#a-mac-as-a-node)).

## Give every machine a fixed address

mulebox remembers each node by its address: the dev machine, every other node and the LAN dashboard
reach it there. A router that hands out addresses by DHCP may give a machine a new one after a
reboot, a lost Wi-Fi connection or a router restart; then the dev machine cannot reach it (exit 3),
other machines show it offline, and nothing runs. So before `mulebox setup`, make each address
permanent: reserve it on your router (a DHCP reservation, static lease or fixed IP, picked by the
machine's MAC address), set a static address on the machine outside the router's range, or use a
name every machine can always resolve, such as a VPN that keeps each device's address.

Check after a reboot that `ssh <node> true` still works. If an address did change, put the new one
in `~/.ssh/config` (or `coordinator` in the dev machine's `client.toml`) and in `coordinator` in
`node.toml` on every other machine, then `mulebox service restart worker` there.

## Let your coding agent install it

Give your agent (Claude Code, Codex, or another) this prompt, with your node's ssh name:

```text
Install mulebox for me and set up this project to use it. Read
https://raw.githubusercontent.com/typerhack/mulebox/main/docs/getting-started.md and follow it
in order. My node is <node> (I reach it with `ssh <node>`). Ask me, in one message, only
for the steps that need a password or sudo, then finish the rest yourself and show me a passing
`mulebox check`.
```

The page is written for this: it says which steps need you (copying an ssh key, installing
`python3-venv` with sudo) and which the agent can do alone.

## Install by hand

On the dev machine:

```sh
uv tool install mulebox        # or, with Python 3.12 or newer: pipx install mulebox
mulebox setup <node>           # installs mulebox on your node, then runs a first job
```

mulebox is on [PyPI](https://pypi.org/project/mulebox/). uv brings its own Python, so the dev machine
needs none; to get uv: `brew install uv`, or `curl -LsSf https://astral.sh/uv/install.sh | sh`.

`<node>` is your node as you reach it with ssh, named as you like: a name from your
`~/.ssh/config`, such as `mulebox setup homelab`, or `user@address`, such as
`mulebox setup alice@192.168.1.50`. The dashboard shows the machine under its own hostname.

`setup` stops with what to install when the node lacks Python 3.12 or newer or, on Ubuntu, its
venv module (`python3-venv`). Then, in any project that is a git repository with at least one
commit:

```sh
mulebox init                   # writes .mulebox.yml from the project's own files
mulebox doctor                 # checks the file and the node, uploads nothing
mulebox check                  # runs the project's checks on the node
mulebox dashboard open         # the dashboard in your browser, through an ssh tunnel
```

If `init` finds nothing it can run, it says why: name the command yourself with
`mulebox init --check "<your test command>"`, or write `.mulebox.yml` by hand
([agents.md](agents.md), section 2, has the format). A job runs on Linux unless it says
otherwise: with only Mac nodes, add `os: macos` (or `os: any`) to `.mulebox.yml`.

A Linux node with a desktop gets [mulebox's icon](desktop-bar-linux.md#on-a-nodes-own-desktop) in its
bar by itself; setup says how to take it away. On your dev machine it is yours to ask for:
`mulebox tray install`, or ask your agent to install it.

To upgrade later: `uv tool upgrade mulebox` (or `pipx upgrade mulebox`), then
`mulebox setup <node>`. From a clone, and the details: [install.md](install.md#2-install-on-the-dev-machine). The whole
path from nothing to a passing project, in order: [getting-started.md](getting-started.md).
