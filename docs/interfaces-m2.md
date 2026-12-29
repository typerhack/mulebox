# Interfaces: web dashboard (M2)

The contract for `mulebox/dashboard/`, `mulebox/common/status.py` and
`mulebox/client/tunnel.py`. Design goals: [design.md](design.md) (Dashboard).

## The front end (`dashboard/pages.py`, `web/`)

- **React** (M14.10): source in `web/` at the repository root ([web/README.md](../web/README.md)),
  built by `npm run build` into `mulebox/dashboard/app/` (not in git; in the wheel on
  PyPI). `/` serves `app/index.html` and its files are under `/app/`; it is the only
  front end.
- **Without a build** (a checkout nobody built), `/` and `/login` answer 503 with a short page
  that says how to get one: a release, or `npm ci` and `npm run build` in `web/`. The API and
  the event streams keep working. `mulebox setup` builds before it makes a wheel and stops,
  naming Node.js and npm, when the build is missing or stale and npm is not there
  (`client/webbuild.py`).
- **A slow line** (M33.19): the build writes a `.br` and a `.gz` copy beside every script, stylesheet and SVG
  (`web/dev/precompress.ts`), and the server sends the one the browser takes (Brotli only over HTTPS or on
  localhost, as browsers have it). Files under `/app/assets/` have their content's hash in the name, so a browser
  keeps them for good; everything else is asked for again on each load. Until the script has come, `index.html` shows the page's empty
  boxes and "Loading the dashboard", made at build time from the page's own parts (`web/src/features/loading/LoadingPage.tsx`).
- **Sign-in page**: `web/login.html` with `web/src/login/login.css`, built to `app/login.html`
  and `app/login.css`, the fonts to `app/fonts/` by fixed names (`web/vite.config.ts`), so
  the LAN guard can let exactly those through. The server fills in its message. Its one script is the app's own
  `theme.js`, which applies this browser's theme and logo (mark and tab icon); it works without.
- The code: `web/src/lib/` (lanes, menus, formats, the log's steps, the chart),
  `web/src/state/` (the stream into stores, the picked machine) and `web/src/features/` (one
  folder per view). Pages: the queue (`#/`), a job (`#/job/<id>`), history (`#/history`), statistics
  (`#/stats`), usage (`#/usage`) and machines (`#/machines`); the machine picked for CPU, Memory and Disk
  (`/api/metrics?machine=`, told every 2 s while another machine than the host is picked),
  the meter style switch (Auto, Gauge, Rainbow, kept per browser as `mulebox-meters`), and a
  GitHub job's log drawn as its steps, each with its length (live while it runs) and result
  (`web/src/lib/cilog.ts` reads the lines `runners/live_log.py` writes from the runner's own
  files: `mulebox: step at <time>: <name>` as a step starts, `mulebox: step <passed|failed|
  cancelled|skipped> at <time>: <name>` as it ends, and `--- output of <name>`; logs from
  before 0.101 have `mulebox: step: <name>` with no time and a result for failed steps only).
- Every guard below covers it: these are GET routes of one app. The policy has
  `font-src 'self'` for the bundled Geist files. The build has no inline script or style,
  loads nothing from another origin, and sets styles only through the DOM, which the policy
  allows.

## Status model (`common/status.py`)

One place decides how a job is shown; the terminal view and the dashboard both use it.
Input is a public job dict; every function tolerates missing or malformed fields.

- Sections: `running` (starting, running, cleaning), `queued` (uploading, queued, by
  position) and `recent` (finished, newest first).
- Shown state: the outcome of a finished job, else its state. A finished runner
  reservation shows the GitHub job's own result (`passed`, `failed`, `cancelled`) when its
  completed hook read it from the runner (`ci_result`, docs/interfaces-m3.md). One released by
  a mulebox before 0.76.0 has no `ci_result` and, if it passed or failed, shows `released`: it
  only says the slot was given back. `interrupted` reservations keep their outcome.
- A finished job's state carries its mark in every view: a check for passed, a cross for
  failed, a warning for timed out, interrupted or stopped, a stop sign for cancelled. A failed
  GitHub job's row also says the step that failed and GitHub's message on it.
- The tests a finished job ran (1.35.0; design.md, Proof that tests ran; design-system/tests/,
  option B, the user's pick). A finished job's row and detail carry `tests` as a `status` reply
  does (interfaces-m1.md), once its log was counted; `tests.compared` also has `finished_at`. A
  job with a runner's summary shows its count on its row in the Failed, Passed and Recent tabs
  and in History, before the node or the time: "3675 tests", and "+12" when a pass ran more than
  the pass it was compared with. Three verdicts add a line in words under the job's name, where a
  GitHub job says its failed step, coloured on its icon only: `fewer` ("8 fewer tests than the
  last pass: pytest ran 3462, was 3470") and `zero` ("vitest ran no tests: all 213 were skipped")
  in the failed colour, `allowed` ("72 fewer tests, allowed. The agent's reason: ...") in the
  warning colour; `missing` (`tests: required`, no summary) has the line and no number. An
  ordinary failure keeps its count and adds nothing; a job with no summary shows nothing.
  On the job's page a strip under the header says what happened: danger for `fewer`, `zero` and
  `missing`, with "Go to the runner's summary" (the log scrolls to it) and "Open the last pass",
  and for `fewer` the command `mulebox check --fewer-tests "<reason>"` with a copy button;
  warning for `allowed`, with the reason. Under Stages, a Tests panel lists each runner: what
  ran, what was skipped, how that differs from the last pass, the agent's reason, and the pass
  it was compared with as a link with its branch and time. Once a finished job's log is on the
  page, the runners' own summary lines in it are underlined (CSS Custom Highlight API; the page
  finds the lines with its own loose patterns, `web/src/features/job/logMarks.ts`, the counting
  stays in common/test_counts.py). `web/src/lib/tests.ts`, `features/jobs/TestsBits.tsx`,
  `features/job/TestsNote.tsx`, `TestsPanel.tsx`.
- Elapsed: waiting time when queued, running time when active, run time when finished.
- `fingerprint(jobs)`: what changes when a view must redraw. Elapsed time is left out, so a
  ticking clock never causes an event. Where a waiting job may go (below) is in, so a
  capable machine going offline redraws the queue. So is a card's activity (`doing`: stage,
  step, CPU in steps of 10% of a core, and `cpu_waiting_pct` as the card's boosted line words
  it: never, the whole percent under 10, or short; M16.14, common/view_marks.py;
  `doing.cpu_waiting_pct` is null from an older worker; `boost_reach` and `boost_outside`, the
  boost's reach, for the line "Boosted; 2 containers out of its reach"): before
  0.75.2 it was not, and a long job's card kept
  what it showed at its start until something else in the queue changed or the page reloaded.
  A running job's `looks` (1.33.0) is its verdict, as in a `status` reply: `verdict` (`working`,
  `slow`, `waiting`, `asking`, `stuck`, and the calm `quiet_working` and `quiet_usual` of M33.13),
  `text`, `stage`, `last_line`, `limit_s`, and `since` and `quiet_s` when nothing moved or a calm
  verdict holds; `quiet_working` adds `figure` (what of the job's own moves, in words),
  `quiet_usual` adds `usual_gap_s` and `usual_runs` (the stage's longest quiet between lines in
  that many passed runs); both add `holds_until`, the coordinator's time their evidence ends; absent when there is none. It counts by its verdict only.
  `doing.download` (1.15.0) is what the job is downloading, null when nothing is, in the shape
  of interfaces.md, download_watch.py; it counts in steps of 5% of its total (4 MiB with no
  total), and when it starts or stops waiting on the network or stalling. A rate alone changes
  nothing, so it waits for the next event. The React page draws it as the card's Down meter
  (1.15.1, `web/src/lib/download.ts`, `features/jobs/DownloadMeter.tsx`).
  `doing.progress` (1.80.0) is how far the job is, as in a `status` reply's `activity.progress`
  (design.md, Progress), null when nothing tells; it counts in steps of 5% and when its source
  changes. The page does not draw it yet (M14.21's mockups come first).

## Where a waiting job may go (`coordinator/views.py` `placement`)

The dashboard's queue rows add, on waiting agent jobs only: `needs`, `can_run_on` (the
workers whose capabilities cover them, online or not: the same test `queue.claim` makes)
and `waiting_for` (needs.py, when a queued job cannot start now), and on every queued job
`branch_busy`, the job holding its branch (views.py `running_ahead`), which the row names as
`mulebox queue` does ("XFZPMD is running on this branch"). With `waiting_for`, `held_by` names
the nodes whose own checks keep the job waiting (every node that would take it rests or holds
back what it needs), and `retries` is 1 on a job put back in line as its node could not set it
up. None of it is an
assignment: the queue is one line, and the first capable worker with a free slot takes the
job. A running job has its `worker`; a runner reservation its `pinned_worker`.

## Jobs box (`web/src/features/jobs/`, `web/src/lib/lanes.ts`)

Tabs, each with a live count, remembered per browser, each showing one thing: `Queue`
(default, what is happening now), `Failed` (failed, timed out or interrupted) and `Passed`
among the finished jobs the queue keeps, GitHub jobs included, and `Recent` (all of those, so
also cancelled jobs and runner slots released before 0.76.0, which are neither a pass nor a
failure). Ticking times are
keyed by job id, whatever order a tab puts them in. A viewer's first `queue` snapshot is
built when it connects, never taken from the last published event, whose elapsed times
would be stale.

`Queue` is the queue by machine: one lane per worker with its name and state, a block per
running job, and the jobs waiting for it. In the React dashboard a lane with both shows the
running blocks on the left and the line on the right, each under a heading (one column when
narrow), and a line of more than 6 shows its first 5 until "Show all waiting (N)" is pressed
(docs/design-system.md, Several machines). Slots, capabilities and readings are shown once,
in the Machines box, not here. Waiting jobs keep their real positions and appear in
exactly one place:

- a machine's lane, when it is the one place the job can run (a pinned runner
  reservation, or the only capable worker, even if that worker is offline);
- the `next free machine` list, when several machines could take it (named when not all
  of them can);
- the `no machine fits` lane, first and in the alarm colour, when no worker covers its
  needs. A job with a `waiting_for` reason shows it, wherever it sits, marked `stuck`.

With no placement fields (an older server) every waiting job goes to the shared list.

**Holds** (design.md, Holding a node; `web/src/features/jobs/HoldBits.tsx`, `web/src/lib/hold.ts`).
A hold is a queue row of `kind` `hold` with `pinned_worker`, `client` (who holds) and `hold`:
`slots` (0: the whole node), `for_s` (its `--for`), once it has the node `until`, and, when its
dev machine has not renewed it for 60 s, `quiet_since`, `quiet_s` (how long before the snapshot)
and `ends_at` (when it then ends by itself); `quiet_since` is in the queue's fingerprint, so the
page hears of it. While it waits it is a row in its node's line, with a hand, "Hold for
<client>", how much, "for 2h at most", the coordinator's `waiting_for` sentence, the four move
arrows and three dots. Once held it is a card where the running jobs sit, under "Held" when
nothing else runs there: "Held by <client>", how much, since and until when, a Time meter
(time used of `for_s`, one solid fill, not load) with the time left, and one line on what the
node still does; a quiet hold says so in the warning colour with when it ends. Its three dots
offer Release, the moves while it waits, and Copy its id. Jobs waiting for or behind a hold
show the coordinator's own sentence, as any `waiting_for`. A finished hold is a row named
"Hold of <node> / the whole node".

**Kept files** (design.md, Files back; `web/src/features/jobs/FilesBits.tsx`,
`web/src/features/job/FilesPanel.tsx`, `web/src/lib/files.ts`). A finished row in `recent` and
in `/api/history` has `files` when the job kept any or left any out: `count`, `bytes` and
`left_out_count` only, shown as a paperclip and the count before the tests. A job's detail has
the whole of it: `keep` (its entries), `files` (`count`, `bytes`, `left_out` as "path: why",
`left_out_count`, `packed`) and, once finished, `files_pack`: `days` (the node's `files_days`),
`until` (`finished_at` plus those days) and `bytes`, the pack's size on the node, null when it
is gone or was never made. The Files panel, under Stages and Tests, has a row per entry. The
worker reports no count per entry, so the page shows none: an entry reads "nothing" with its
reason, "kept", or names the files of it that were left out (matched by the entry's own
pattern); one entry alone shows the total. Then how long the pack stays, "Download all
(.tar.gz)" (`GET /api/jobs/{id}/files.tar.gz`) and `mulebox fetch <job>` with a copy button; a
pack past its days says when it was removed, and offers no download.

`status_ok` of a `status` request has `steps`, one row per stage, and `common/status.py` reads
them: `current_stage`, `step_duration_s`, `failed_step` ([interfaces-m4.md](interfaces-m4.md),
Job steps). `mulebox status` shows them, and the job view as a waterfall with `steps`, `usual` and `failed_stage` in its reply. A `status` reply, a
watch stream's last `status_ok` and its `result` have `stage` when a job ended badly in a known
stage (`steps.failed_stage`), and `job_event` puts it in the `finished` event.

## Statistics page (`web/src/features/stats/`, `web/src/lib/stats.ts`)

`#/stats`, under the top row like every page. Filters (type, project, source, machine) on top;
today and all time side by side, each with its split between mulebox jobs and GitHub Actions
and what is apart (runs still going, runs with no recorded length); a note that run time is
added up; the last 14 days as stacked columns; one table, by project, type, source, machine or
job name, for today or all time, the top 8 with a way to show all. Two `/api/stats` requests
per change, with this browser's own midnights; told anew within a minute while the page is open. The
design is option A of three the user was shown on 2026-11-10.

## Usage page and a run's usage (`web/src/features/usage/`, `web/src/features/job/UsageLines.tsx`, `web/src/lib/usage.ts`)

What jobs really used, from `GET /api/usage` (design.md, Job usage; the picks of 2026-11-25 from
design-system/usage/). `#/usage`, the sixth view in the header: filters (project, node, type),
passed runs or all runs, and under each node a row per project and job, heaviest first (by the
larger share its highest peaks take of the node): cores and memory as bars whose whole length
is that node, solid to the usual peak, soft to the highest, an ink tick at the size that fits
every run, the numbers in words under each. When jobs ran on several nodes the page asks once
more per node (`worker=`), so a node's bars are its own runs on its own scale. A job's name
opens its runs in History. A gap is said in words (too short for cores; not measured, with
`mulebox setup <node>` when the node's mulebox is older than 1.36.0). Told anew within a minute.

On a job's page nothing new is drawn: `GET /api/usage/<job_id>`, asked once for a finished job and
told every 10 s at most while it runs and its page is in view, puts each peak as one line under the stage
it happened in (a GitHub run's two lines under its one bar, naming the step), the average
cores as the panel's last line, and an ink tick on the running job's Cores meter at its peak
so far. A 404 from an older coordinator shows nothing on a job's page and one calm sentence
on the Usage page.

## Storage page (`web/src/features/storage/`, `web/src/lib/storage.ts`, `web/src/state/storage.ts`)

What mulebox holds on each node, from `GET /api/storage` (HTTP API below): each node's last report
(design.md, Disk use and cleanup on its own), the keep marks and the folders' branch names. The page
measures nothing: a report is what the node's last sweep measured, an hour old at most, and the page
says how old.

- **One copy for the whole page.** `state/storage.ts` is told `/api/storage` when the page opens and
  as it changes while it is in view, and reads it again after a change. The Storage page, the Disk panel's
  line ("Storage: mulebox holds 76.3 GB"), the count on the header's Storage entry and the
  low-space notice all read it.
- **The page** shows the node the top row shows (a picker when there is more than one). On top, on
  every tab: its disk as one ruler (what mulebox holds by kind, everything else on the disk, free
  space, the reserve hatched at the end), whose legend is also the index (each kind mulebox holds
  is a link to the tab that lists it), and the automatic cleanup's block. Under them the page's
  parts as tabs (M33.3; `lib/storageTabs.ts`), each with its own address: `#/storage` the
  Overview, `#/storage/projects`, `#/storage/caches`, `#/storage/docker`, `#/storage/history`.
  - **Overview**, where the page opens: "To decide" with Storage's questions (below) when one
    waits, its count on the tab; "Going next", the three folders that go soonest ("Show all" and
    the cleanup block's "Show what goes next" list the `stays` and `remove` folders of every
    project, soonest first); and a line per part with its size and what stands out in it, leading
    to its tab.
  - **Projects**: a row per project that opens to its branch folders. **Caches and tools**:
    package caches, toolchains, browsers, runners and their checkout copies (`shared.checkout_copies`,
    M23.14; none from an older node), uploads and job folders. **Docker**: its
    totals, said as all of Docker on the node. **History**: the node's cleanups, then every
    node's settings changes, the last 10 of each and all on demand.
- **Storage's questions** (`lib/storageQuestions.ts`, `features/storage/StorageQuestion.tsx`): an
  idle project (`idle` in a report, not `kept`, and with no keep mark made since) asks "Clean
  it?", once per project whichever nodes it is idle on. `storageQuestions(body, first)` lists
  them; their number is the count on the header's Storage entry. `<StorageQuestion>` says one in
  full with its two answers: Keep it (`POST /api/storage/keep`), and Clean it, which lists what
  goes first and removes the whole project only from its red button. `<StorageQuestions />` shows
  every one that waits, for any other place (the notification center, M33.6): all read and change
  the one copy in `state/storage.ts`, so a question answered in one place leaves every place. An
  answer on its way (sending, failed, the list open) is in `state/storageAnswers.ts`, per project,
  not in the card: it shows wherever the question is drawn again, and a failure is never lost
  with a tab. The tabs stand also when the node in view sent no report, so another node's
  question and the history are still reached.
- **A removal and offline nodes.** `POST /api/storage/remove` answers `offline`: nodes never
  asked (`lib/storageOrders.ts` sends the orders). `removeFolders` (`state/storage.ts`, used by
  every removal of the page) compares it with the reports. An offline node whose report lists the
  project or folder is named ("build-2 is offline, so nothing was removed there"); one with no
  report, or a report older than the thing's last job known anywhere, "may still hold it"; only a
  newer report without it counts as empty. In the first two cases those nodes' lists stay, an
  idle project's question stays with what is left to do (also when its only idle entry was on a
  node that did clean), and the low-space review window keeps the branch ticked to remove again.
  What went elsewhere leaves the lists at once; a cleaned project keeps its package caches in
  them, as on the node.
- **Keeps show at once.** A keep mark made since the report takes its folders out of Going next,
  the Overview's Projects line, the cleanup block's forecast and "Show what goes next"
  (`goingNext(report, body)`); in that window a branch kept there stays listed, to be unkept.
- **The automatic cleanup** (since 1.26) is one block under the ruler, from the report's `policy`,
  `sweep`, `held` and `over`: whether it is on and each rule in words (what is off is said as off),
  what the last cleanup removed and freed in Docker, what goes next, and what mulebox holds against
  the space it may use (`max_size`), and from what size agents are told (`warn_size` in the report: 80%
  of `max_size` from a node on 1.30, its own setting before), in the warning colour past that; with `over` above 0 it names
  what blocks the limit (latest, kept or running folders). With the controls on, Settings opens the
  node's settings window on its Storage tab, and Run now sends `POST /api/storage/sweep {node,
  docker: true}`, reads `GET /api/storage/remove/<group>` until every node answered, shows each
  node's own answer, and reads `/api/storage` again after 3, 12 and 30 s for the node's new report.
- **Cleanup history** is on the History tab: the shown node's records of `history`, newest first, 10
  and all on demand. A row says when, what set it off (`trigger`), folders removed, what Docker
  freed (or that it was not cleaned), free space before and after, and the count of errors; it
  opens to the run's length, each removed folder with its reason in words (`why`: `gone` "its
  branch is gone from your dev machines", `unused` "no job for N days", `size` "over the size
  limit"), the image names, and every error word for word.
- **Docker** says what mulebox cleans there (unused build cache, dangling images, images its own
  jobs pulled and no longer use; never volumes or images it never used) and what the last cleanup
  freed. A node before 1.26 reads "shown, not cleaned".
- **A folder's row** names its branch (`branches`; the folder name when the history does not know
  it), its size, its last job and its fate in words: `running`, `kept`, `latest`, `remove` ("goes
  at the next cleanup", with its `why`; "would go (automatic cleanup is off)" when `auto_clean` is
  off) or `stays` with `removed_in` in days.
- **Actions**, with the controls on: copy the path (from the report's `paths`: a project's home is
  `<projects>/<project>`, a branch folder `<projects>/<project>/trees/<folder>`; a worker before
  1.25 sends none and the button is left out), keep (`POST /api/storage/keep`), and clean, which
  first lists what goes and what stays, then sends `POST /api/storage/remove` and reads the group
  until every node answered. Clean on a project's row removes only its folders that would go by
  themselves anyway (`stays` and `remove`), one request with `branch` each: the latest, kept and
  running ones stay. The whole project (no `branch`: the latest folder and the repository too, on
  every node) goes only from an idle project's "Clean it". A removed folder is left out of the lists at once, until a report newer than the
  removal comes. A folder whose branch is not known can be neither kept nor cleaned alone (both
  requests take a branch), and one a job runs in cannot be cleaned. With the controls off the page
  only shows.
- **Notices.** An idle project (`idle`, not `kept`) asks on its own row, and the header's Storage
  entry counts such projects. A node with `short` set (under its reserve, nothing left for the
  rules) is a notice that stops work, under Stops work in the notices panel, counted in the header's
  notices mark (below, Notices in one place); its
  button opens the review window: `short.folders`, oldest first, the `stays` ones ticked until
  they cover `short.need`, a `latest` one offered unticked, a `kept` one not offered. Each ticked
  folder is removed with its own `POST /api/storage/remove`.
- **Settings.** The node's settings window has a Storage tab. Its first panel, across the row, is
  "Space for mulebox" (`SpaceSettings.tsx`, 1.30): "Space it may use" (`max_size`, from a node on
  1.26; agents are told from 80% of it) and "Disk floor" (`keep_free`), side by side, one under the
  other on a phone. Then `unused_days`, `keep_latest` and `idle_days`, from a node on 1.26
  `auto_clean` ("Clean up on its own") and `docker_clean` ("Clean Docker too"), and from a node on
  1.29 `slim_hours` ("Slim idle folders", 0 never), each
  hidden for an older node (Node settings below). One line says what the values on
  screen would do at the next cleanup, worked out in the page from the node's last report
  (`lib/storage.ts`, `preview`): what goes, also past the size limit (the oldest folders that may
  go, as `storage_rules.trim`), how mulebox then stands against that limit, and, with cleanup on
  its own off, that nothing goes and what would.

## History page (`web/src/features/history/`, `web/src/lib/history.ts`, `coordinator/history_query.py`)

`#/history`: the finished jobs of a period, newest first, 50 at a time with "Load more", as a
table (M33.14, design-system.md, History table): Result, Kind, Job, Source, Tests, Ended, Took.
A search box ("Search project, job or branch") searches about 300 ms after typing stops, or at
once on Enter; its cross or Escape clears it. Under it the period: Today (the default), Yesterday,
Last 7 days, Last 30 days, All and Custom (two dates, both days whole), in this browser's own days,
sent as `from` and `to`; beside it the count for the period, "38 jobs today: 31 passed, 4 failed,
3 other". Then the dropdowns Kind (Agent jobs, every full gate, related and ordinary job, sent
as the older `kind=job` filter every node applies, then each kind; each with its count for the
period), Project, Source and
Machine, the Statistics page's own with its wording and labels, then Job name and Result (passed,
failed, cancelled). The values come from the `choices` of the first page, the Statistics page's
list (`coordinator/stats.py` `choices`). The filters live in the hash, such as
`#/history?project=example-app&q=main&period=7d`, swapped in place (no browser history step), so
a reload or a shared link keeps them; an older link's `kind=runner` reads as the CI run kind and
`kind=job` as Agent jobs. Each page is asked for one set of filters: a change of them drops the
cursor at once (Load more never pages them with another's), and an answer for other filters, or
one a newer request replaced, is ignored. With nothing found the page says so and
offers "Clear filters" (the period stays), or "Show all" when only the period is set.

A row's kind is `run_kind` (`coordinator/run_kinds.py`): `gate`, a full run of a gate job whose
pass counts (gate_mark.py); `related`; `ordinary`, any other agent job; `ci`, a GitHub run;
`upgrade` (a restart too); `hold`. A GitHub run the node answered has `smart`, its answers oldest
first (`coordinator/smart_answers.py`): `passed`, `why`, `job` (the mulebox job asked about),
`job_id` (the run it rests on, or null), `asked_at`, `usual_s` (that job's usual length at a yes)
and at a yes `passed_at` and, since 1.138, `took_s` (how long the run it rests on took); since
1.138 also `asked_in`, the step that asked, and `skipped`, the steps it skipped, each step as
`{name, started_at}` (the runner's diary's second it started), only where proven (coordinator/skip_proof.py; design.md,
Why a CI step was skipped); shown only on the row that asked (gate_answers.py `asked_by`; design.md,
CI asks the node). A job's detail has both too, and the queue's rows have `run_kind` (the
waiting line's Kind column) and, since 1.138, `smart` on a GitHub run the node answered (its
card's line, M34.8). A page from a node without them works the kind out from `kind`,
`scope` and `gate`, and shows no answer.

## Processes and access

- `mulebox dashboard serve` runs on the coordinator machine as the user service
  `mulebox-dashboard`. It binds `127.0.0.1`, plus `lan_address` in `lan` mode, and has no
  option to bind anything else.
- `[dashboard] mode` in `node.toml`: `local` (default) serves; `off` exits 0 at once, and
  the unit does not restart; `lan` adds the LAN listener (below). Exit 2 is a configuration
  problem, which the unit does not retry; exit 1 is a failed bind, which it does, because
  Wi-Fi can come up after the service.
- `mulebox dashboard open [--port N] [--remote-port N] [--no-browser]` on the dev machine runs
  `ssh -N -L 127.0.0.1:<local>:127.0.0.1:<remote> <coordinator>`, waits for `/healthz`,
  opens the browser and holds the tunnel until Ctrl-C (exit 0). A tunnel that closes or a
  dashboard that does not answer exits 3, the "unreachable" code. The tunnel is always its
  own ssh connection, never a shared `ControlMaster` one: ssh would otherwise hand the
  forward to the master and exit, and Ctrl-C could not close it. When the route is the relay
  it starts `mulebox dashboard serve-away` on this machine, or finds it, opens its page and exits 0
  (dashboard/away/; `~/.mulebox/away-page/`). That server has these routes of this page's: `/healthz` (+ `problem`,
  why the node does not answer, its error code `problem_code`, `standing` as on the node, known for 15 minutes after the node was last heard, and `relay`, `on` or `off` as the VPS says
  over ssh, asked at most once a minute and only where a stopped relay may be why, else null), `/api/session` (`action_token` null), `/api/events`,
  `/api/queue`, `/api/machines`, `/api/metrics`, `/api/history`, `/api/jobs/<id>`, its `log`, `log.txt` and
  `cancel`. Every other `/api/` address is a 404. All need the cookie that `/open?pass=...` gives and `key`, which it puts after the `#` of the page's address; without them, 401. A cancel has the key in `X-Mulebox-Token` too.

## Waiting questions

Queue rows, machine rows' `jobs` and a job's detail carry `question` (`attendance.fields`:
`number`, `since`, `stop_reason`, `reason`, `stop_at`, `left_s`) only while a question is unanswered.
Every view marks it the same way (`questionMark`): a warning triangle, `needs an answer` and the
time left if the job stays stuck, which keeps moving while it works. The Queue tab adds a count,
and a job's page says what happens. The server sends `left_s` when the whole minutes change (both
fingerprints); browsers count down between (`tickLeft`). A stopped job reads `stopped: stuck`
(`shown_state`, also in history), with its reason as `stop_text` on the job's page, and stays out
of the Failed tab: it did not fail.

## Machines box (`dashboard/machines.py`, `web/src/features/top/MachinesBox.tsx`)

The panel feeds the Machines box, the lanes above and `/api/machines`.

- A row per worker in the coordinator's `workers` table: `name`, `state`, `slots`,
  `free_slots`, `capabilities`, `last_seen`, `jobs`, `cpu_pct`, `mem_pct`, `cores`,
  `net_in_kib_s`, `net_out_kib_s`, `host` (true on the row of the worker on the dashboard's own
  machine, `node.toml`'s `name`; none is when no worker runs there) and `version` (the mulebox
  the worker last reported, null before it did; a change publishes a `machines` event),
  `priority` (`preferred`, `normal` or `fallback` as the worker last reported it, null before)
  and `settings_pending` (true while a change of its settings waits for it; both publish a
  `machines` event when they change), and `quick_place` (M16.11): `busy` while a job runs in the machine's quick place (also
  once the order of the line has none any more, until that job ends), `free` while the place is
  in force and the machine could start a job in it (its free memory can be told: a size and a
  dated memory reading, which a worker older than the place does not give), else null, as for a
  machine offline; a change publishes a
  `machines` event. Plus `total`, `online` and `free_slots` for the cluster.
- **Whether a machine reaches the internet** (M33.16; design.md, Whether the node reaches the
  internet): `internet` is the node's last report, null while offline or from a worker before
  1.150: `state` (`connected`, `out`, `partly`, `unknown`), `since`, `checked_at`, `round`,
  `every_s`, `hosts` (each `host`, `use`, `ok`, `ms`, `error`, `since`) and `stale`: a report
  older than 90 s says `unknown`, with `said` its old state. A new round publishes a `machines`
  event. Check now is `POST /api/machines/{name}/control` `check-internet`, which starts a round
  at once and nothing else; it is answered when `answers` counts one more, or a new `boot` (the
  worker started again) counts any.
- **A node that rests** (design.md, A node that rests; 1.42): `state` is `resting` while a
  whole-node check fails (no slot free); `health` is the node's own report, null while offline or
  from a worker older than 1.41: `resting`, `problems` (each `check`, `message`, `fix` and
  `since`), `withheld` (capabilities left out of its claims), `round` and `answers`, and from
  1.42 `ran` (the checks it runs; those not in `problems` pass), `checked_at`, `next_at` and
  `min_free` (bytes). `disk_free` and `disk_total` are its fullest disk, for the warning under
  10% free (or 10 GB). A `machines` event is published when a check runs, a problem comes or
  goes, or the free space moves a whole GB.
- **Readings.** `cpu_pct` (average over the cores), `mem_pct` and `cores` are what each worker
  last reported with a claim or heartbeat (`workers.load`, M5.3), at most every 2 s; null while
  it is offline or has not reported, and then the box reads `no live data`, never a guess. The
  machine the dashboard runs on gets the hub's own finer sample on top (the row named after
  `node.toml`'s `name`). A `machines` event is published when a reading moves a whole percent.
- `state`: `offline` when not seen for 15 s, else `draining` when paused, else `dev` in dev
  mode (with `free_slots` 0, as it takes only jobs sent to it with `--on`), else `busy` with
  nothing free, else `available`.
- **Seen.** Claims stop while a worker has no free slot, so a job's heartbeats, every 3 s,
  also refresh `last_seen`. The worker lease cannot do this job: at 120 s it would keep a
  dead machine online for two minutes.
- **Held slots** (design.md, Holding a node): `held_slots`, the slots a person's hold takes on
  the machine (all of them for a hold of the whole node), and `held`, `{job_id, client, until}`
  of the first such hold, else null. They are not free and are drawn hatched, before the solid
  boxes of running jobs; the words and the tooltip say how many are held and by whom. A machine
  held whole shows a hand and "Held" as its state on the page (its `state` stays `busy`).
- **Free slots** are counted from the jobs holding a slot, and a hold's slots; the jobs in the
  quick and the light place hold none, so they are in `jobs` and not in the count. The stored `free_slots` is what
  the worker last said in a claim, which is stale while it is busy. An offline machine
  offers none. They are job slots, not spare CPU; per-machine load is M5.3.
- A worker that is gone for good stays listed as offline until removing workers exists
  (M5.2).
- **Out of step** (`dashboard/notices.py`, `web/src/features/notices/sources.tsx`): `notices`, a list of `kind`
  (`worker`, `client`, `skill`), `level` (`danger` for a worker, as jobs can fail; `warning` for
  a dev machine), `name`, `text` and `fix`, dangers first. Each is a notice under "To know" in the
  notices panel, with a button that copies the fix's command; a dev machine's can be hidden.
- **Notices in one place** (M33.6, `web/src/features/notices/`; no route of its own): the page
  builds every notice from what it already reads, and the header's mark counts them. Stops work:
  a machine whose `health.resting` is set, a storage node with `short`, a `node` pause, the pause
  of the last node that takes jobs, every machine `offline`, no online machine reaching the
  internet. To answer: `asks`, and Storage's
  idle projects. To know: `notices`, a machine that reaches the internet only partly, or not
  while others do, a machine with health problems that does not rest, a disk
  under 10% free, every other entry of the queue's `pauses`. Done lately, not counted: answers
  given on this page until the node took them, `allowed`, and what this page did that no route
  keeps (a boost's `boost_taken_from`). Only what stops work stays on the page, as one line
  above the top row. Hiding a notice is kept in this browser (`mulebox.notices.hidden`, added to
  what other tabs wrote, which each tab follows) until the next day, or until its level rises; a
  pause is hidden by its start, so a new pause of the same thing shows. The mark counts requests,
  not rows: three requests folded into one notice count three. An answer to a request names its
  `setting`, and the page sends none while one for the same requests travels or once they are
  answered. The remote-access route mark beside it reads the machines
  panel's `route` (1.154, M27.10, dashboard/remote_route.py): null when no gateway is here (the
  header then shows nothing), `{state: "off"}` while away mode is off (since 1.161.2, a quiet
  icon), else `{state, until}`, `state` `away` (the
  gateway's relay link connected), `connecting`, `unreachable` (the service's last error) or
  `unknown` (its report older than 30 s, or not running); asked of the gateway at most every 10 s. A notice is an online worker on another mulebox than the coordinator,
  a dev machine seen in the last 14 days on another mulebox than the node, or a dev machine
  whose skill differs from its mulebox's. Dev machines say their `client_version`, `skill`
  (`current`, `out_of_date`, `none`) and `client_install` (`checkout`, `pipx`, `uv`, `other`) with
  every `submit`, and since 1.43.0 the same as `dev_machine` on every other request
  (interfaces-m1.md), so an upgrade shows before the next job; the newest word per dev machine is
  kept in the `clients` table (schema 19, `install` schema 34, coordinator/clients.py), and a dev
  machine's fix names the upgrade for its install (`git pull` for a checkout). Dev machines older
  than 0.83.0 say neither and are not listed. Nothing is compared with a release: only installs that disagree.

## `lan` mode

Setup steps: [install.md](install.md). Modules: `lan_commands.py` (CLI, checks before
serving), `login.py` (rules and pages), `session.py`, `password.py`, `cert.py`,
`firewall.py`, `lanfiles.py`, `listeners.py`.

- **Two listeners, one app.** `127.0.0.1:<port>` for the tunnel, with no password, and
  `<lan_address>:<lan_port>`, plain HTTP unless `lan_tls` is on. `lan_port` is `port` unless set,
  so one number works on both addresses; they stay two sockets. The rules follow which
  listener the socket belongs to, never a header, and do not depend on TLS. If the socket
  address is unknown, the request counts as LAN. Forwarded-for headers are ignored.
- **Plain HTTP is a choice, not a default to fix** (user, 2026-11-04): the password and
  pages are readable by anyone who can capture the network's traffic. It suits a network
  where everyone is trusted; `lan_tls` covers the rest. A warning on every visit was
  judged worse than no encryption at home.
- **Screens** (dashboard/screens.py, both servers). A browser that opens a page (`text/html` in `Accept`, not under `/api/`, not
  `/healthz`) gets an unknown address (404), a failure (500), an upgrade that installs or `mulebox off` when a page failed (503) and a closed
  page on a dev machine as one HTML file with its stylesheet in it, which the front end's build makes (`app/screens/`,
  web/dev/screenPages.tsx). The policy of that answer alone allows that one stylesheet, by its hash; everything else keeps the policy and
  the short text answers. With no build the same is said in plain HTML. The error is in the log, never on the page, and
  before a sign-in an unknown address still leads to `/login`.
- **Order on the LAN listener.** Host must be `lan_address` (421), the peer must be in
  `lan_range` (403), then a session is needed. Only `/login`, its stylesheet `/app/login.css`,
  `/app/theme.js`, the tab icons under `/app/icons/` and the bundled fonts under `/app/fonts/` are open without one (`login.is_public`). Pages redirect to `/login`; `/healthz` and `/api/` get 401.
- **`lan_password = false`** turns sign-in off: `/login` redirects to `/`, posts to it get
  404, and no password file is needed. The Host and range rules still apply. It defaults
  to true, and the service logs a warning when it is off.
- **Password.** scrypt hash in `dashboard/password` beside `node.toml`, mode 600. The file
  is looked at with every request, so a new one applies at once and ends every sign-in (since
  1.182). Never an argument: `mulebox dashboard password` prompts, or reads one line from stdin
  when that is not a terminal. Whether one is asked for is `dashboard/sign-in` beside it, `{on,
  over}`: it holds while `lan_password` in `node.toml` is still `over`, so whichever was changed
  last wins. While either file cannot be read an open page closes (signin.py, session.py).
- **Sessions.** 7 days unused, 30 days at most, at most 64 (oldest dropped); kept through a
  restart since 1.184 in `dashboard/signed-in` (mode 600), as hashes, bound to the password in force
  (`sessions.py`). Only `POST /seen` is a use: the page sends it when a person moves the pointer,
  types or comes back to the tab, at most hourly; its own requests and streams are none. A page
  whose sign-in ended returns to `/login` on its own. Cookie: `HttpOnly`, 30 days,
  `SameSite=Strict`, and `Secure` with `lan_tls`.
- **Failed logins.** Per address: 5 free, then a wait of 30 s doubling to 15 min (429),
  even for the right password. Until it is over `/login` answers with a screen that says until when and leads back by itself. One scrypt at a time, so logins cannot starve jobs.
- **Cross-site posts.** `SameSite=Strict` keeps the cookie off them, and `Sec-Fetch-Site`,
  sent by browsers only over HTTPS, refuses them. `Origin` cannot do this: with the
  `no-referrer` policy, browsers send `Origin: null` on a same-site form post.
- **Certificate (`lan_tls` only).** Self-signed, marked CA because phones only fully trust those, with
  `pathlen:0` and name constraints for this one address. Created with the `openssl`
  command, so there is no new Python dependency. Checked at start: exists, matches
  `lan_address`, not expired.
- **Firewall.** mulebox never runs anything as root. `mulebox dashboard firewall` prints a
  script for the operator. Its rules sit in their own table, not in `/etc/nftables.conf`,
  whose usual `flush ruleset` would remove every other tool's rules. The range check in
  the app stands on its own if the rule is missing.
- **IPv4 only.** `lan_address` is IPv4, and the rule drops IPv6 to the LAN port.
- **Files outside the roots.** `dashboard/` holds operator configuration, written only by
  the explicit `cert` and `password` commands, never by a job.

## Controls (`dashboard/cancel.py`, `dashboard/controls.py`, `dashboard/canceller.py`, `web/src/features/job/JobControls.tsx`, `web/src/features/jobs/JobMenu.tsx`)

On by default (`controls = false` under `[dashboard]` takes them away), on the tunnel and on the
LAN address, with or without a password: mulebox is for its owner's own network, and whoever
reaches the queue may steer it, as `mulebox cancel` and `mulebox pause` already let them. A job's
page has Pause or Resume, To front, Up, Down and To end (waiting jobs), Boost or End boost
(coordinator/job_control.py), and Cancel; each online machine in the Machines box has Pause or
Resume (`machine drain` and `resume`). In the Queue tab each waiting job has four arrows for the
same moves; positions are the whole line's, across lanes.
Every running card and waiting row also has a three-dots button opening a menu of that job's
actions, each with an icon and a line on what it does, listing only what applies now (`web/src/lib/menu.ts`).
"Queue actions", beside the tabs, does everything at once: pause or resume all machines, freeze
all running jobs, resume all paused jobs. Each item sends the same request as one button would.
A frozen, paused or boosted job shows a snowflake, pause or bolt icon beside its state, and a
waiting row gives the coordinator's own reason (paused, a paused project, behind an upgrade). `cancel_button`, from before 0.87.0, is read and ignored.
What the protection below keeps out is other web pages in the same browser.

- **The way to the coordinator.** The same `cancel`, `job_control` and `machine` requests the
  CLI sends, to the same `mulebox rpc`, started as a child process instead of over ssh
  (`Canceller`, 30 s limit). So every rule stays in the coordinator, and the dashboard process itself keeps its read-only
  store. `read_reply` in `client/remote.py` reads the answer for both.
- **What it cancels.** Agent jobs before they finish, from a job's page or its three dots, which
  ask twice. For a GitHub run's slot GitHub is asked to cancel the run (interfaces-m3.md), as
  cancelling only the slot would not stop it; a slot with no run address, or a `gh` that is not
  logged in, is 502 with the reason. A finished job is 409. Unknown is 404.
  A coordinator that fails or does not answer is 502, with the reason, and the job is untouched.
  Cancelling twice is harmless. Each cancel is logged with the job and the address it came from.
- **Release** (`POST /api/jobs/{id}/release`): lets go of a hold, waiting or held, with the
  `hold` request's `release` action, as `mulebox release` sends it, so it is recorded the same
  way ("let go": a held one `passed`, a waiting one `cancelled`). A job that is not a hold is
  409 with the coordinator's words, an unknown one 404. It is the first item of a hold's three
  dots and asks once more in the menu's place: "Keep hold" first, where the pointer and the
  focus already are, then "Release now" (`ask` on a menu item, `web/src/ui/Menu.tsx`). The
  cancel route still refuses a hold.
- **The other controls act at once.** None loses work and each has its way back on the same
  spot; a line under them says what is on. A coordinator's refusal is 409 with its own words.
- **Cancel is asked twice.** In the page, not a browser dialog. The first click puts `Keep job` under the
  pointer and takes the focus, so a double click or Enter keeps the job; Escape does too.
- **Cross-site requests.** All of these must hold, and none is a guess at who is asking. With a
  password a session is not enough, as a browser adds the cookie by itself; without one there is
  no cookie, and the token alone is what a page of this dashboard has and another page has not:
  - `SameSite=Strict` keeps the cookie off a request from another site. It does not cover a page
    on another port of this address, which browsers count as the same site, such as a project's
    dev server on the node.
  - `Sec-Fetch-Site` must be `same-origin` when sent, which browsers do only in a secure context.
  - `Origin` must be exactly this page's origin. A form post has `null` under the page's
    `no-referrer` policy, which is why `/login` cannot use this rule; `fetch` sends the real one.
  - `X-Mulebox-Token` must hold `action_token`. With a password it is derived from the session
    by a one-way hash, so it ends with the session and does not reveal the `HttpOnly` cookie;
    without one it is a secret the service makes when it starts, and a page refused with an old
    one asks for the new one once. Only a page of this origin
    can read it from `/api/session`, and a cross-site page cannot set the header, because no
    route answers a preflight and no reply carries CORS headers.

## Guarantees

- **Read-only.** The store is opened with SQLite `mode=ro`, so a write fails in SQLite
  itself. All routes are GET, apart from `POST /login` and `POST /logout` on the LAN
  listener, which only touch sessions, and the controls (above), whose writes happen in a
  `mulebox rpc` process; any other method gets 405.
- **Host check.** Only `127.0.0.1`, `localhost` and `[::1]`, on any port, or `lan_address`
  on the LAN listener; anything else gets 421. This stops DNS rebinding from a web page.
- **Headers on every reply**, errors and streams included: a strict
  Content-Security-Policy (same origin, no inline script or style), `nosniff`,
  `no-referrer`, `X-Frame-Options: DENY`. API replies are `no-store`.
- **Data.** Never returned: job `env`, leases, attempt ids, upload hashes. Docker gives a
  container count only, never names, images or inspect output. Commands are redacted.
- **Logs are text.** They are redacted by the worker before storage. The page appends them
  as text nodes; no code path parses server data as HTML.
- **No external resources.** No CDN, and nothing is built on a node: the React
  build in `app/` ships in the wheel. Fonts are files of the package.
- **File names.** Browser filter lists block some script names outright (`logview.js` was
  one), and one blocked ES module stops the whole page. Check new names in a real browser.

## HTTP API

| Route | Reply |
| --- | --- |
| `GET /healthz` | `{ok, version, lan, sign_in, standing}`; `lan` is true on the LAN listener, `sign_in` when it needs a password; `standing` is why there may be nothing to show: `updating` while an upgrade of this node installs, `off` while `mulebox off` has its mark here, else null (dashboard/standing.py). The page reads it each time its live stream opens, when it comes back into view and, while no stream is open, every minute, and reloads itself when `version` differs from the one it loaded with, once no window is open (1.31; view and minute 1.32.3, for a tab the browser put to sleep in the background) |
| `GET`, `POST /login` | sign-in page and form; LAN listener only, else 404 |
| `POST /seen` | a person is using the page: this sign-in's 7 days start again; 204, 404 where none is asked for (1.184) |
| `POST /logout` | ends the session, 204; LAN listener only, else 404 |
| `GET /api/session` | `{action_token, cancel_token}` (the same value): what this page sends with a change, null with the controls off |
| `POST /api/jobs/{id}/cancel` | `{job_id, state, outcome, cancel_requested}`; rules in Controls |
| `POST /api/jobs/{id}/release` | lets go of a hold: `{job_id, state, outcome, node}`; rules in Controls |
| `POST /api/jobs/{id}/control` | body `{action}`: pause, resume, first, up, down, last, boost, normal; `{job_id, action, state, position, paused, boost, boost_taken_from, moved}` (`boost_taken_from`: the running jobs on the same machine whose boost this one took, empty when none; `moved`: front, before or after, only the moved job pinned; a `priority` only on rows moved before 1.17.1), and `place_reason` and `order` for a queued job |
| `POST /api/machines/{name}/control` | body `{action}`: pause, resume, check (the node checks itself at once, as `mulebox machine check`; its row's `health.answers` counts one more when it did), or check-internet (only its internet check, M33.16; `internet.answers` counts one more); `{machine, action, running}` |
| `GET /api/machines/{name}/settings` | the settings window (Node settings, below); 404 for a name the store does not know |
| `POST /api/machines/{name}/settings` | body with any of `slots`, `priority`, `dev`, `keep_cores`, `keep_memory` (1.38), `keep_free`, `unused_days`, `keep_latest`, `idle_days`, `auto_clean`, `docker_clean`, `max_size` (a node on 1.26), `slim_hours` (1.29), `min_free` (1.41; `choices.min_free` gives `min_gb` and `max_gb`, the node's disk), or `{cancel: true}`; `warn_size` is refused from 1.30; the new window. Only with the controls on, protected like them (Controls); 400 on a value out of range or another key, 409 with the coordinator's words for a refusal, 404 for an unknown machine |
| `GET /api/queue` | status-model snapshot: `now`, `running`, `queued`, `recent`, and `fresh_since` (1.60) when the node booted today and `recent` holds only today's jobs (design.md, A fresh start each day); waiting agent jobs carry `needs`, `can_run_on`, `waiting_for`; every row not finished `usual_s` when its job has a usual length, 0 included (runs of under a second; the waiting row's "usually", M33.1); a running row `place: "quick"` while it runs in its node's quick place (M16.11); every queued row `place_reason` and `order` while an order rule is on, and a moved row (`moved`) always (interfaces-m1.md, `queue_rules`); a GitHub slot also `workflow` |
| `GET /api/queue/rules` | the order rules: `queue_rules_ok`'s body, `{rules, defaults, in_force, modes, quick_limit, levels, projects, project_activity, now}` (interfaces-m1.md; `in_force`, `modes`, `quick_limit` and the mode's fields of `rules` since M16.11; the Order window shows the choice only when `modes` is there), read from the store, and for the window alone `quick_now`: `{min_runs, waiting: [{runs, longest_s, can}]}`, what each job waiting now is judged on for the quick lane (its past runs counted, the longest of the recent ones or null, and whether it can be judged at all: a GitHub run whose runner names no workflow cannot), so the window counts how many are quick under a limit not saved yet. `projects` is the list of names it always was; `project_activity` (since 1.17.7) is `[{name, last_run, runs_7d}]` for the same projects, by name: `last_run` in seconds, `runs_7d` the jobs and GitHub runs of the seven days before `now`. The Order window's "All" lists the projects with `runs_7d` above 0 as active and the rest by `last_run`; a page given no `project_activity` shows one list |
| `POST /api/queue/rules` | body `{rules: {...}}`, a partial change (maps merge, level 0 removes), or `{reset: true}`; the new body, as `GET` gives it. Sent as `queue_rules` like the other controls, and protected like them; 409 with the coordinator's words for a bad level or name, 405 with the controls off |
| `GET /api/machines` | machines panel snapshot (above) |
| `GET /api/storage` | `storage_ok`'s body (interfaces-m1.md) plus `editable`: each node's last report, the keep marks, branch names and `retired` (M33.4, the projects retired now, left out of the lists, never out of the totals). A report holds `at`, `disk` (`total`, `free`, `reserve`), `policy`, `projects` (`project`, `home`, `caches`, `folders` with `folder`, `size`, `last_used`, `fate`, `removed_in`, and from 1.29 `slim` (`done`, `due` or null) and `frees` (what slimming a `due` folder gives back)), `shared`, `paths` (where each part is on the node, since 1.25), `docker`, `idle`, `short` and `removed` (Storage page, above); from 1.28 `measured_at` (when the sizes were measured; `at` is when the plan was made) and `next_sweep` (when the node's next cleanup runs by itself) |
| `POST /api/storage/keep` | body `{project, branch?, keep?}` (`keep` false drops the mark); `{keeps}`. Controls on only, protected like them; 400 on a bad body |
| `POST /api/storage/remove` | body `{project, branch?}`: `project_order` reset with `yes`, as `mulebox project reset --yes`; `{group, nodes, done}`. Controls on only, protected like them |
| `POST /api/storage/sweep` | body `{node?, docker?}` (docker true by default): the cleanup now on every node or one, a `sweep` order; `{group, nodes, done}`, followed at `/api/storage/remove/{group}`. Controls on only |
| `GET /api/storage/remove/{group}` | that removal's answers per node, as `mulebox project reset` waits for them |
| `GET /api/retired?before=` | retired projects (M33.4, `dashboard/retired_api.py`): `{retired, retirements, next_before, totals, auto, editable}`; `retired` the names retired now, `retirements` every retirement in force and past ones 200 a page, newest first (`before` the `next_before` of the page before, null at the end; 400 if not a number), each `{id, project, why, by, origin, at, ended_at, ended_how, ended_job, ended_origin, jobs, kept_files: {jobs, bytes}, snapshot_bytes, freed, left: [{what, job_id, error}], nodes: [{node, state, freed, at, error}]}` (`left`: what the coordinator could not remove, not counted as freed, tried again hourly), `totals` `{retirements, in_force, freed}` of every retirement (`state`: pending, running, done, failed, cancelled or unsupported, a node whose mulebox cannot clean up, never counted in `freed`), `auto` the rule that retires by itself `{days, include_kept, warn_days, by, at, on_since, next: [{project, last_job_at, due_at, kept_files, warned}]}`, `next` every project it will retire within `warn_days`, never one it skips |
| `GET /api/retired/preview?project=` | what retiring a project would remove and keep: `{project, blockers, twins, nodes: [{node, online, supported, bytes, folders, caches}], snapshot_bytes, kept_files, total_bytes, jobs, stays: {images, shared}, retired}`; 404 for a project with no job, 400 with none named |
| `POST /api/retired/retire`, `/back`, `/keep`, `/auto` | bodies `{project, reason?}`, `{project}`, `{project}` ("Keep it": its clock for retiring by itself restarts), `{days: 0\|15\|30\|60, include_kept}`: the `retire` request with the dashboard as its maker; its reply. Controls on only, protected like them; 409 with the coordinator's words (`retire.blocked`), 400 on a bad body |
| `GET /api/asks?history=N` | `asks_ok`'s body (interfaces-m1.md, `asks`) plus `editable`: `asks` (requests that wait), `changes` (the settings history, newest first, N rows, 50 by default) and `agents` (`ask` or `allow`), from the store (1.32) |
| `POST /api/asks` | body `{action: "answer", approve, node?, value?, note?}`, `{action: "undo", change}` or `{action: "agents", option}`; the new body plus `change_id`. Who answered is recorded as "the dashboard, from <address>". Controls on only, protected like them; 409 or 404 with the coordinator's words |
| `POST /api/jobs/{id}/node` | body `{answer: "approve" or "decline", at}`, `at` the pick's own: the owner's answer to an agent's pick of a node (`node_pick`), as `{job_id, pick}`; 409 with the coordinator's words when it no longer waits, or another was made since. Queue rows and the job's detail carry `pick` (`node`, `only`, `state`: in_force, waiting or declined, `why`, `by`, `at`) and `placed` (`node`, `why`) where there is one (1.172) |
| `GET /api/light` | Light jobs (M16.18): `nodes` (each `name`, `on`, `can`, `job_id` in its place or null), `off` (the nodes switched off, as kept), `jobs` (first the exceptions, `slot: true`, then the recent ones, light first: `project`, `job`, `kind`, `workflow`, `light`, `code` (light, busy, unseen, counting, no_workflow), `text`, `runs` of `need`, `cores` (highest average), `memory`, `usual_s`, `held_s` its running time in the last `days`), `changes` (newest first), `version`, `now`. A queue row has `light` (`light`, `code`, `text`) when it is light or left the place, and `place: light` in it; a machine row `light_place` (`free`, `busy`, null while off) |
| `POST /api/light` | body `{off: [node], slots: [{project, job, kind, workflow}], base: version}`: replaces the exceptions, nodes with no light place and jobs that always take a slot (the `light` request's `set`); the same body as GET. 409 when they changed since `base`. Controls on only, protected like them |
| `GET /api/mirrors` | Docker mirrors (M16.17): `node` (every node's list, `["docker.io"]` until changed), `node_set`, `projects` (each project's own list), `known` (projects that sent a job, latest first), `changes` (newest first, up to 20 per list, each `project` (null for every node's), `sources` (null when taken away), `by`, `origin`, `at`), `hub`, `max`, `max_length`, `now`, from the store (1.149) |
| `GET /api/placement` | Where jobs go (M27.11): `systems` (by system: `chosen`, `steps` from the top, each `node`, `far`, `wait_s`, `online`, and `projects` for one in another place), `agents` (`level`: allow, ask or never; `never`: nodes no agent picks), `week` (each project a far node may run: `jobs` of the last 7 days and how many ran `on` each node), `suggested` (by system: the last order an agent suggested, `state`, `steps`, `why`, `by`, `at`, and `code` when approving takes one; 1.173) (1.171). The machines panel has those that wait as `order_asks`, with the order `now` |
| `POST /api/placement` | body `{system, steps: [{node, wait_s}] or null, base: [[node, wait_s]]}` (null: back to the order made without the owner) or `{agents: {level, never}, base: {level, never}}`, with `code` when given: the `placement` request. 200 with `{code_needed}` and nothing changed when it takes the owner's 2FA code; 409 when what `base` says changed since, or for a wrong code. Or `{answer: "approve" or "decline", system, at}` for an agent's suggested order, as it was made `at` (1.173). Controls on only, protected like them |
| `POST /api/mirrors` | body `{project, sources: [...] or null, base: [...]}`, `project` exactly `""` for every node's list, else a name with nothing blank around it (anything else is 400): replaces that list (the `mirrors` request's `set`), or with null takes a project's own list away or gives every node Docker Hub alone (`clear`); the reply is `mirrors_ok`'s body. `base`, the list the change was made from: the coordinator refuses the change (409, "changed meanwhile by ...") when the list changed since. Recorded as the dashboard's (`by.person` "the dashboard", origin `dashboard`). Controls on only, protected like them; 400 for a body that is no change, 409 with the coordinator's words (`mirrors.invalid`) |
| `POST /api/remote/nodes-off` | nodes in other places let in no more; no code, controls on only (1.174) |
| `GET /api/remote` | the Remote access page (M27.10, dashboard/remote_api.py): `{installed: false, route: null}` with no gateway store on this node; `{installed: true, error, route: null}` when the gateway refused (its message); else `installed`, `protected`, `two_factor`, `devices` (each `name`, `short`, `fingerprint`, `projects`, `compose` (1.155), `paired_at`, `last_used`, `trust_ends`, `state` trusted, revoked or expired, `revoked_at`, `revoked_why`), `nodes` (nodes in other places, as a device without `compose`, and once here `online`, `last_seen`, `slots`, `jobs` `[{job_id, project, job, started_at, snapshot, log}]`, a count `{bytes, total?, quiet_s}` or null; 1.174), `far` (their switch: `on`, `since`, `set_by`; null with a gateway before 1.163), `away` (`on`, `until`, `set_by`), `relay` (its address, never the home token), `limits`, `service` (the gateway service's last report: `running`, `version`, `at`, `connected`, `connected_since`, `last_error`, `sessions` `[{device, since}]`, `held` `[{device, uploads, watches}]` (1.155)), `route` and `known` (the node's projects a device may be given, `{name, last_run}` latest first, 1.155); read through the coordinator's request line to the gateway (coordinator/gateway_admin.py), its audit log naming "the owner on the dashboard". Behind the dashboard's session like every route, never on the sign-in page or `/healthz` (1.154) |
| `POST /api/remote/decoy` | body `{relay, hash, code}`: the hash of the decoy on that relay's VPS (dashboard/remote_decoy.py); `code` always, the first one too. 409 `{error, message}` is the gateway's refusal, 400 for anything but 64 hex digits. In `GET /api/remote` each of `relays` then has `decoy`: `{listed, refused, total, last}`, whether its relay took it or would not, and its uses in all, seen or not; `{lost: true}` where it had one that went; or null; left out by an older gateway |
| `POST /api/remote/decoy-seen` | body `{relay, through, generation}`: its uses up to that count seen, of the decoy the notice was about; no code. 409 without `generation`, as from an older page. The machines panel has those not seen as `decoys_used`: `{relay, name, host, count, through, generation, first, last, from}`, and the relays no longer watched as `decoys_off`: `{relay, name, host, why}`, `lost` or `refused` |
| `GET /api/password` | the dashboard's password (M35.1, dashboard/password_api.py): `{lan: false, set: false, editable: false}` in `local` mode; else `lan`, `set`, `code` (this node can check the owner's 2FA code), `url`, `range`, `tls`, `signed_in`, `others` (signed in besides this browser), `here`, `min`, `max`, `editable` (1.182) |
| `POST /api/password` | body `{password, code}` sets the first one; `{password, current}` or `{password, code}` changes it. Applies at once, ends every other sign-in and signs this browser in anew: `{done, ended}`. 409 `{error, message, wait_s}`: `dashboard.password_wrong`, `_wait`, `_short`, `_changed`, or the gateway's `remote.code_*`; wrong current passwords count with the sign-in page's. Controls on only, protected like them (1.182) |
| `POST /api/password/remove` | body `{current}` or `{code}`: no password any more (1.182) |
| `POST /api/password/sign-out` | ends every sign-in but this browser's; no proof (1.182) |
| `GET /api/permission?id=ask-...` | a dev machine's question from away (M36.5): `{id, kind: compose\|project, about (the project), device, state: waiting\|allowed\|declined\|taken_back\|ended, first_asked, last_asked, until, job_waits, known (at home only: a job of it ever ran here)}`; 404 for one never asked, and away for another device's, in the same words. Also on a dev machine's own page |
| `POST /api/permission` | `{id, answer: allow, code}` or `{id, answer: not_now}` and nothing else: the question as it then stands; 409 `{error, message}` is the gateway's refusal. Also on a dev machine's own page |
| `POST /api/permission/take` | `{fingerprint, kind, project}`: a permission taken back, no code (home only) |
| `POST /api/permission/seen` | `{ids}` of `access_news` the owner has seen (home only). The machines panel has the questions that wait as `permission_asks`, and at home `access_news`: `{id, at, what: compose\|project\|revoked\|locked, about, device, fingerprint, by, away}` |
| `POST /api/password/not-now` | an agent's ask put away; the ask itself is `password_ask` on the machines panel, `{reason, who, asked_at, state}` or null (1.182) |
| `GET /api/two-factor` | the owner's 2FA (M35.3, dashboard/two_factor_api.py): `state` (`on`, `off`, `key`: a one-time key waits, `cannot`, `unknown`: the gateway did not answer, with `why`), `since`, `key_until`, `editable`, `plain` (on the network without HTTPS) (1.183) |
| `POST /api/two-factor/begin` | `{key}`: `secret`, `qr` (rows of 0 and 1), `label`, `until`; refused is 409 with `error`, `message` (1.183) |
| `POST /api/two-factor/finish` | `{key, code}`: 2FA is on once the app's first code is right (1.183) |
| `GET /api/bar-icon` | mulebox's icon in each machine's desktop bar (M31.6, dashboard/bar_icon_api.py): `here` (this dashboard's node), `machines` (each `name`, `node`, `here`, `os`, `state`: `on`, `until-login`, `for-good`, `none`, `unknown`, and for `here` also `stopped`; `notify` or null, `version`, `seen_at`, for `here` `notes`), `show_count` (the number of running jobs beside every icon), `editable`, `now` |
| `POST /api/bar-icon` | body `{icon: bool}` or `{notify: bool}`, this node's own icon: installs or shows it, hides it for good, or turns notifications on or off; or `{show_count: bool}`, for every machine's icon (the `asks` request's `show_count` action); the same body as GET. Controls on only, protected like them; 400 for anything else, 409 with the words of what failed |
| `POST /api/logo` | body `{logo: "a".."e"}`: the logo of every browser (the `asks` request's `logo` action, the owner's alone); `{logo, at}`. The machines panel has the same as `logo`, null until one is picked, and the pages carry it as `data-node-logo` on `<html>` (M31.6) |
| `POST /api/remote/revoke` | body `{name}`: the device is refused from now on (the gateway's `revoke`; lowers exposure, so no code). Controls on only, protected like them; 400 for no name, 409 with the gateway's `{error, message}` (1.154) |
| `POST /api/remote/away-off` | the gateway's lock of away mode off (no code), kept in the settings history; the relay's own lock on the VPS is `mulebox away off`'s, from a dev machine. Controls on only; 409 with the gateway's words (1.154) |
| `GET /api/remote/audit` | the gateway's two logs (its `audit` request), newest first, 100 at a time: `{entries, more}`; `?before=<at>` for earlier ones (400 for anything but a time). Each entry as its log wrote it, with `log` `pairing` (audit.jsonl) or `requests` (requests.jsonl); never a key, code or payload. `{entries: [], more: false}` with no gateway here; 409 with the gateway's words (1.155) |
| `POST /api/remote/limits` | body `{set: {sessions, uploads, upload_bytes, watches, queued_jobs: int >= 0, any of them}, code}`: the limits for each device. A raised one needs the owner's 2FA code (six digits), which the gateway checks; without it 409 `remote.code_needed`, a wrong one `remote.code_wrong`. Controls on only; 400 for an unknown limit or a code that is not six digits (1.155) |
| `POST /api/remote/projects` | body `{name, set: [...]}` or `{name, compose: [...]}`, with `code`: the projects a device may use from away, or those of them it may run compose jobs of. Adding one needs the code, taking one off none (the gateway's `projects`); names as given, at most 200. Controls on only; 409 with the gateway's words (1.155) |
| `GET /api/history?limit=&before=&from=&to=&project=&job=&client=&worker=&kind=&run_kind=&result=&q=` | `{jobs, next_before}`, finished jobs newest first, each with `run_kind` and a GitHub run the node answered with `smart` (History page, above), and on the first page (no `before`) `choices`, every value of each filter as `/api/stats` gives it, `counts` (`total`, `passed`, `failed`, `cancelled`, `other`) and `kinds` (how many of each `run_kind`), each count keeping every other filter but its own; `from` and `to` (epoch seconds) keep jobs that finished at or after `from` and before `to`, either left out for an open side, 400 when `to` is before `from` or a bound (or `before`) is no finite number; `run_kind` is gate, related, ordinary, ci, upgrade or hold; `limit` 1..200, default 50; page with `before = next_before`, which keeps the filters. `project`, `job`, `client`, `worker` and `kind` (job or runner) are exact values; `result` is passed, failed (timed out and interrupted too) or cancelled (stopped as stuck too), as `shown_state` shows them, a GitHub run with no result of its own matching none; `q` is part of the project, job name or branch in any case, `%` and `_` taken as typed. Values up to 200 characters; 400 on a bad value |
| `GET /api/jobs/{id}` | job detail with redacted `command`, `cancel_requested`, `log_size`, while it runs `activity` and `looks` as in a `status` reply, and while it waits under an order rule `place_reason` and `order`; 404 if unknown |
| `GET /api/jobs/{id}/log.txt` | the stored log as plain text |
| `GET /api/jobs/{id}/files.tar.gz` | the job's kept files, the pack `mulebox fetch` gets (`<staging>/files/<job_id>.tar.gz`), as `application/gzip` with `Content-Disposition: attachment; filename="mulebox-files-<job_id>.tar.gz"`. Read-only: the id is checked, the pack opened inside the staging folder with no symlink followed (`coordinator/files.py` `pack`), nothing unpacked. 404 for an unknown or unfinished job, one that kept nothing, and a pack gone after `files_days` (`dashboard/files_api.py`) |
| `GET /api/jobs/{id}/log` | live log, SSE (below) |
| `GET /api/events` | queue, machines, metrics and what the page says it shows, SSE (below) |
| `GET /api/metrics?machine=` | no `machine`, or the host's own name: `{history, drops, machine, host: true}`, the kept samples, viewers dropped so far and the host's worker name (null when none runs there). Another worker: `{machine, host: false, last_seen, history}` (Metrics, below); 404 for a name the store does not know |
| `GET /api/stats?from=&to=&day_starts=&by=&project=&job=&client=&worker=&kind=` | job minutes, the `stats_ok` body of interfaces-m1.md (`day_starts` and `by` comma-separated); 400 on a bad value |
| `GET /api/usage?project=&job=&worker=&kind=&runs=&all=1` | what jobs really used, the `usage_ok` body of interfaces-m1.md; 400 on a bad value |
| `GET /api/usage/<job_id>` | one run's `usage_ok` body; 404 for an unknown job |

Bad numbers in `limit` or `before` give 400. An unusable offset or event id is ignored.

## Requests for more space (`dashboard/asks_api.py`, `coordinator/setting_asks.py`)

Rules: docs/design.md, Agents asking for more space. The machines panel of the live stream carries
`asks` (requests that wait, each `{id, node, setting, value, reason, project, job_id, client,
asked_at, state, answer, change_id}`) and `allowed` (settings history rows applied without asking
in the last day), so the notices show them within seconds. A waiting request is a notice under
"To answer" in the panel of the header's notices mark, on every page, with Approve (at the largest value asked for that node),
Review and Decline; from three, one notice with the count and Review all. Review opens a window
with the reason, who asked, the space bar (held, the limit now, the part a yes adds, the 80% mark)
and another value. An answer is said in a toast, with Undo, and stays under "Done lately" until
the node has taken it. An `allowed` row is a line there with Undo and Got it, which hides it in this browser. The
header's Agents button opens the Agents window: Ask me first or Allow, and record it. The Storage
page shows the settings history under the cleanup history, with Undo on a row that is `undoable`.

A history row: `{id, node (null for the Agents option), setting, old, new, how (owner, approved,
approved_other, declined, allowed, undo, agents), asked ({value, note, asks: [...]} or null), by
(who confirmed, null when nobody did), at, in_force_at (when the node reported the new value),
undo_of, undoable}`.

## Node settings (`dashboard/node_settings.py`, `coordinator/node_settings.py`)

A machine's settings window: the values it has, what waits, the suggestion. Rules: docs/design.md,
Node settings. Both GET and POST answer the same body, the coordinator's `node_settings_ok`
(interfaces-m1.md), plus `editable`:

```json
{"worker": "build-1", "online": true, "draining": false, "version": "1.16.0", "running": 1,
 "applies": true,
 "current": {"slots": 2, "priority": "normal", "dev": false, "keep_free": "10%",
             "unused_days": 7, "keep_latest": true, "idle_days": 14, "auto_clean": true,
             "docker_clean": true, "max_size": "20GB", "slim_hours": 12},
 "pending": {"slots": 3}, "pending_since": 1789000000.0, "error": null,
 "suggested": {"slots": 4, "reason": "16 cores and 34.4 GB of memory, at about 4 cores and 6 GB a job"},
 "choices": {"slots": {"min": 1, "max": 64}, "priority": ["preferred", "normal", "fallback"],
             "dev": [false, true], "keep_cores": {"min": 0, "max": 16}, "keep_memory": {"max_gb": 34},
             "keep_free": {"max_share": 90}, "unused_days": {"min": 1, "max": 365},
             "keep_latest": [false, true], "idle_days": {"min": 1, "max": 365},
             "auto_clean": [false, true], "docker_clean": [false, true], "warn_share": 0.8,
             "max_size": {"off": "off"}},
 "defaults": {"keep_free": "10%", "unused_days": 7, "keep_latest": true, "idle_days": 14,
              "auto_clean": true, "docker_clean": true, "max_size": "20GB", "slim_hours": 12},
 "editable": true}
```

- `current` is what the node's node.toml holds, as its worker last reported; null (`applies`
  false) for a worker older than this or not yet claimed, which cannot take a change: a POST is 409.
- `pending` is a change the coordinator holds until the worker writes it, within seconds while it
  is online, else when it is back (`online`); null once applied. `error` says why it could not be
  written (for example a node.toml that is a symlink); it stays until a new change or `cancel`.
- `dev` is in `current` only for a worker on 1.23 or later; a POST of `dev` for an older one is
  409, and `dev: true` for the coordinator's own node is 409 too (design.md, Which node runs a
  job).
- The disk settings are in `current` only for a worker on 1.24 or later; a POST of one for an
  older worker is 409. `defaults` are what a node has when node.toml says nothing.
- `suggested` comes from the cores and memory the worker last reported, null before it did. It
  is never applied by itself.
- `running` counts jobs and GitHub slots on it now. A lower `slots` stops no job: the node takes
  no new one until it is under the new count.
- `editable` is false when the dashboard's controls are off; there is no POST route then (405).
- GET reads the dashboard's read-only store; POST sends `node_settings` through the canceller's
  `mulebox rpc`, as `mulebox machine config` does. While a change waits, `/api/events` sends a
  `machines` event with `settings_pending` true, and another once it applied.
- The page's window for it is `web/src/features/machines/NodeSettings.tsx`, with a Jobs tab (slots,
  priority, dev mode) and a Storage tab (`tab-storage`; the disk settings, `StorageSettings.tsx`, and
  those of 1.26, `StorageLimits.tsx`, which sends a size off as `"OFF"`): it reads on open,
  again when the machine's row changes (state, jobs, slots, priority, version,
  `settings_pending`) and as it changes while it is open (`told`, below), as a row reads `settings_pending` before
  and after a failed write and only this body has `error`. An answer older than a newer request
  is dropped, and after every POST it reads once more. It sends only the settings that differ
  from what was last sent; one pending setting is dropped by asking for the value the node has.

## Server-Sent Events

`/api/events`: one stream for the whole page.

- Events: `queue` and `machines` (snapshots, sent only when they change), `metrics` (every
  2 s) and `metrics_history` (`{history}`, only in a snapshot).
- `hello` (`{key}`): first on every stream. With it the page says what else it shows: `POST /api/watched`
  `{key, turn, paths, again}`, all of them each time, `turn` counting up (an older one that comes late changes nothing);
  those in `again` are told anew though unchanged.
  `paths` are addresses of the GETs above, at most 1000, of those in `watched.py` (`EVERY`); another is a 400, a closed
  stream's key a 404. Needs no token, as it changes nothing.
- `told` (`{path, body}`, or `{path, status, text}` when the GET would be refused): at once for a new path, then when its
  answer changed. For `/api/metrics` the later ones are `{path, more, from}`: `more` is the body with the new readings
  alone, and readings before `from` are to be dropped. `hello` and `told` have no id and are not replayed.
- Ids are `<epoch>-<seq>`; the epoch is random per server process. A reconnect with
  `Last-Event-ID` gets what it missed from the last 256 events. If the id is from another
  process or too old, the viewer gets a fresh snapshot instead.
- A viewer more than 64 events behind is dropped, so it can never slow anyone else; its
  browser reconnects and resumes.
- `beat` (empty, every 5 s with nothing else to send, on both streams): a connection can die
  with no error, so a page that hears nothing for 20 s opens the stream again.

`/api/jobs/{id}/log`: starts at `Last-Event-ID`, else `?offset=`, else `?tail=` bytes before
the end, else 0.

- `log` (`offset`, `next_offset`, `data`): the event id is the byte offset after the chunk,
  so a reconnect resumes exactly there.
- `state` (`state`): when the job's state changes.
- `end` (job detail): once, after the whole log of a finished job. The page closes the
  stream on it; otherwise the browser would reconnect.

A page reopened after a dead connection asks with `?offset=`, the last `next_offset` it got.

## Metrics

Sampled once however many viewers there are (`hub.py`). Blocking reads run in a thread.

| Value | Every | Source |
| --- | --- | --- |
| `cpu` (percent per core), `memory`, `swap` (`total`, `used`), `self` (own CPU and RSS) | 2 s | `/proc` |
| `docker` (running containers, or null) | 5 s | Engine API socket |
| `jobs_memory` (bytes, or null without cgroup v2) | 5 s | The working set (`memory.current` less the `inactive_file` page cache) of the agent job units, of the services of GitHub runners running a job (an idle listener is not counted), and of the containers of both: labelled `mulebox.job`, or started by Compose from a runner's `_work` folder |
| `disk` (one entry per file system holding a root) | 30 s | `statvfs`, never `du` |
| `docker_disk` (bytes, or null) | 5 min | Engine API `GET /system/df`: image layers, containers, volumes and build cache, the total `docker system df` gives; Docker sizes every layer for it (0.7 s on a machine with 59 images) |

`jobs_memory` leaves out page cache the kernel can drop at once, as `used` does. The Memory box
shows it as Jobs and swap as Swap, the Disk box `docker_disk` as Docker, on the dashboard's own
machine only. The last 150 samples (5 minutes) are kept. Missing values are null, not errors: without
`/proc` (macOS) or Docker the dashboard still runs.

**Other machines** (`dashboard/machine_history.py`, `dashboard/metrics_api.py`). Each worker
sends with its claims and heartbeats, in `load` (interfaces-m1.md), `cpu` (percent per core),
`memory` (`total`, `available`, `used` bytes) and `disk`, the fullest file system under its
roots (`roots`, `total`, `used`, `free`; common/disk.py `fullest`), read in the same sampling as
`cpu_pct`, at most every 2 s, by no extra process. The coordinator keeps the latest in
`workers.load`. The hub's machines loop, which reads the workers every 2 s anyway, keeps an
entry per worker each time its `last_seen` moved on by 1.5 s or more: `{t, cpu, memory, disk}`,
`t` being `last_seen` and `disk` a list of one, so the host's shape without `self`, `docker`,
`viewers`, `swap`, `jobs_memory` and `docker_disk`. Up to 5 minutes and 200 entries per worker, in the dashboard process only; a worker
removed from the store is forgotten, and a restart starts empty. An offline worker answers
`history: []` with its `last_seen`. A worker before these readings gives `cpu: []`,
`memory: null` and `disk: []`. The page is told this every 2 s (`told`, above) while such a machine is picked; the
host's samples keep coming on the event stream.
