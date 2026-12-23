# Security policy

## Report a vulnerability

Please report it in private, not in a public issue:
[open a private report](https://github.com/typerhack/mulebox/security/advisories/new) (on GitHub,
the **Security** tab, then **Report a vulnerability**).

Say which version (`mulebox --version`), what an attacker needs and can do, and the steps to
reproduce it. Leave out real addresses, tokens and keys.

## Supported versions

Fixes go into the newest release only. Upgrade with `uv tool upgrade mulebox`, then
`mulebox setup <node>`.

## What to expect of mulebox

A job runs the project's own code on your node, by default as the node's user and possibly with
Docker access. That is by design, not a vulnerability. The
[security model](../docs/install.md#security-model) says what is protected and what is not.

Good reports include: a way past an isolated job's container, a request accepted from a device or
node that should be refused, a write or delete outside mulebox's own folders, a secret sent to a
node or shown in a log, or a stranger's pull request running on an isolated runner.
