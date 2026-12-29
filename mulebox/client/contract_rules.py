"""The rules `mulebox contract` gives (contract.py): plain sentences an agent follows."""

TIME_LIMITS = (
    "no job has a time limit: a job that is working finishes, however long it takes, whether "
    "anyone is there or not",
    "every timeout_min a running job asks if all is well: a check_in event with elapsed time, "
    "stage, seconds since the last output, the job's CPU, and the machine's CPU and network",
    "answer it: mulebox ok <job-id> if it is fine, mulebox cancel <job-id> if it is not",
    "a job is stopped only when it is stuck: its question has gone unanswered for one more "
    "timeout_min, and it has had no output, CPU or service traffic of its own for that long, "
    "or 15 minutes if that is shorter",
    "a job the machine cannot measure stops only after 24 hours with its question unanswered",
    "a queued job is never stopped, and a job goes on if its client goes away; Ctrl-C and "
    "mulebox cancel stop it",
    "a stopped job shows stopped: stuck and exits 76: it says nothing about the code",
    "a running job that has done nothing for stuck_after_min (2, a project may set more) looks "
    "stuck: a stuck event, a warning in check and wait, and a line in mulebox status, with its "
    "evidence; slow (only a slow download or a trickle of data moves) and waiting (its last line "
    "says it waits) go on by themselves; asking (its last line wants input it never gets) and "
    "stuck do not: read mulebox logs <job-id>, then cancel it or keep waiting, and never send "
    "the same job again while it runs; it is a hint and stops nothing; quiet_working (its own "
    "CPU, reads and writes or services moved just now) and quiet_usual (its passed runs were as "
    "quiet in that stage) say a quiet job is fine: never cancel it for its quiet",
    "mulebox status shows the activity and any waiting question at any time",
    "any mulebox command in the project prints waiting questions and the results of jobs that "
    "finished while you were away, on stderr; --json stays clean; mulebox contract does not, as "
    "it needs no network",
)
WAYS_TO_WAIT = (
    "one way: mulebox check, attached, as a background command where your tool wakes you when it "
    "ends, else in the foreground; no status, queue, logs or sleep loop meanwhile, and its last "
    "lines have the result",
    "cut off by your tool: the job goes on; mulebox wait <job-id>, once, the same way, gives its "
    "output and exit code",
    "only for a program that reacts to a stage or a check-in: mulebox events --job <job-id> --json",
)
RULES = (
    "if mulebox is unreachable, stop and tell the user; never run heavy commands locally",
    "an error says its code and a fix line: do the fix, or give the user its words when it is "
    "theirs (who in --json), before running the command again",
    "if mulebox contract says the mulebox skill is out of date, or this contract's schema is "
    "higher than the one your skill says it was written for, run mulebox skill update, and read "
    "the skill again if you use it",
    "a detached job keeps running without you: cancel it with mulebox cancel if you no longer "
    "want it",
    "a check-in is a question to you: look at the activity, then answer with mulebox ok or "
    "mulebox cancel",
    "mulebox check does not repeat itself: on the same files and settings it gives the earlier "
    "result of the last 24 hours, or joins the same job if it is running; a result from while "
    "you were away counts, so do not retest; --again forces a run. A failure from before a "
    "mulebox upgrade does not count and runs again",
    "a compose job that failed in install, setup or its command keeps its containers on the "
    "node for a while (its summary says how long and gives the command): after a fix, mulebox "
    "check --from-stage <stage> reruns it from that stage with no new images or services. A "
    "change to the compose files, a Dockerfile, a lockfile, setup or install runs it from the "
    "start, and it says why. Code a service copies in at build time is the old code in a rerun: "
    "use a plain mulebox check for it. The last word on a change is a plain mulebox check",
    "files a job makes (a coverage report, Playwright's report and screenshots, a build) come "
    "back when named in keep: in .mulebox.yml or with --keep <path>, on every outcome, up to the "
    "node's keep_files_max (200 MB; past it the smallest go first and the rest are named); the "
    "job's end gives the command, mulebox fetch <job-id>, which puts them in "
    ".mulebox/files/<job-id>/ (git-ignored) for 7 days. Do not cat them out of the log",
    "a job with shards: in .mulebox.yml runs its named shards side by side as jobs of their "
    "own (<job>:<shard>) and gives one result: the first failing shard's exit code, a line per "
    "shard and each failed shard's summary. Every shard runs to its end. --detach prints a "
    "group id (grp-...), which wait, status, logs, cancel and fetch take like a job id. To work "
    "on one failing shard: mulebox check <job> --shard <name>",
    "away from home, run mulebox doctor before the first job: it says what is refused from there "
    "and what to ask the user (mulebox guide away). A job your user must allow first says so in its "
    "first lines: give them the question and the command there, as they are, never ask for the code, "
    "and let the command wait: the job starts once they allow it",
    "remote access: mulebox remote status (from away too), mulebox remote list and mulebox remote "
    "revoke <name> (at home; it lowers exposure) are yours to run; pairing a dev machine (mulebox remote pair, "
    "at home, with the user's authenticator app) and every 2FA code need the user. Never ask "
    "for a code unless the user wants that action; a code they give is for that one action",
    "the relay on a VPS (docs/relay.md): mulebox relay plan, mulebox relay check (with --vps "
    "<ssh name>) and mulebox relay status only read and are yours to run, and mulebox relay off "
    "lowers exposure; relay install, uninstall, on, home and cloudflare-ips change the VPS with "
    "sudo, and DNS records and Cloudflare's settings are the user's: show the plan and its "
    "digest, ask, and let the user run them or say yes",
    "mulebox hold <node> holds a node for a person (a benchmark, a look by hand): no job starts "
    "there until it lets go. Use it only when your user asks; jobs go through mulebox check "
    "and mulebox run, which need no hold",
    "run mulebox doctor before a project's first job, and after changing toolchain, needs or "
    "compose files: it finds what a job would fail on, before anything is uploaded; it exits "
    "1 if a job would not run, and warnings alone exit 0",
    "a failed job ends with a short summary on stderr: read it first, and the full log only "
    "if it is not enough",
    "old logs expire on the node: mulebox logs says so, and mulebox status still has "
    "the result",
    "do not ssh into the node to change, install or delete things",
    "the coordinator and the workers must be upgraded together: if mulebox doctor reports "
    "different versions, tell the user",
    "put no real secrets, hosts or personal paths in .mulebox.yml or workflows",
    "a database a job shares with anything else must have ${MULEBOX_JOB_SLUG} in its name, and "
    "never use an existing database; a database in a compose service of the job itself is that "
    "job's alone, so its name is free",
    "waiting in the queue is normal; do not cancel and resubmit to speed it up",
    "do not cancel other people's jobs",
    "steer only your own jobs (cancel, pause, resume, down, last, normal); another's job, a "
    "GitHub run included, is your user's (job.not_yours)",
    "boost, first and up only after your user confirms your question naming the job and what it "
    "would change; a third in a row of one project needs their 2FA code (boost.code_needed): "
    "ask them to run the command at their terminal, which asks the code unshown, or offer the "
    "higher project level the fix names, which they set; never ask for a code in the chat",
    "the order rules and project levels are your user's: propose a change, they make it on the "
    "dashboard or at their terminal (order.code_needed)",
    "retire a project (mulebox project retire) only when your user asks; show them the preview "
    "first; when kept files would go they retire it themselves (retire.code_needed)",
    "the dashboard is your user's and has no sign-in: never steer jobs or change the order rules "
    "through it; every steering is kept with its origin",
    "when your user asks you to pause a job, a project or a node, or to hold one, give "
    "--reason \"<what for, how long>\": it is required for an agent, and the owner sees it "
    "beside your agent name and session, which mulebox finds by itself; a waiting reason that "
    "names who paused what and why is for the user: pass it on",
    "a waiting reason or fix after \"for the owner:\" (resume a job, project or node, end dev "
    "mode, clean storage) undoes a choice of the node's owner: tell the user, do not run it",
    "exit 1 with [mulebox.internal] on stderr is a fault in mulebox, not in the project: tell "
    "the user, and report it if they want (mulebox feedback guide)",
    "a pinned toolchain version installs itself the first time a job needs it, which can take "
    "minutes; if that fails the job exits 5 and lists the versions the machine has: switch to one "
    "only if it matches the project, otherwise tell the user why the install failed",
    "show the user a feedback draft and get their approval before mulebox feedback post",
    "--json on check, run, wait, cancel, ok, fetch, hold and logs moves their output to stderr "
    "and ends with one JSON object on stdout: exit (the command's exit code), notices (each with "
    "kind, text and data) and the job's result; an error is {\"error\": {code, message, fix, exit}}",
    "two or three branches ready at once: with the user's yes, merge them on the default branch "
    "as it is now into one train branch and run one full check on it; a failure sends back the "
    "branch it points at, else split the train in half; never land a branch whose train failed",
    "smart CI (mulebox gate status): CI asks the node whether exactly its files passed the "
    "full job; a related run is never that pass, the train's full check is. You may switch "
    "your project to standard (mulebox gate off: every CI job runs) and say so; switch to smart "
    "or add the question step to a workflow only on the user's yes",
)


TESTS = (
    "a pass must show its tests ran: mulebox reads the summary pytest, vitest, jest, Pest, "
    "PHPUnit, cargo, mocha, Playwright, XCTest, Swift Testing and go test -v print, and a pass "
    "with a runner that ran none, or fewer tests than the last pass on the branch (else the "
    "default branch), fails with exit 8",
    "when tests were removed on purpose: mulebox check --fewer-tests \"<why>\"; the reason is "
    "kept with the job, so say it plainly",
    "tests: false in .mulebox.yml (or on a job) turns it off, for a job that runs no tests; "
    "tests: required also fails a pass that shows no runner's summary at all",
    "the end line of every job says how many tests ran; mulebox run is held only to none ran",
    "a job that narrows another (job_settings narrows) runs only the tests your change touches: "
    "use it while coding; it runs the full job instead when in doubt and says why, and it is "
    "never a pass of the full job: run that before you say the work passed, and say a related "
    "run passed only as that",
    "after a full check that failed: fix, run the job that narrows it (it counts your change from "
    "that check), and the full check once at the end, not after each fix",
)
