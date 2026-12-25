# Building the programs from source

mulebox is a Python package (`uv tool install mulebox`) and six programs in Rust, for remote
access, job slices and the icon in a Linux desktop's bar. `mulebox setup` downloads the programs of its own version from the GitHub release and
checks each against its SHA-256, so most people never build them. Build them yourself to read
what you run, or for a version with no release yet. Which release file is which program:
the release's own page, under "Which file is for your machine".

| Program | Runs on | Where it goes |
| --- | --- | --- |
| `mulebox-link` | the dev machine | `~/.mulebox/bin/mulebox-link` |
| `mulebox-gateway` | the node | `~/.mulebox/bin/mulebox-gateway`, then the sudo step below |
| `mulebox-gateway-upgrade` | the node | installed once by the line `mulebox setup` prints |
| `mulebox-relay` | your VPS | given to `mulebox relay install --binary <path>` |
| `mulebox-slices` | a Linux node | installed once by the line `mulebox setup <node> --slices` prints |
| `mulebox-tray` | a Linux dev machine, or a node with a desktop | `~/.mulebox/bin/mulebox-tray`, by `mulebox tray install` |

## Build

Rust comes from [rustup](https://rustup.rs); the repository's `rust-toolchain.toml` pins the
version, which rustup installs by itself the first time. Build on the machine the program is for,
from a checkout of the version of your mulebox: setup and the relay's install look for a program
of their own version, and what the parts say to each other is versioned with it:

```sh
git clone https://github.com/typerhack/mulebox && cd mulebox
git checkout v1.86.0                        # the version of your mulebox: mulebox --version
cargo build --release --locked              # all six, in target/release/
target/release/mulebox-link --version       # mulebox-link 1.86.0
```

`--locked` builds with exactly the dependencies in `Cargo.lock`, which CI checks with
`cargo deny` (no known advisory, licenses that keep mulebox MIT, crates.io only).

On Linux, the release's files are static (musl), so one runs on every distribution. To build the
same here:

```sh
rustup target add x86_64-unknown-linux-musl     # aarch64-unknown-linux-musl on 64-bit ARM
sudo apt-get install musl-tools
cargo build --release --locked --target x86_64-unknown-linux-musl   # in target/<target>/release/
```

A build for the machine it runs on (the first command) works as well there.

## Put each in place

- **mulebox-link**, on the dev machine: `install -m 755 target/release/mulebox-link
  ~/.mulebox/bin/`. `mulebox setup <node>` from a checkout with no release builds it this way by
  itself.
- **mulebox-gateway**, on the node: `install -m 755 target/release/mulebox-gateway ~/.mulebox/bin/`,
  then the owner's sudo step in [install.md, Pairing a dev machine](install.md#pairing-a-dev-machine-for-remote-access),
  which installs it as `/usr/local/bin/mulebox-gateway`.
- **mulebox-gateway-upgrade** upgrades the gateway's service with no password, but only to a
  release the maintainer signed ([install.md, The gateway upgrades itself](install.md#the-gateway-upgrades-itself)).
  A gateway you built is installed with the sudo step above each time, so you need no upgrader.
- **mulebox-slices**, on a Linux node, keeps each job in a slice of its own so a boost reaches
  all of it. Opt-in; the one-time root script puts it in `/usr/local/lib/mulebox-slices/<version>/`
  behind `/usr/local/sbin/mulebox-slices`, with the unit files it prints itself (`systemd-unit`,
  `slice-unit --weight <10..100>`, `config --uid <uid> --gid <gid>`). Later releases upgrade it
  with the gateway's upgrader.
- **mulebox-tray**, on a Linux dev machine: `install -m 755 target/release/mulebox-tray
  ~/.mulebox/bin/`, then `mulebox tray install`, which leaves a program of its own version as it is
  ([desktop-bar-linux.md](desktop-bar-linux.md)).
- **mulebox-relay**, on the VPS: `sudo "$(command -v mulebox)" relay install --binary
  target/release/mulebox-relay <the options of your install>`, as in [relay.md](relay.md).

Check each with `--version`: it must print the version of the mulebox beside it.
