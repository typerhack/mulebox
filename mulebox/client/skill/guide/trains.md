# Several ready branches: one full check for a train

A full check is the node's heaviest work. When two or three branches you hold are ready (each done,
its related runs passed), check them together, on the code as it will land.

1. Choose: ask the user which branches go, unless whoever gave you the task named them. Two or
   three to start with: one bad branch costs the whole check.
2. Build, from the default branch as it is now, in a worktree of its own when others may use the
   main checkout:
   - `git fetch`
   - `git worktree add -b train/<name> ../<repo>-train origin/<default>`, or `git switch -c
     train/<name> origin/<default>`; name it after its branches (`train/login-fix-cache`)
   - `git merge --no-ff <branch>` for each
   - A merge conflict is a finding: stop, and tell the user which branches meet where.
3. Check: one full `mulebox check` on the train, committed and clean. A related run never counts.
4. Passed: report it as the train's pass, naming its branches, and land them the way the project
   and the user decide.
   - Pushed as it was checked, or squashed into a commit with the same files: CI on the node
     trusts that pass.
   - Rebased or edited: it needs its own pass.
   - Remove the train's branch and worktree once it has landed.
5. Failed: read the summary.
   - It points at one branch's files: that branch goes back to work. Rebuild the train without it
     and check again.
   - It does not (two branches that pass alone can fail together): split the train in half and
     check each half, until the branch or the pair is found.

- Follow the project's own git rules for merging and pushing; this changes none of them.
- Never land a branch whose train did not pass.
- `waiting with the same job: <branches>` in a submit: a train only when you hold those branches
  yourself and they are ready. Other agents' branches are never yours to merge or touch. Nothing
  is joined by itself: your job runs as sent.
