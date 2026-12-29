<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.svg">
  <img src="docs/images/hero-light.svg" width="100%" alt="A mule carries a parcel from a dev machine running mulebox check to a node">
</picture>

# mulebox

**Move builds and tests off your dev machine.**

Coding agents run your test suite again and again, on the machine you are working on. mulebox
runs it on a Linux machine or Mac you own instead, and puts you, Claude Code, Codex, Cursor and
GitHub Actions in one queue.

`mulebox check` sends your files as they are now, uncommitted changes included, and gives back
the output and exit code. No commit or push needed.

[Get started](#quick-start) · [Website](https://typerhack.github.io/mulebox/) · [Documentation](https://typerhack.github.io/mulebox/overview.html) · [Agent guide](docs/agents.md)

## Why mulebox

- **Your dev machine stays free.** A spare Linux machine runs the test suite; a Mac mini takes
  the Xcode builds and simulator tests.
- **Agents work in parallel without piling up.** Every job waits for a free slot. Two agents
  checking the same files share one run.
- **Nobody has to wait.** Run `mulebox check` in the background and go on working: its last lines say
  what happened. If its session goes away the job goes on, and `mulebox wait <id>` collects it.
- **Small jobs do not wait for big ones.** mulebox learns which jobs hardly use the node and runs
  them [beside the full slots](docs/features.md#light-jobs), with nothing to set up.
- **Downloads do not hold a slot.** A job fetches its images [while it waits in line](docs/features.md#downloads), and
  the node keeps what scans need, such as a list of vulnerabilities, fresh between jobs.
- **CI does not repeat your work.** With [smart CI](docs/features.md#smart-ci) set up, GitHub
  Actions skips a job when the same files already passed it on your node.

[How it works](docs/how-it-works.md) · [All features](docs/features.md)

## See what is running

Follow a job's live log, see when a waiting one should start, and move, pause or cancel it. Away from
home it opens on your dev machine [through your own relay](docs/away.md). Open it from your phone too, with a password you set in Settings if you want one.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme-dark.png">
  <img src="docs/images/readme-light.png" width="100%" alt="The mulebox dashboard: load on two nodes, running jobs and the shared queue">
</picture>

[Tour the dashboard](docs/dashboard.md)

| | |
| --- | --- |
| ![The queue: running jobs, and waiting ones with when each should start](docs/images/starts-light.png) | ![The Remote access page: dev machines away from home, the relay between, and the nodes at home](docs/images/remote-dark.png) |
| When each waiting job should start | Your nodes, from away |

## Quick start

You need a Mac or Linux dev machine with [uv](https://docs.astral.sh/uv/), and a **trusted**
Linux node with Git, Python 3.12+ and a stable address ([a Mac works too](docs/install.md#a-mac-as-a-node)).
Jobs run as the node's user and may have Docker access: read the
[security model](docs/install.md#security-model) before sharing a node.

On your dev machine, with your node's SSH name in place of `build-1`:

```sh
ssh build-1 true          # should finish without prompting
uv tool install mulebox
mulebox setup build-1
```

In a Git project with at least one commit:

```sh
mulebox init              # writes .mulebox.yml; look over the check command
mulebox doctor            # checks the configuration and the node
mulebox check
mulebox dashboard open
```

New to SSH keys, or preparing a node from nothing? Follow [Getting started](docs/getting-started.md),
or [let your coding agent set mulebox up](docs/setup.md#let-your-coding-agent-install-it).

## Go further

- [Run only the tests your edits affect](docs/features.md#related-tests)
- [Run GitHub Actions on your own nodes](docs/install.md#github-runners)
- [Use your nodes away from home](docs/away.md), through a relay on a VPS of your own
- [Turn mulebox off for a while](docs/install.md#turn-mulebox-off-and-on), and on again as it was
- [In your desktop's bar](docs/desktop-bar.md): the queue's state as an icon on a Mac or a Linux
  desktop, or as text in Waybar
- [Commands](docs/commands.md) and [troubleshooting](docs/troubleshooting.md)

## Contributing

Bug reports, ideas and pull requests are welcome: start with the
[contributing guide](.github/CONTRIBUTING.md). Report a security problem
[in private](.github/SECURITY.md).

[Development](docs/development.md) · [Roadmap](docs/phases.md) · [MIT license](LICENSE)
