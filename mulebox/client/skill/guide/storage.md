# Disk space, folders and finished projects

## A notice that mulebox holds much on a node

1. Tell the user, in your reply, with the size, and ask whether to give it more. Clean nothing on
   your own.
2. Only with their yes: `mulebox storage ask --size <size> --reason "<why, one sentence for them>"`
   (`--node` with several nodes). It waits for their answer on the dashboard, or applies at once if
   they allow agents to.
3. Keep working: your next command tells the answer. Ask once; while it waits, or after a decline,
   do not ask again.

- Never run `mulebox storage approve`, `decline`, `undo` or `mulebox agents`: the owner's.

## A branch's folder

- Delete a branch as usual: its folder goes at the node's next cleanup after a job sent from this
  repository.
- To free one of yours at once: `mulebox project reset <project> --branch <branch>` lists what goes
  on every node. Tell the user, and with their yes `--yes` removes it.

## The user asks you to check the disk

1. `mulebox storage` (what each node holds, what goes when) and `mulebox storage --history` (what
   each cleanup removed and why).
2. Say what takes the space and what you would remove.
3. With their go: `mulebox project reset ... --yes` for folders, `mulebox project keep ...` for ones
   to keep, `mulebox storage clean` to clean now, `mulebox storage ask` for more space.

- A cleanup that removed the wrong thing is a mulebox problem (`mulebox guide errors`).

## A project the user is done with

- Only when the user asks. It leaves the everyday lists and its files on every node go; its history
  stays, and its next job brings it back, starting cold.

1. `mulebox project retire <project>` lists what goes, what stays and what holds it now (a waiting
   or paused job, a pause, the pin). Show them.
2. With their yes: `--yes --reason "<why>"`.
3. `retire.code_needed` (kept files would go): tell the user which project and files, and ask them
   to retire it on the dashboard or run the command at their terminal. Never ask for the code in
   the chat.

- `mulebox projects --retired`: each retirement and each node's cleanup (`unsupported`: that node's
  mulebox is too old, its files stay).
- A job you send to a retired project says it brought it back: tell the user it starts cold.
- Retiring by itself is the user's setting (`retire.owner_only`).
