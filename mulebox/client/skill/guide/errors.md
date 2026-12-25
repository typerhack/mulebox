# When something goes wrong

`mulebox guide <code>` explains one error code, such as `mulebox guide node.unreachable`. All of
them: `mulebox contract --full`.

## A job failed

- Read the summary at the end of its output. `mulebox logs <job-id> --summary` prints it again; the
  full log, `mulebox logs <job-id>`, only if that is not enough.

## A download or image pull failed

- `mulebox status <job-id>` has an `internet:` line, or `mulebox doctor` warns: the node reaches no
  internet, or not all of it. The failure is the node's, not the code's. Change no code, send
  nothing in a loop, tell the user, and send it again once `doctor` says the node reaches it.
- Only Docker Hub is out of reach: propose a mirror (`mulebox guide containers`).
- No such line: nothing is wrong with the node's internet, or nothing is known.

## A tool is missing

- `command not found` (exit 127) for a tool such as `cargo`, or doctor's `tools` warning: the node
  lacks it. Install nothing and add no work-around to the project. The user installs it on the
  node, or adds its folder to `job_path` in node.toml.
- A pinned toolchain will not install: the error lists the versions the machine has. Use one only
  if it matches the project; otherwise tell the user why it failed.

## mulebox printed an error

1. It reads `mulebox: error [<code>]: ...`, then `mulebox: fix: ...`. With `--json`:
   `{"error": {"code", "message", "fix", "exit"}}`.
2. Do the fix before anything else, then run the command again.
3. The fix is for the user (the node is off, a node to set up): tell them, with the code.

## No code, or the fix did not help

Before any work-around:

1. Search mulebox's docs/troubleshooting.md for the words you see. Each entry says why, how to
   confirm it, the fix, and whether it is yours or the user's.
   https://github.com/typerhack/mulebox/blob/main/docs/troubleshooting.md
2. Run `mulebox doctor`.
3. Tell the user.

## mulebox itself is at fault

- Signs: exit 1 with `[mulebox.internal]`, a wrong result, a job that could not start with no clear
  reason, a confusing message.

1. Tell the user what happened, with the command, the exit code and every job id involved.
2. Copy what mulebox printed now: some notices are in no log.
3. If they want it reported: `mulebox feedback guide`, and follow it. Post only once they approved
   the final file.
