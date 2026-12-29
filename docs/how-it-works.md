# How it works

Two kinds of machine:

- the **dev machine**: where you and your agents edit code: a laptop, a desktop or another Linux PC. It runs only the
  `mulebox` command, which talks to the nodes over ssh at home, or through your relay away
  from home.
- **nodes**: the Linux machines and Macs that run the jobs. Each runs a
  **worker**, which runs jobs. One node is also the **coordinator**: it holds the line of jobs
  and their history, and serves the dashboard.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/architecture-dark.svg">
  <img src="images/architecture-light.svg" width="760" alt="The dev machine sends a job over ssh to node 1, the coordinator, which holds the line of jobs and the dashboard; nodes 2 and 3 are workers that get a job when they ask for one over ssh">
</picture>
</p>

- The dev machine only ever talks to the coordinator. It does not know how many nodes there are,
  so adding one changes nothing for agents or projects.
- Workers ask the coordinator for work. A job goes to a node with a free slot that has what the
  job needs (Docker, Playwright, a toolchain, Xcode). Of the free ones, a `preferred` node goes
  before a `fallback` one, then the node that ran the branch's last job, as it holds the branch's
  folder and installed dependencies, then the node with more free slots; none waits longer than
  30 s for a better one. `--on <node>` sends a job to one node alone. A job runs only on a node
  of its project's system, Linux or macOS (`os:` in `.mulebox.yml`). A node in dev mode, being
  set up or tried out, takes only jobs sent to it with `--on`. A job may declare its size
  (`size: {cores: 4, memory: 6GB}`); a node then fits as many jobs as its cores and memory hold,
  less what it keeps for its owner, and keeps room for a big job so small ones cannot starve it.
  A job with no size counts as one slot. A worker reaches the coordinator
  with a key that can do nothing but worker requests.
- The dashboard runs only on the coordinator. Workers send their CPU, memory and network readings
  with every heartbeat, so one page shows every node.
- One node is enough to start: it is both coordinator and worker. A second joins with
  `mulebox setup <second-node> --worker-of <first-node>`. A node can be drained, resumed and removed
  (`mulebox machine`). Run so far with a Linux node and a Mac node side by side.

## For coding agents

mulebox ships a skill for Claude Code, [SKILL.md](../mulebox/client/skill/SKILL.md), that teaches an
agent to send its work through mulebox in any project. You do not install it yourself:

```sh
mulebox setup <node>           # installs the skill in every Claude config folder, updates old copies
mulebox skill status           # each copy against this mulebox's skill
mulebox skill update           # bring them up to date by hand
```

The skill is part of mulebox, so the newest skill comes with the newest mulebox:
`uv tool upgrade mulebox` (or `pipx upgrade mulebox`), then `mulebox setup <node>` upgrades the
node and the skill together. An agent whose skill is out of date is told so by mulebox itself and
updates it. Details: [install.md](install.md#skill-for-coding-agents).

Agents without skills can read [docs/agents.md](agents.md): everyday use, setting a project
up (`.mulebox.yml`, the agent rule), and moving GitHub Actions to mulebox runners. Point an agent
at it: "read mulebox's docs/agents.md and set this project up".

The skill also says what an agent may decide alone. It sends, follows, pauses and cancels its own
jobs. It boosts a job or moves it first only after you confirm that very question, and when a wait
is long it gives you the choices to bring it forward and never picks one itself
([Who may steer](features.md#you-steer)).

## Security

mulebox is for one owner and the projects that owner trusts. A job runs as the node's user, with
Docker, so it is not a sandbox: read the [security model](install.md#security-model) before
pointing it at a machine that holds anything else. Day to day, mulebox reaches a node with a key of its own
that gives no shell; only setup, upgrades and owner settings use your own ssh login. That key steers
only the jobs its dev machine sent; the order rules and a third lift in a row ask your 2FA code. A plain GitHub runner takes private repositories
only; a public one needs an isolated runner, a fresh confined container per job
([why](features.md#github-actions-on-the-same-machines)). There is no remote access until you
set up a relay on a VPS of your own: a dev machine is paired at home with a 2FA code, the relay sees only ciphertext, and a
device from away runs and reads only its own projects' jobs, each walled off from your home network,
image builds included ([Away from home](away.md#away-from-home)).
