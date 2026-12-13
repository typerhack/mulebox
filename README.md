# mulebox

Run builds and tests on your own Linux machines and Macs while you and your coding agents
keep editing locally. `mulebox check` sends your current changes over SSH, including uncommitted
work, and returns the output and exit code. Every project and agent shares one queue.

- **While coding**, `mulebox check related` uses your configured test runner to run just
  the tests affected by your edits. [Set up related tests](docs/features.md#related-tests).
- **Before pushing**, run the full gate with `mulebox check`. With [smart CI](docs/features.md#smart-ci),
  GitHub Actions calls `mulebox passed check` and skips the equivalent job if the same files
  and recipe already passed. Run `mulebox gate status` to see whether your workflow asks.

[Home](https://typerhack.github.io/mulebox/) · [Documentation](https://typerhack.github.io/mulebox/overview.html) · [Getting started](docs/getting-started.md) ·
[Commands](docs/commands.md) · [Agent guide](docs/agents.md)

![The mulebox dashboard showing machine load, running jobs and the shared queue](docs/images/queue-dark.png)

## Quick start

Use a **trusted** node with Git, Python 3.12+ and a stable address. Jobs run as the node user
and may have Docker access. Read the [security model](docs/install.md#security-model) before
sharing a machine. Replace `build-1` with the node's SSH name.

On your Mac or Linux dev machine, with [uv](https://docs.astral.sh/uv/) installed:

```sh
ssh build-1 true          # should finish without prompting
uv tool install mulebox
mulebox setup build-1
```

In a Git project with at least one commit:

```sh
mulebox init              # create .mulebox.yml
mulebox doctor            # check the configuration and node
mulebox check
mulebox dashboard open
```

Jobs default to Linux. For a [Mac node](docs/install.md#a-mac-as-a-node), set `os: macos`
in `.mulebox.yml`. You can also [ask your agent to set up mulebox](docs/setup.md#let-your-coding-agent-install-it).

## More

- [How it works](docs/how-it-works.md) · [Features](docs/features.md) · [Dashboard tour](docs/dashboard.md)
- [Installation and upgrades](docs/install.md) · [Remote access](docs/away.md) · [Troubleshooting](docs/troubleshooting.md)
- [Development](docs/development.md) · [Contributor rules](AGENTS.md) · [Roadmap](docs/phases.md) · [Version](VERSION)

[MIT license](LICENSE)
