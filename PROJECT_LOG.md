# Project log

Every change to this repository is logged here, newest first, in the same commit as the
change, together with the version bump it causes. Rules: [AGENTS.md](AGENTS.md) (Versioning).
The 0.x entries are in [docs/project-log-0.md](docs/project-log-0.md).

Entry format:

    ## <version> - <YYYY-MM-DD> - <patch|minor|major>
    - what changed and why (one line each)

## 1.221.15 - 2026-12-29 - patch
- Roadmap: 1.221.14 released, and what is left to see away from home

## 1.221.14 - 2026-12-29 - patch
- Two machines that switch a relay within the same second: the relay also says which end is written now, so it is set to come back after a restart
  of the VPS only when nodes need it or somebody turned it on for good, and an end that nodes undo is not promised on the page

## 1.221.13 - 2026-12-29 - patch
- A relay that is told to start but does not come up, as when its port is taken, is said so and not called on; a start for a time no longer
  keeps the relay from coming back after a restart of the VPS when another machine let nodes in at that moment

## 1.221.12 - 2026-12-29 - patch
- A relay started for a time confirms its end in its own answer, not through its status file some seconds later: quicker, and a status file that
  cannot be written no longer has a start refused and undone

## 1.221.11 - 2026-12-29 - patch
- Roadmap: `mulebox off` and `on` as seen on the real node, and what is open before and after the release

## 1.221.10 - 2026-12-29 - patch
- Two machines that switch one relay at the same moment: every change of its end is made under one lock on the VPS, and a start that is taken
  back is checked and undone there in one step (`back` on the `until` command's stdin), so another machine's switch is never lost

## 1.221.9 - 2026-12-29 - patch
- Two dev machines that give a relay a time in the same moment: the one whose time does not hold says so and leaves the other's alone

## 1.221.8 - 2026-12-29 - patch
- The gateway, after Astra's second look: putting a relay's old address back never leaves a device with a token of the new one, and each decoy has
  an id of its own, so an answer to an old alarm cannot hide one of a decoy that was set again

## 1.221.7 - 2026-12-29 - patch
- Starting a relay for a time, after Astra's third look: only the very end that was asked for, read back from the relay, counts as confirmed; a start
  that fails says whether the relay could be put back; `mulebox away on --for` says when the relay did not confirm its end

## 1.221.6 - 2026-12-29 - patch
- Relays, after Astra's second look: the dashboard says a timed start worked only once the relay confirms its end, else the relay is put back as it
  was; `relay install --expect` fetches a certificate only when the reviewed plan did, or said that it could not see one; a relay whose lock
  the node cannot write has its own words

## 1.221.5 - 2026-12-29 - patch
- Isolated runners, after Astra's second look: a Docker that does not answer for a moment is never taken for a run that ended, so none is cut off
  or loses its slot when the worker restarts; `mulebox off` looks for each one's containers itself before it says that it is off

## 1.221.4 - 2026-12-29 - patch
- The gateway, after Astra's review: a relay whose lock cannot be written stays shut while the others go on; a relay change that is put back drops the
  tokens given meanwhile; a lock shut during a connection check is no success; a decoy never makes the device list too long for the relay, and
  an answer to an old alarm hides no new one; a device's daily limit counts each token

## 1.221.3 - 2026-12-29 - patch
- Remote access from a dev machine, after Astra's review: `away off` fails and names every relay it knows that may still be open, in place of saying
  that nothing reaches the node; a relay that does not start shuts only its own lock; a relay that may come back with its VPS is not said to be
  off. `relay install --expect` covers the port and name of a first install and no longer refuses over a certificate only root can see. The
  dashboard refuses a timed start that nodes in other places would outlast

## 1.221.2 - 2026-12-29 - patch
- Turning mulebox off, after Astra's review: a device away from home hears only that the node is off and since when, never by whom or why, in every
  reply. `off` after `off --now` no longer waits for a run that is gone, says so when a container does not stop or Docker does not answer, and
  removes what a failed cleanup left. A waiting hold gets no turn meanwhile. `status` on a worker says that the queue's node is off, an icon
  hidden until the next login stays so, and `mulebox help run|nodes|away` show their group too

## 1.221.1 - 2026-12-29 - patch
- From Astra's review: a device away from home is no longer told who paused a project and why, as it is not for a node; Waybar's tooltip has the
  command that turns a node on before any failure. A test no longer has the minute in its name, which could stop a full check

## 1.221.0 - 2026-12-29 - minor
- The icon in the desktop's bar shows a paused node (two bars) and one turned off (a power sign), apart from idle and from no connection, on
  Mac, Linux and Waybar. The menu says who, why and since when on two lines, what a node that is turning off waits for, and how to turn it on;
  no start time is given while nothing can start. From the owner's look at the icon during the first real `mulebox off`

## 1.220.8 - 2026-12-29 - patch
- Fixed, seen on a real node: `mulebox off` left the containers of a failed job running, as they are kept 15 minutes for a rerun

## 1.220.7 - 2026-12-29 - patch
- Fixed, from the first complete `mulebox off` and `on` on a real node: `off` ended with an error when a job's slice had just ended by itself, and an
  icon that could not start kept the node from its jobs after `on`. The icon now starts last, after the node takes jobs, with the program
  that is there when this version's cannot be had

## 1.220.6 - 2026-12-29 - patch
- Fixed, from the first `mulebox off` on a real node: it waited for ever for isolated GitHub runners that only stood by, as their containers always
  run. It looks for a real run inside them, the worker ends the others, and `--now` leaves no such container behind

## 1.220.5 - 2026-12-29 - patch
- Docs, website and pictures brought up to date with everything since 1.211.5: away.md as one path from setting up to being away, how to upgrade a
  setup, relay.md in order, the error screens, `mulebox off`, `on` and `status`, three new views in the website's tour, 8 new pictures; the skill's
  guide on remote access. `tools/terminal_page.py` draws a command's output as a picture (M36.12)

## 1.220.4 - 2026-12-29 - patch
- Fixed: `mulebox status` on a dev machine said "away mode: off" of a node that is always connected, as the node gave only an end time

## 1.220.3 - 2026-12-29 - patch
- Tests: the decoy's test sets the relay before it pairs a machine, as a first relay now clears the machines' tokens

## 1.220.2 - 2026-12-29 - patch
- Fixed, from a security review of several relays (no way in found): whatever takes access away works on a full disk too, or says plainly that it did
  not; a relay that announces machines without end can neither fill the disk nor slow the others; a relay turned off, and who uses which, hold through
  a rollback; a new first relay gets no token of the old one; the relay's address is shown and checked with the code, so a changed name cannot
  mislead it; one relay whose files cannot be read shuts alone
- The gateway's log of requests keeps its newest 8 MB

## 1.220.1 - 2026-12-29 - patch
- Fixed, from a security review of the VPS alarm (no way in found): setting it takes the owner's code, the first time too; root follows no link in the
  relay's folder; the page keeps showing that the token was used after Seen, and says when a relay lost its alarm
- Fixed: `relay install --expect` refused the owner's own plan when it was made without root. The digest covers the sudo rule's text and the
  certificate's name in each case

## 1.220.0 - 2026-12-29 - minor
- An alarm for a relay's VPS: `relay install` leaves a token there that no machine has; when somebody shows it, the gateway turns them away and the
  dashboard says under To answer that the VPS was broken into, when, from where and what to do. `relay home add` prints one line with all a node
  needs; a relay installed before gets it by installing again and pasting a hash. It stops nothing by itself, and silence proves nothing (M36.13)
- Tests: the page's list of the gateway's messages has `relays`

## 1.219.1 - 2026-12-29 - patch
- Tests: mulebox's logging is put back after every test; a command that logs warnings alone hid the lines that a later test looked for

## 1.219.0 - 2026-12-29 - minor
- Several relays in one coordinator, each with its own name, token, time and switch; the owner picks which one each dev machine and each node in another
  place uses, and a backup that takes over by itself. No relay knows of another or gets its tokens. `mulebox away on|off --relay <name>`, `mulebox
  remote status` says which is in use; with one relay nothing changes, and no step is needed (M36.4)
- Fixed, from a security review of 1.218.0 (no way in without a code found): the lock shuts also when the disk is full; a relay's home token is taken
  by the dashboard only over ssh or HTTPS; a failed turning on never leaves more open than was asked; the relay is probed once in 10 s at most, and
  its messages cannot keep the disk busy

## 1.218.3 - 2026-12-29 - patch
- Roadmap: docs, wiki, website and pictures brought up to date before the release (M36.12)

## 1.218.2 - 2026-12-29 - patch
- Tests: what the gateway says it can do is compared with its own list, not with one typed into three tests

## 1.218.1 - 2026-12-29 - patch
- Gateway: setting a relay is a function of its own, as the one that answers requests had grown past clippy's length

## 1.218.0 - 2026-12-29 - minor
- Remote access turned on from the node's dashboard at home: 3 hours, another time or until turned off (always connected, also after a restart), with
  the 2FA code; off at once with none. The relay is asked first, so one that is off spends no code, and a step that fails puts the lock back.
  A first relay can be added there. `mulebox away on --always` does it from a dev machine
- `mulebox dashboard open --relay`, and Relay in the desktop icon's menu: a dev machine starts and stops the relay on its own page, over the user's ssh
  to the VPS, at home and away, also while the node is out of reach. The error screens lead there
- A warning 14 days before a pairing ends, on the dev machine and at the node (M36.2, M36.10)

## 1.217.2 - 2026-12-29 - patch
- Fixed, from a security review of 1.217.0 (no way to a permission without the owner's code found): many lock-outs never push a permission given
  from away out of To know; reading a question starts nothing on the node beyond what the notices do; an older dev machine gets the fix it
  knows; a project added with a code must have a name a project can have

## 1.217.1 - 2026-12-29 - patch
- Tests: `permission` is on the list of messages, and among those a dev machine's key on the LAN may not send, as it already was in the code

## 1.217.0 - 2026-12-29 - minor
- A job refused away from home for want of a permission (compose, or a project not on the device's list) becomes a question: the agent gets
  the exact words and `mulebox dashboard open --ask <id>` for its user, waits up to 10 minutes, and the job starts by itself once allowed with a
  2FA code. Not now ends the wait at once and holds for 7 days. The question stands under To answer too; what was allowed from away shows at
  home with Take back. `mulebox remote ask` asks ahead, and `doctor` and `remote status` say what would be refused (M36.5; contract 67)

## 1.216.1 - 2026-12-29 - patch
- Roadmap: the approved maintenance screens are kept for later use

## 1.216.0 - 2026-12-29 - minor
- Error screens in the dashboards, in Astra's design: an address or job that does not exist, something broke, too many wrong passwords, the node
  updating or turned off, a page that has closed, and on a dev machine away from home why the node is not reached (relay off, away mode off, or
  both named when it cannot tell), each with the one step that helps. They show only where there is no data to show; the relay's address
  keeps the web server's plain 404 (M36.7)

## 1.215.3 - 2026-12-29 - patch
- Fixed, from a review of `mulebox off` and `on` (13 findings, all right): a GitHub run on a one-job runner is waited for; a dropped ssh, a full
  pipe or a power cut at any step loses neither the list of what was on nor the pause to lift; no upgrade, service change or claim gets in
  between; a Mac's agents stay off after a login; a pause the owner makes meanwhile stays; `status` answers within 14 s everywhere

## 1.215.2 - 2026-12-29 - patch
- Fixed, from a security review of 1.215.0 (no way in found): codes sent on and on during a lock-out leave one audit line, not one each, which
  could push others out of view; the dev machine's page sends a code through the relay or not at all, never over ssh; a device does not
  read the key of a machine it revoked; a refused request's project is not written to the log

## 1.215.1 - 2026-12-29 - patch
- Tests: `remote_read` and `remote_change` are on the list of messages a dev machine's key on the LAN may not send, as they already were in the code

## 1.215.0 - 2026-12-29 - minor
- The Remote access page in the dashboard a paired dev machine opens away from home: its own projects and permissions, limits and audit log.
  With a one-time code it allows compose, adds a project or revokes another dev machine; without one it takes its own back or shuts the lock. The
  gateway answers these itself (`remote_read`, `remote_change`, `remote-page-v1`) and the relay passes them sealed. Wrong codes from away
  count per device, each lock-out twice as long, and never lock out home. Devices are a list with one open beside it, at home too (M36)

## 1.214.0 - 2026-12-29 - minor
- `mulebox off` and `mulebox on`, here or for a node by its name: all of mulebox stops, also after a restart, and comes back as it was. A
  node lets its running jobs end first (`--now` does not); a job sent to one that is off is refused with `node.off`, on a dev machine that is
  off with `dev.off`. An upgrade never turns a machine on. `mulebox status` with no job: this machine, what runs and its memory, the node,
  the relay (M36.11, the owner's ask; contract 66)

## 1.213.0 - 2026-12-29 - minor
- `mulebox --help` shows the commands of most days by what a person wants to do, on one screen, in place of one flat list of over 60 with
  mulebox's internal ones among them. `mulebox help all` has every one, those typed on a node or the VPS apart; `mulebox help <word>` one
  command, one part or whatever has the word; a mistyped command says which was meant (the owner's ask)

## 1.212.1 - 2026-12-29 - patch
- Design note and mockups of M36, the relay controlled from anywhere: everything from the dev machine's own dashboard, the relay only passing
  sealed messages, a permission asked for by a link, always connected, several relays; roadmap: M36.11, `mulebox off` and `on`

## 1.212.0 - 2026-12-29 - minor
- `sudo mulebox` works on the VPS: `relay install` links the owner's mulebox where sudo looks, never over another program, and uninstall takes
  the link away. `mulebox relay on --for 3h`: the relay stops by itself; `relay status` says when (M36.1)
- A network that changes or drops under a job (M36.6): the gateway tries a cut connection to the relay again, up to 4 times; a command that waits
  chooses its way anew after a drop, LAN first. A compose service may share the network of another service of its own job from away
- Refusals an agent can act on (M36.9): every error that needs a person says what is off, who turns it on, where and from which place that
  works, and what to do after; `--json` errors have `who`, and `ask` where a permission is missing; `mulebox doctor` and `mulebox remote status`
  work from away and say what is not allowed there, and what the walls refuse in the compose files (contract 65)
- Remote access page: the Devices tab lists only what is trusted now; revoked and expired ones are in a Device history tab, under one name
- Fixed: an upgrade asked from away could end as `remote.entry_down` though the node had answered
- Roadmap: M36.5 to M36.10; error screens for the dashboards, drawn by Astra and approved (design-system/m36)

## 1.211.6 - 2026-12-29 - patch
- Roadmap: M36, the relay controlled from anywhere (the owner's asks): `sudo mulebox` and `relay on --for` on the VPS, on from the dashboard
  and always connected, a page on the VPS for the phone, several relays

## 1.211.5 - 2026-12-28 - patch
- Docs and website: the Docker images tab of Statistics in the guides, the commands page and the dashboard tour; both pictures of
  Statistics retaken

## 1.211.4 - 2026-12-28 - patch
- Roadmap: M27.24 done, the dashboard is told what changed; what still asks is in the parking lot

## 1.211.3 - 2026-12-28 - patch
- Roadmap: M31.9 done, the Mac menu opens under its icon in the owner's use

## 1.211.2 - 2026-12-28 - patch
- Roadmap: M33.20 done, seen with real downloads from two sources on the deployed dashboard

## 1.211.1 - 2026-12-28 - patch
- Docs: the pictures of the Linux icon's panel and menus retaken with History in them (M27.23, done); the dashboard measured to ask
  for nothing again and again (M27.24)

## 1.211.0 - 2026-12-28 - minor
- Statistics has a Docker images tab: what each source of images gave (Docker Hub and every mirror), in the order they are asked:
  how much, images served, speed, and how many it passed on to the next and why. `mulebox stats` says it too. Counted from this
  version on, for images that jobs needed and the node lacked (M33.20, the owner's ask; schema 58)

## 1.210.0 - 2026-12-28 - minor
- The dashboard no longer asks again and again: a page says what it shows, and is told on the stream it has open anyway, only when it
  changed (`hello`, `told`, `POST /api/watched`; design.md, Pushed, not asked). An open job, another machine's graphs, Settings, the
  Remote access page, Statistics, Usage, Storage, requests and retired projects. With no such stream a page asks as before (M27.24)

## 1.209.2 - 2026-12-28 - patch
- Fixed: `mulebox relay uninstall` took away the certificate given with `--cert`, though it says that it keeps it. Now only `--purge` does
- The install, relay, GitHub runners and troubleshooting guides read whole against the code, and what was out of date corrected: what
  applies with no restart, six package caches, the names of a runner's places, upgrades from away, the relay's sudo rule (M27.23)
- `mulebox runner caches --help` names all six caches
- Roadmap: the dashboard's password in Settings, the icon's menu and its History are done, seen by the owner (M35.1, M31.8, M31.10)

## 1.209.1 - 2026-12-28 - patch
- Roadmap: the relay's mark and the dashboard from away wait for one try from another network (M31.13, M27.22)

## 1.209.0 - 2026-12-28 - minor
- The icon shows when this machine reaches the node through the relay: a small chevron at the logo's lower left, on macOS and Linux,
  with every logo and state. The tooltip says so too, and a line under History, with until when away mode is on (M31.13, the owner's
  ask). When neither home nor the relay answers the logo is struck through as before, and the menu says why
- Fixed: the test of a click on History failed on GitHub's Mac, where a made click does nothing as nobody is at its screen

## 1.208.1 - 2026-12-28 - patch
- Fixed on macOS: the icon ran without being in the menu bar once macOS remembered it as hidden, which another script run by
  `osascript` can cause. It now asks to be shown each time it starts

## 1.208.0 - 2026-12-28 - minor
- The icon's menu starts with what runs: failed jobs are gone from its top, and one nobody saw no longer puts the "needs you" dot
  on the icon. They are under History, with the last five results. An agent's request and a pause still show (the owner's ask)
- Fixed on macOS: a click on History opened nothing. Its list, and that of the waiting jobs, now open inside the menu, right under
  their row, and close with the next click
- `mulebox status --bar` with no `--menu`, Waybar and notifications tell of failures as before

## 1.207.1 - 2026-12-28 - patch
- Fixed: in a browser window under about 750 px high, Settings showed an empty pane for a category low in the list (Agents, Password,
  Logo): the whole window scrolled with the click. Now only the list and the pane scroll, each on its own
- Docs, website and pictures brought up to date: downloads in line and data kept fresh have their own part in Features and a picture
  each, the README names them, the agent guide has `download:` and `data:`; every dashboard picture retaken (M27.23)
- `tools/screenshots.py` takes the sign-in page in the theme it is asked for

## 1.207.0 - 2026-12-28 - minor
- A waiting job's download shows how much has come and how fast with Docker mirrors in the list too: Compose pulls the image, as
  `docker pull` prints no amounts without a terminal. A running job's card has them as well, and a pull of over 30 minutes
  is no longer taken for dead (M16.25)
- A project's `download:` step whose tool gives no amount says that it goes on, what it printed last and how long ago
- An open dashboard page moves a waiting download's figures by itself; until now they came only with another change of the queue

## 1.206.0 - 2026-12-28 - minor
- The bar's icon shows a lost connection within a minute, where it took about 4: 45 seconds without a word from the node, in place
  of three tries in a row, and a break shorter than that changes nothing. It clears itself within half a minute of the node's return (M31.12)
- The menu says since when there is no connection and why, as far as this machine can tell: no network here, away mode off, or the relay
  silent too. `mulebox status --bar` has it as `why`
- An icon that starts no longer shows "no connection" from an earlier run before it has tried

## 1.205.0 - 2026-12-28 - minor
- The dashboard opens faster on a slow line: its script is sent compressed (246 KB with Brotli, 300 KB with gzip, was 1,000 KB), and a browser
  keeps it until an upgrade changes it. The build makes the compressed copies, so a node compresses nothing while it serves (M33.19)
- The page is no longer blank while the script comes: its empty boxes and "Loading the dashboard" show at once

## 1.204.9 - 2026-12-28 - patch
- Roadmap: how far a waiting job's download is, also with Docker mirrors (M16.25), and what each mirror gave, in Statistics (M33.20)

## 1.204.8 - 2026-12-28 - patch
- Security: `zbus` 6.9.0 (RUSTSEC-2026-0724), as one message with a header field it did not know could cut `mulebox-slices` and the
  Linux tray icon off from D-Bus until they were restarted. Also tokio 1.55.0, libc 0.2.192 and rustix 1.1.7 (Dependabot, #23)

## 1.204.7 - 2026-12-27 - patch
- Roadmap: the dashboard's files sent compressed (M33.19), then the icon's lost connection (M31.12), then docs and pictures (M27.23)

## 1.204.6 - 2026-12-27 - patch
- Docs corrected: GitHub's time limit counts a paused machine's wait for an isolated runner too, only not for one in `jit` or `once` mode
- Roadmap: the pause drilled on the real node with a GitHub run waiting (M16.24)

## 1.204.5 - 2026-12-27 - patch
- Fixed: a paused machine still started a waiting GitHub run when one of its slots came free. Now nothing starts there until it is
  resumed, and the run says which machine is paused, by whom and how to resume it (M16.24)

## 1.204.4 - 2026-12-27 - patch
- Fixed: a click on "Pause all machines" showed nothing until the node had answered, and little after. Every actions menu now says what it
  is doing while it waits ("Pausing") and takes no second click; a message says what was done; and the Queue actions button reads "Paused"
  (or "1 of 2 paused") for as long as it is
- The dashboard tells every open page of a pause, resume or other steering at once, where it took up to 2 seconds more
- A paused machine with jobs still running says "Paused", where it said "Draining"; its tooltip says how many finish first

## 1.204.3 - 2026-12-27 - patch
- Roadmap: a paused machine still starts a waiting GitHub run when a slot comes free (M16.24)

## 1.204.2 - 2026-12-27 - patch
- Fixed: a job whose images were downloaded in line now says in its own log which source (Docker Hub or a mirror) served each one;
  only the download's log had it, which was thrown away (M16.17)
- Fixed: images that no mirror could serve because the network was down end the job as one that could not start (exit 5,
  `images.unreachable`), not as a failed check that the same files then gave back again
- `mulebox mirrors --help` says what each action does, and `add` that no address was tried yet; `remote.away_off` says to wait and
  run it again when at home; the network hint of a failure names `--again`; the guide says that `download: false` leaves out only the step
- Settings, Fresh data: a node's name is no longer cut and an age no longer runs into the words beside it
- Roadmap: tests and CI under five minutes is done (M34.12); fresh data and Docker mirrors as drilled on the real node

## 1.204.1 - 2026-12-27 - patch
- The full check takes about 1.5 minutes on a node, where it took 5 to 6: tests no longer force what they write to disk, copy a ready store
  instead of building one, and make light venvs. AGENTS.md has the rule: tests and CI always under 5 minutes, waiting apart (M34.12)
- Faster commands: a request to a node loads the coordinator's part alone (about 40% less to start), and the system folders that no root
  may be are looked up once
- CI: no job that passed is cancelled for its wait in line any more, as the limit is on the steps. The front end runs only when a push
  touches it, and the newest Python only on the Mac, where it also ran on the node
- Removed two helpers nothing used

## 1.204.0 - 2026-12-26 - minor
- Settings has a Fresh data category: what projects keep fresh on each node, by project, with each copy's age against the oldest
  the project allows, its last failure and when the node fetches next; Fetch now, and a switch that stops an entry on every node. The
  settings history keeps each switch, and retiring a project takes its switches away (M16.23)
- A run that fetches says every 30 s that it goes on, so it no longer looks stuck; the examples give Trivy `--timeout 1h`, as it
  gives up after 5 minutes by itself on a slow line
- Roadmap: docs, website and pictures before the next release (M27.23); the icon shows a lost connection (M31.12)

## 1.203.1 - 2026-12-26 - patch
- Fixed: a click in the icon's menu, or `mulebox dashboard open`, opened nothing ("Did not work"), or from 1.202.0 the page for away
  from home, when the node was slow to answer at home. The relay is asked first now, and when it refuses, home is tried again

## 1.203.0 - 2026-12-26 - minor
- `data:` in `.mulebox.yml`: what a scan or a test needs from the internet, such as a scanner's list of vulnerabilities, is fetched
  by the node between jobs, in no slot. Jobs and GitHub runs there read the copy with `mulebox data path <name>`; a fetch that
  fails or is cut off leaves the last copy in use, one too old is never handed out, and retiring the project ends it (M16.23)
- `mulebox data list` and `mulebox data fetch` on a node, `mulebox guide data`, contract schema 64, and `mulebox doctor` names a
  scanner that downloads its data inside a run

## 1.202.1 - 2026-12-26 - patch
- Roadmap: data a project keeps fresh, such as a security scanner's list, fetched by the node between jobs (M16.23)

## 1.202.0 - 2026-12-26 - minor
- The dashboard opens away from home, from the icon and with `mulebox dashboard open`: the dev machine serves the page to itself and
  the node's facts come through the relay as they change. The queue, live logs, machines and history of this machine's projects, and
  cancel for the jobs it sent (M27.22)
- The desktop's icon hears of changes through the relay too, where it asked every 5 s
- `mulebox relay plan|install --web-server other`: the relay behind Traefik, HAProxy or a panel. It installs the relay alone and prints what
  that server must pass on
- A device may hold 12 sessions from away (8 before), and the relay takes 16 connections of a device (8 before)
- Fixed: `mulebox history` from away counted jobs of projects the device may not read in its totals (counts alone, no names)
- Roadmap: what still asks again and again is to be pushed (M27.24)

## 1.201.2 - 2026-12-26 - patch
- Design note: the dashboard from away, served by the dev machine to itself (M27.22)
- Roadmap: docs, website and pictures after it (M27.23)

## 1.201.1 - 2026-12-26 - patch
- A job whose Playwright prints dots, its default in CI, shows how many tests are done of how many, also when the test server's
  log goes on in the same line. Before, its card showed no progress (M33.18)

## 1.201.0 - 2026-12-26 - minor
- Mac: the icon is "mulebox" with its logo in Login Items and in macOS's message, where it was `osascript` (M31.11). The logo is
  drawn in the Mac's own icon style: in colour, or grey for clear and tinted
- Mac: `mulebox tray status`, `tray on` and `doctor` say when the icon is switched off in Login Items; before, it came back
  with `tray on` and was gone again after the next login, with no word why
- Mac: an installed icon brings itself up to date after `uv tool install`; before, only `mulebox setup` did. An upgrade keeps the
  PATH it was installed with
- Roadmap: progress for Playwright's dots (M33.18)

## 1.200.3 - 2026-12-26 - patch
- docs/features.md names the downloads while a job waits in line (M16.22)

## 1.200.2 - 2026-12-26 - patch
- Mac with two displays: the icon's menu opens under the icon that was clicked. The first click after using the other
  display opened it hundreds of points away, as macOS placed it by where the icon was before (M31.9)
- Mac: an upgrade starts the icon again also when its own script did not change; its rows stayed the old version's

## 1.200.1 - 2026-12-26 - patch
- The dashboard always opens on the queue. It opened on the jobs tab used last in that browser, so on an old
  Failed tab the page looked empty with jobs running
- An update of the node restarts the icon on its own desktop also when that version has no released icon program;
  before, the icon went on with the earlier version's words
- Roadmap: jobs that download while they wait, seen on the real node (M16.22)

## 1.200.0 - 2026-12-26 - minor
- A job downloads while it waits in line and takes a slot when it is ready, so slots are for work (M16.22): two at a
  time, or as many as the node's new `downloads` setting says (Settings, `mulebox machine config --downloads`). A job
  with nothing to download passes those that still do. The line, `status` and `queue` say it, with how far it is
- Images of compose files and their builds are fetched so by themselves; a project names any other download in one
  line, `download:`. The bar icon says it too. The contract tells agents to add it, and a job that downloads 2 minutes in its slot says so
- What apt downloads, how much of how much, is on a job's card and in `status`, also from a build in its log.
  Before, a job that installed packages for 50 minutes showed no download
- After apt downloads of 2 minutes a job's log says what they took and names `mulebox guide downloads`, a new topic:
  how a project keeps them for the next run

## 1.199.0 - 2026-12-26 - minor
- The bar icon's menu says "Idle" when nothing runs or waits, and has a History with the last five results, passed and
  failed, on Mac and Linux (M31.10)
- Mac: a menu that opens far from its icon writes the distance to the icon's log, as the cause is not known (M31.9)

## 1.198.2 - 2026-12-26 - patch
- Roadmap: the Mac's bar icon listed as mulebox, not `osascript`, in macOS's message and Login Items (M31.11)

## 1.198.1 - 2026-12-25 - patch
- Roadmap: the Mac menu that sometimes opens far from its icon (M31.9), and an idle menu that says only idle, with
  a short history of the last results (M31.10)

## 1.198.0 - 2026-12-25 - minor
- The bar icon's menu lists the waiting jobs, each with when it should start, under its "3 waiting" row; a click
  opens a job's page. `mulebox status --bar` has them as `waiting`
- Every running job in it says a time, with the share of its tests in front where it reports them ("44%, about
  2m left"); before, some said a count alone and others minutes
- "Turn the icon off" in the menu, under More, in the words of `mulebox tray off`
- Mac: the menu's three buttons no longer vanish after rows above them went; brighter colours of its own for a
  dark and a light menu
- Website: pages for the desktop icon. Roadmap: the dashboard from away (M27.22)

## 1.197.0 - 2026-12-25 - minor
- `mulebox tray on` and `off`: the bar's icon as a switch. `on` installs it the first time, `off` stops
  its program and keeps it off after a login; `install`, `hide` and `show` go on working

## 1.196.5 - 2026-12-25 - patch
- Docs brought up to date: new pictures of every Settings page and of the icon's plain menu and states,
  one of Settings, Bar icon, and the icon in the features and the dashboard guide. Old there: the logo
  picked per browser, and 2FA codes as part of remote access only

## 1.196.4 - 2026-12-25 - patch
- Roadmap: 1.196.3 is released; the icon on the node's own desktop is done (M31.7), and what a real
  agent session did with the reminder to read the contract is noted (M34.11)

## 1.196.3 - 2026-12-25 - patch
- The test of the Mac menu's buttons presses them in a way that works on GitHub's Mac too

## 1.196.2 - 2026-12-25 - patch
- mulebox's panel opens on GNOME 50 too (Ubuntu 26.04), where a call it used is gone

## 1.196.1 - 2026-12-25 - patch
- The test suite no longer reaches the GNOME settings of the machine it runs on: a test had added the panel to the owner's list of extensions, and would have taken it out again

## 1.196.0 - 2026-12-25 - minor
- The icon opens mulebox's own panel on GNOME: jobs in columns with their rings, and three small buttons (dashboard, cancel, more) in one row, light and dark. It is a small GNOME extension that `mulebox tray install` puts in place, shown after logging out and in once; wherever it does not run the plain menu is back by itself (M31.8)
- The Mac's menu has the same columns and buttons

## 1.195.0 - 2026-12-25 - minor
- While a node is being upgraded the desktop's icon shows it: the logo with an arrow up, filling from below as the upgrade goes on, on Linux and macOS; its row and tooltip name the node and the version (M31.8)
- Every row that can be clicked has its picture: open the dashboard, cancel, pause, resume, hide

## 1.194.0 - 2026-12-25 - minor
- The icon's menu has its pictures, the same on Linux and macOS: an open ring for a job's estimate, a filled pie for its own count of tests, a clock for what waits, a green check and a red cross for results; one moves on in place while the menu is open (M31.8)
- On GNOME the menu's rows no longer end up in the wrong order after a job starts or ends

## 1.193.1 - 2026-12-25 - patch
- `mulebox setup` always restarts a node's icon, so the new version runs also where its program was already in place

## 1.193.0 - 2026-12-25 - minor
- The icon's menu is short: what needs you, the running jobs with the time left or the job's own count, how many wait, and Open the dashboard, Cancel a job and More; its rows keep their place while it is open, so a click never reaches another job (M31.8)
- The icon is the logo picked in Settings, faint when idle, solid when jobs run; a small number of the running jobs can stand beside it, off until switched on in Settings or with `mulebox tray count on`
- Settings, Bar icon: where each machine's icon stands, with the command or the words for an agent, and switches for the node's own (M31.6)
- The logo is one for every browser and icon, kept on the node; categories with nothing to save show no Save button and say "Saved"
- On Ubuntu a failure no longer counts as seen before the menu was opened
- Store schema 55 (two added columns)

## 1.192.0 - 2026-12-25 - minor
- What mulebox costs an agent goes down: the skill is 7 KB in place of 44, `mulebox contract` 7 KB in place of 33, and the rest is read by topic with `mulebox guide <topic>` when it comes up (M34.11)
- A project whose rules say to run `mulebox contract` needs no skill loaded; the lines for its AGENTS.md are in docs/agents.md
- An agent's session is told by its job commands when it never read the rules, when they changed since (`mulebox contract --new`), and when this mulebox is older than the node's
- One way to run a check: attached, in the background, asked nothing until it ends; the last lines say all of it
- `queue` and `status` on a pipe leave out finished jobs, stages and the dashboard's address (`--full` has them); `--json` is as before
- Contract 62

## 1.191.0 - 2026-12-25 - minor
- The icon works on a node's own desktop: `mulebox tray install` there, with no client.toml and no ssh to itself (M31.7)
- On another node it reads the queue with that node's key and pauses nothing; `mulebox setup` brings a node's icon along
- `mulebox setup` puts the icon in the bar of a Linux node with a desktop by itself, and says how to take it away; one its owner removed stays away
- Agents know how to install the icon (contract 61)
- The docs say which desktop gets what, and the README names the icon

## 1.190.0 - 2026-12-25 - minor
- The icon on Linux can notify you when a job of yours fails or an agent asks you something: `mulebox tray notify on`, off by default, once each, and a click opens the job's page (M31.5)
- Not on a Mac yet: macOS does not let the icon's script send notifications you can click

## 1.189.1 - 2026-12-25 - patch
- Signing a release says when Sigstore cannot be reached, in place of "no attestation", and tries again when GitHub drops a request
- The signature is put on the release before the manifest, so a drop between the two leaves nothing half signed

## 1.189.0 - 2026-12-25 - minor
- When branches wait with the same job, the node counts it and tells who sends one; nothing is joined or moved (M34.9, step 1)
- `mulebox join status`: how often that happens, how often both branches passed, and how often they changed no file in common
- Store schema 54 (two added tables), contract 60

## 1.188.0 - 2026-12-25 - minor
- `mulebox check related` counts the change from the branch's last full check, passed or failed, not from where the branch began: a lockfile or migration changed early no longer sends every later related run to the full job (M34.10)
- A full check that failed on its tests names the related job to run after the fix; the skill says fix, related, then the full check once
- The dev machine keeps the paths and git ids of the last three full checks per branch, never content, in `~/.mulebox/full-runs`
- Contract 59

## 1.187.2 - 2026-12-25 - patch
- The tray icon leaves nothing running when it asks again or stops: a program its feed was just starting could miss the signal to stop, seen as a failed test on GitHub's Mac (M31.3)
- Two of the tray's tests no longer depend on how fast a shell starts

## 1.187.1 - 2026-12-25 - patch
- One test for several branches (M34.9): the design, and a replay of four weeks of real jobs that shows it saves little unless done strictly; in steps, a count and a hint first
- New open item: why agents run the full check where the related tests would do (M34.10)
- New open items for the desktop's icon: in Settings (M31.6) and on the node's own desktop (M31.7)
- What was seen on the real node noted in M16.17, M16.19, M27.10 and M32.5

## 1.187.0 - 2026-12-25 - minor
- mulebox in the desktop's bar, off until you ask for it: `mulebox tray install` puts an icon in the macOS menu bar or a Linux tray that shows idle, running, needs you or unreachable; a click shows what runs, waits and ended, with hide, show and start at login (M31.3, M31.4)
- `mulebox status --bar`, with `--follow`, `--menu` and `--waybar`: the queue's state as JSON for any bar, and a Waybar module in the docs (M31.2)
- `mulebox dashboard open --job` and `--latest-failure`
- Releases carry one more program, `mulebox-tray` for Linux
- The owner's next task written down: the same test on several branches run once (M34.9)

## 1.186.0 - 2026-12-25 - minor
- A waiting job's start estimate plays the branch's folder, which holds one job at a time, and jobs past their usual length: half the error for jobs behind another on their branch (148 s to 75 s, median, over 4 days of real history)
- The page and the CLI no longer say "now" for a slot that is not free yet: they name the job waited for
- The estimate no longer slows down with thousands of waiting jobs, and which job a node takes is unchanged

## 1.185.1 - 2026-12-25 - patch
- Two tests that failed now and then: the job slices' socket tests take turns (one sets the process's umask for a moment, which failed CI on ARM Linux), and a Settings history test no longer breaks after 23:00

## 1.185.0 - 2026-12-24 - minor
- A CI step skipped because the node said its files had passed now says so on real workflows: the runner's own diary shows which part of the condition was false (M34.8)
- Only the asking step's id leaves the worker, never a value; what cannot be proven stays a plain "Skipped"
- Store schema 53 (one added column)

## 1.184.6 - 2026-12-24 - patch
- Remote access page: every line of the audit log in plain words, with room for who did it; a test fails when the gateway gains an event without words
- A CI job's Time panel keeps long step names inside its box

## 1.184.5 - 2026-12-24 - patch
- Remote access: a session stays alive only by what the other side sends, never by what was written to the relay's buffers (M27.7)
- A revoke or away mode off stops a running request at once, also while a write waits, and nothing new starts for a device already revoked
- A paused reader (a pager on a live log) keeps its session; a refusal that came during an upload is told instead of a plain write failure

## 1.184.4 - 2026-12-24 - patch
- Smart CI after an upgrade: the note that a container was not answered yet is one every older worker wipes, so a rollback in between cannot let a job ask as the gate; nothing is removed between granting a slot and answering, so an answer cannot get stuck there
- Time saved in Statistics (M34.6) done: over a week of real use seen on the deployed dashboard

## 1.184.3 - 2026-12-24 - patch
- Design and mockups for mulebox in the desktop's bar, on macOS and Linux, and the owner's picks (M31.1)

## 1.184.2 - 2026-12-24 - patch
- Smart CI gets its answer for a run that waited through an upgrade: the new worker took its container over and never told it that it may ask, so the whole suite ran again (17 runs since 2026-12-20)
- The node keeps, out of the job's reach, which container was not answered yet: a job already let in still cannot ask in another's name

## 1.184.1 - 2026-12-24 - patch
- `mulebox setup` on a node that has only 2FA names the gateway's real version, not "before", and no longer speaks of a service that is not there
- Two-factor codes without a relay (M35.3) done: run with the released commands, both ways, on a throwaway node

## 1.184.0 - 2026-12-24 - minor
- A dashboard sign-in ends after 7 days unused and after 30 days at most, in place of a fixed 24 hours, and an upgrade or restart no longer signs every browser out (the owner's pick, after Astra's and Fable's opinions)
- Kept as hashes in a private file bound to the password: signing out, "Sign out everywhere" and a changed or removed password still end them at once, one changed while the dashboard is down too

## 1.183.2 - 2026-12-24 - patch
- The Machines box no longer lists what a machine offers beside a button that opened the same list: one button, "What it offers, 23 labels", with one machine or two (the owner's ask)

## 1.183.1 - 2026-12-24 - patch
- The sign-in page shows the mulebox logo beside the name, the one chosen in Settings in that browser, in that browser's theme
- The browser tab shows the chosen logo too, on the sign-in page and after a reload of the dashboard: the script that sets it still looked for the old default logo, so every choice but the default was lost on a reload
- The default logo's tab icon carries the release in its address like the others, so a browser never keeps an old one

## 1.183.0 - 2026-12-24 - minor
- Two-factor codes with no relay (M35.3): `mulebox 2fa setup` on the dev machine turns them on with one sudo step on the node and shows the QR code in the terminal; `mulebox 2fa status` says whether they are on (contract 58)
- Or on the dashboard: `mulebox 2fa setup --on-page` gives a one-time key, and Settings has a 2FA category that takes it, shows the QR code and asks the first code. Without the key it shows nothing, so neither a passer-by nor a job can turn 2FA on
- The Password page leads there while 2FA is off, and back once it is on
- The gateway upgrades on a node that has 2FA and no remote access: its missing service is no longer a failure

## 1.182.4 - 2026-12-24 - patch
- Design and mockups for two-factor codes without a relay, seen in Settings, and the owner's pick (M35.3); M35.2 done

## 1.182.3 - 2026-12-24 - patch
- Names of private projects taken out of the history, the owner's decision: `main` from 1.24.0 on has new commits, and 104 release tags moved and signed again (docs/releasing.md)

## 1.182.2 - 2026-12-24 - patch
- The Machines page says what each machine offers in one short line, and opens the labels under the machine when pressed: a machine's row was as tall as its 20 labels
- The dashboard's password page says where the code comes from: the app on the owner's phone, the same entry as for remote access, and how to turn 2FA on where the node has none

## 1.182.1 - 2026-12-24 - patch
- Every picture in the docs, the README and the website retaken from the new dashboard, with eight new ones: the password, an agent's ask for one, light jobs, Docker mirrors, where jobs go, remote access, start times and what a machine offers (M35.2)
- The guides, the README and the website's tour say what mulebox does now: the notices panel in place of the old line, Settings in place of the Order and Agents windows, start estimates on the dashboard, measured containers and builds
- Checked against the code by Astra: the guides and the skill now say that a node may run several boosts at once and that nodes in other places keep the relay on; the commands page lists 13 commands it left out
- The screenshot tool saves its pictures at a third of the size (5 MB in all, from 13), with no difference to see
- Names of real projects replaced with made-up ones in tests, stand-in data, mockups and the roadmap

## 1.182.0 - 2026-12-24 - minor
- The dashboard's password in Settings (M35.1): set, change and remove it, or sign every other browser out, applied at once with no restart. The first one takes the owner's 2FA code, the rest the current password or a code
- `mulebox dashboard password` applies to a running dashboard at once, and has `--remove`; files that cannot be read close an open page instead of leaving it open
- An agent asks for one with `mulebox dashboard password --ask`: a notice opens the form, the owner types it, the agent only hears what was done (contract 57)
- The sign-in page says how to get back in when the password is forgotten

## 1.181.4 - 2026-12-24 - patch
- Mockups for the dashboard's password in Settings and the owner's pick (M35.1); the docs and pictures update after it added to the roadmap (M35.2)
- In two commits: the first left out the version, this entry and the pick

## 1.181.3 - 2026-12-24 - patch
- Roadmap: plain `docker run` seen fully measured on a real GitHub run (M16.21 done)

## 1.181.2 - 2026-12-24 - patch
- A plain `docker run` of an image Compose built counts for its job: the project label it inherits no longer passes it off as a stack counted elsewhere (M16.21)
- GitHub runs are looked at every half second for Docker work, like other jobs: at a second a `docker run -d` could be missed, and its figures said to be whole

## 1.181.1 - 2026-12-24 - patch
- Roadmap: the Machines box seen on the deployed dashboard (M33.17)

## 1.181.0 - 2026-12-24 - minor
- The dashboard's Machines box keeps its size however many machines there are (M33.17): full rows for one and two, three short lines each from three on, with every reading and button kept, scrolling inside the box
- What a machine offers is said under plain headings in place of a wall of labels; the labels as typed open in a panel, with a button to copy them
- The README's and docs' pictures of the top row retaken

## 1.180.3 - 2026-12-24 - patch
- Mockups for a Machines box that keeps its size with several nodes (M33.17): three options, Fable's pick marked

## 1.180.2 - 2026-12-24 - patch
- Roadmap: builds and `docker run` measured on the real node; M16.20 done

## 1.180.1 - 2026-12-24 - patch
- Builds that Docker Compose starts are measured: it names Docker's default context to its build helper, which 1.179.0 took for another Docker, so a real project's builds were still said as not measured. A `docker run` that is a job's very first command is measured too. Both found on the real node

## 1.180.0 - 2026-12-24 - minor
- What a job's or GitHub run's plain `docker run` containers use counts for it (M16.21), from their start to their end, also detached ones: found by appearing beside the command that started them with the image it named. Such a job is fully measured, so it can be judged light or sized rightly. What still cannot be told is said as before

## 1.179.1 - 2026-12-24 - patch
- Roadmap: a build of known work measured on the real node (M16.20)

## 1.179.0 - 2026-12-24 - minor
- What Docker's builds use counts for the job or GitHub run that has one running (M16.20): their steps' cores and memory and Docker's own unpacking, read from Docker's control groups. Such a job is fully measured, so it can be judged light or sized rightly, and one that only waits for its build no longer looks idle. While two jobs build at once each counts both, never too little. A plain `docker run` and a build sent to another Docker are still said as not measured

## 1.178.1 - 2026-12-24 - patch
- Roadmap: what the real node showed of light jobs found by mulebox itself (M16.19)

## 1.178.0 - 2026-12-24 - minor
- mulebox finds the light jobs itself (M16.19, the owner's decision): the light place is on for every node that can have it, and any job or GitHub run whose last 5 passed runs each averaged under one core runs there, with nothing to name or turn on
- `mulebox light slot|auto <job>` and `on|off <node>` make exceptions, in place of `add` and `remove` (contract 56, the skill); Settings' Light jobs shows what each job's runs say, with a switch for a job that must always take a slot

## 1.177.1 - 2026-12-24 - patch
- Fixed: a node's light place read as free while a job that had left it for a slot still ran, though nothing starts there until that job ends; it now reads as busy, and a light job that waits names it
- Fixed a dashboard test that failed on a busy machine: it took the event stream's first read for all of it
- M16.18 done: the light place run on the real node, each case as decided

## 1.177.0 - 2026-12-24 - minor
- Light jobs (M16.18): a job or GitHub run the owner names, whose last 5 passed runs each averaged under one core, runs in a light place beside a node's slots, so it no longer holds one while heavy jobs wait. Off until turned on per node; a named job that is not light takes a slot and says why; one that turns heavy goes on and counts as a slot
- `mulebox light` (`on`, `off`, `add`, `remove`, `--json`; contract 55, the skill) and a Light jobs category in the dashboard's Settings, which also lists the jobs that would fit
- Dashboard, the owner's picks: a "Beside the slots" shelf under a machine's cards for the quick and the light job, and its slots and places as one set of icon boxes
- A GitHub run of a declared size counts the memory of kept failed jobs, as an agent job does

## 1.176.0 - 2026-12-24 - minor
- A job or GitHub run for which Docker builds images, or starts a container nothing ties to it, says so: its cores and memory leave that work out, so a build on every core read as a job that sleeps. The card says "Not fully measured", "0.2 or more" and what was seen; the job's page, `mulebox status` and `mulebox usage` say it too. The first part of M16.18, as only a wholly measured job can be judged light
- Roadmap: M16.18's rule after the node's real history (the owner, 2026-12-24): light by the average of a run, not its busiest 10 s, and GitHub runs the owner names count too

## 1.175.12 - 2026-12-23 - patch
- Fixed: `mulebox check related` crashed before sending a job (`run_job() got an unexpected keyword argument 'on'`) whenever a file had changed, since 1.169.0 (#22). It passes the picked node on as `check` does; its test now holds the call against the real function

## 1.175.11 - 2026-12-23 - patch
- The website's workflow uses actions/upload-pages-artifact 5.0.1 (#20)

## 1.175.10 - 2026-12-23 - patch
- Rust dependencies: aws-lc-rs 1.20.0, rustls 0.23.49, tokio 1.54.2, zbus 6.7.0 and rcgen 0.14.12 (#21). rustls now offers a classical key share beside a hybrid one by default; mulebox's own connections still allow X25519MLKEM768 alone

## 1.175.9 - 2026-12-23 - patch
- GitHub refuses a force push to `main` and its deletion, for everyone (the owner's decision); docs/releasing.md says how to pause that for a history rewrite

## 1.175.8 - 2026-12-23 - patch
- Fixed a test that failed on a busy Mac in CI (a kept file's pack after a lost link): packing could start and end within one step of the worker's loop, unseen by the test. It now waits for the test; nothing in mulebox changed

## 1.175.7 - 2026-12-23 - patch
- README rewritten for a visitor who does not know mulebox yet, after Astra's design: a banner of the site's mule in light and dark (site/hero.js), the problem first, four reasons, a new dashboard picture, then the quick start
- For contributors: a contributing guide, a security policy, issue forms and a pull request template. An outside pull request leaves VERSION and PROJECT_LOG.md to whoever merges it
- PyPI: keywords, the new description, and links to the website, from the next release on
- The dashboard's queue pictures retaken, as they were of 1.110.1

## 1.175.6 - 2026-12-23 - patch
- Roadmap: M27.11 done, its drill passed through the real relay (docs/phases-done.md)

## 1.175.5 - 2026-12-23 - patch
- Roadmap: M33.17, the Machines box keeps its size with several nodes (the owner's ask)

## 1.175.4 - 2026-12-23 - patch
- Fixed: a request over 256 KB sent through the relay arrived empty, so a file taken back (`--take`) from a node in another place never came home: the gateway passed the whole line on as one frame. Found by M27.11's drill
- A project not allowed on a node in another place is said with a code and fix of its own (`node.project_not_allowed`), not a dev machine's; the notice that such a node is on an older mulebox names `mulebox remote add-node`
- The skill, from a fresh agent's trial: where to see what a node offers, when to use `--on` rather than `--prefer`, and that both work with `mulebox run`

## 1.175.3 - 2026-12-23 - patch
- Fixed: a node in another place got no answer to any claim, and a job given to it ended interrupted, once a branch of any project had been deleted (`storage_gone` is per project, not a list of rows). Found by M27.11's drill on the real relay

## 1.175.2 - 2026-12-23 - patch
- The Remote access page names the relay without `:443`, which broke in two lines in its box (seen on the deployed dashboard)

## 1.175.1 - 2026-12-23 - patch
- The history from 1.85.1 on rewritten, as two docs held a node's real name (the owner's decision): the same files but for that name; 63 release tags moved and signed again (docs/releasing.md says what it means for a clone and for build records)

## 1.175.0 - 2026-12-23 - minor
- The skill and contract 54 (M27.11, step 5): which node a job runs on. An agent reads `mulebox nodes for <job>`, picks a node for its own job only with a reason its user reads, suggests an order when the order costs time again and again, and never sets or answers one
- `mulebox machine config --priority` is gone, with its line and `machine list`'s column: `mulebox nodes order` says which node jobs go to first, and the old flag names it. `priority` in a node.toml from before is still read as the order until one is set, so nothing changes at home
- docs: install.md, agents.md, commands.md, features.md, dashboard.md, design.md

## 1.174.0 - 2026-12-23 - minor
- The Remote access page draws the route as a lines board (M27.11, step 5; the owner's pick, route-map.html A): a row and a line into the relay for each dev machine away and each node in another place, under the switch that lets it in, home a closed box. Beads move only while bytes do; with reduced motion a thicker line and an arrow
- `GET /api/remote` has the nodes in other places, their switch and what each is on: a snapshot going to one is counted (coordinator/transfers.py), its log by the file kept at home (dashboard/remote_nodes.py)
- From the page: nodes in other places let in no more (no code), one revoked, its projects changed; the Settings history says when they were let in. The header's mark also says trouble with the relay while only those nodes are let in

## 1.173.0 - 2026-12-23 - minor
- An agent may suggest a change to the order of nodes (M27.11, step 5; coordinator/order_asks.py): `mulebox nodes suggest linux home-1 1m office-1 --why "..."`, one waiting suggestion per system, its answer read with `mulebox nodes order`
- The owner answers under To answer in the notices, at the top of Where jobs go, or with `mulebox nodes approve|decline linux`; the order now and as suggested side by side. Where the Agents setting lets agents, it applies at once, never one that sends more source away from home: that asks the code in place
- An answer is only for the suggestion that was seen, for the order it was made from; one declined is not taken again for a week. A dev machine's key may suggest, never answer; the settings history says whose idea a change was

## 1.172.0 - 2026-12-23 - minor
- A job on the dashboard says where it goes and why (M27.11, step 5; web/src/lib/where.ts): why its node took it, or who chose the node, in one line on its card, its waiting row and its page
- An agent's pick that waits for the owner is under To answer in the notices, one for a sharded job, with Approve and Decline: `POST /api/jobs/{id}/node` (dashboard/pick_answer.py)
- `node_pick` takes `at`: an answer is only for the pick that was seen, never for one made since
- The shared waiting list no longer says the first free machine takes a job, as the order of nodes decides; phases-done.md: an example name in place of a node's own

## 1.171.1 - 2026-12-23 - patch
- phases.md: an example name in place of a node's own

## 1.171.0 - 2026-12-23 - minor
- "Where jobs go" in the dashboard's Settings, under Nodes (M27.11, step 5, first page; web/src/features/placement/): the order of nodes per system with the wait between two, moved by hand or keyboard, a far node's projects, and what agents may pick; one sentence with a single node
- A change that sends more source away from home asks the 2FA code in place, naming the projects it moves and their jobs of the last 7 days; `GET|POST /api/placement` (dashboard/placement_api.py), and a `base` on the `placement` request, so a change made meanwhile is never overwritten
- A node's Priority leaves the dashboard, as the order takes its place; `mulebox machine config --priority` still counts until an order is set
- ui/useReorder.ts: the moving of a row by handle or keyboard, shared by Docker mirrors and the order of nodes

## 1.170.1 - 2026-12-22 - patch
- A store opened by 1.168.2 or 1.169.0 keeps working: two tables whose shape changed since are brought up to date at the start (coordinator/migrate.py, `old_shapes`); without it no job started
- The start estimate leaves a job to each node as a claim does, by its place in the order, also with a node in another place first; the line on why a job went where it did gives the real reason a picked node missed it
- A node in another place whose wait for home is over no longer waits again a minute later; `mulebox nodes for` counts a worker too old for a job, and says a node in dev mode takes it only with `--on`

## 1.170.0 - 2026-12-22 - minor
- `mulebox nodes`, every node, and `mulebox nodes for <job>`, each measured against a job: can it run there and why not, about when, is the branch's folder there, what it usually takes there, and which one the order gives it (M27.11, step 4, last part; coordinator/node_measure.py)
- The start estimate follows the order of nodes and names the node (estimate_where.py), and `status` says why a job went where it did (job_places.py); a waiting job no longer names a node its project may not use as one to wait for

## 1.169.1 - 2026-12-22 - patch
- A review of picked nodes, fixed with tests: an order saved by 1.168.0 is read again (it stopped every claim); a job's 5 minutes for its preferred node count once, however busy the others are; a home node the owner paused is not waited for; a pick that waits takes the place of the one before, its pin too
- Only the owner answers a pick (`node.pick_owner`), through their own login and for a whole group at once; letting agents pick more takes the 2FA code from a dev machine's key

## 1.169.0 - 2026-12-22 - minor
- A node picked for one job, with who and why (M27.11, step 4, second part): `--prefer <node>` goes there first and by the order when it cannot start within 5 minutes, `--why` with it or `--on`, `mulebox nodes pick` for a job that waits (coordinator/node_pick.py, picks.py; `pick` in `status`)
- What an agent may pick is the owner's: `mulebox nodes agents allow|ask|never`, `--never-pick`, `mulebox nodes approve|decline <job>`; an agent must say why (`node.why_needed`, `node.pick_refused`), and a looser rule takes the 2FA code once a node is in another place

## 1.168.2 - 2026-12-22 - patch
- A review of the order of nodes, fixed with tests: a node in another place counts its own wait (`far_waits`), so its look at a job no longer ends the rules between home nodes, nor takes a job home could start now; a home node paired again elsewhere loses its place in the order; a home node silent for a moment or draining no longer sends every waiting job away at once
- `mulebox nodes order`: a wait left out stays as it is; an order changed while the code was checked says so (`placement.changed`)

## 1.168.1 - 2026-12-22 - patch
- A changed order of nodes reads as a sentence in the dashboard's settings history, with who changed it (web/src/lib/asksText.ts)

## 1.168.0 - 2026-12-22 - minor
- Where jobs go (M27.11, step 4, first part): one order of nodes per system with a wait between two (coordinator/placement.py, `mulebox nodes order`), made from the nodes' priorities until the owner sets one; a change that sends more source away from home takes the 2FA code (`placement.code_needed`)
- A node in another place takes a job a home node could run only when home cannot start it within 5 minutes by the start estimate, and one no home node can run at once (node_choice.py); the estimate plays jobs at home, and never on a node their project may not use

## 1.167.0 - 2026-12-22 - minor
- `mulebox remote add-node <ssh name>` (M27.11, step 3, last part): one command adds a node in another place, its key made there, signed after one 2FA code for the projects named, its certificate and the relay's address sent over ssh, mulebox installed with `relay = true`; run again it upgrades the node with no code (client/far_node.py)
- `mulebox remote list` shows nodes in other places; install.sh takes `MULEBOX_RELAY` and `MULEBOX_NODE_NAME`

## 1.166.0 - 2026-12-22 - minor
- A node in another place renews its certificate by itself (M27.11, step 3, second part): the gateway answers `renew` with a new one for the same key when 30 days or fewer are left (renewal.rs), asked once a day beside the worker's loop (worker/cert_keeper.py); its trust ends only after 30 days unused
- common/private_file.py: the writing of a file only its owner reads, shared by a dev machine's pairing and a node's

## 1.165.0 - 2026-12-22 - minor
- A worker can reach its coordinator through the relay (M27.11, step 3, first part; no command sets one up yet): `relay = true` in node.toml, worker/relay_link.py; it asks for work every 5 s and downloads a job's snapshot beside its loop, so heartbeats go on over a slow line
- tests/coordinator/test_far_node_e2e.py: a node in another place through the real link, relay and gateway, from pairing to being revoked

## 1.164.1 - 2026-12-22 - patch
- phases.md, design-system.md: the route picture with every machine on it (design-system/m27/route-map.html), a lines board picked, with beads as the fifth thing that moves by itself; M35, the dashboard's password from Settings, on the roadmap after M27.11

## 1.164.0 - 2026-12-22 - minor
- `mulebox remote nodes on|off|status` (M27.11, step 2; nothing can be paired yet): lets in the owner's nodes in other places until switched off, the gateway's lock with a 2FA code and the relay together (client/far_switch.py)
- mulebox-relay: a `nodes` mark keeps away mode's end from stopping it; the sudo rule also allows `systemctl enable|disable` of its service, so it starts with the VPS while the switch is on (`relay install` again on the VPS)
- `mulebox away off` leaves the relay running while nodes in other places are let in; `mulebox relay off` on the VPS stops it for all, at boot too; `relay status` has `at_boot`

## 1.163.1 - 2026-12-22 - patch
- design.md, phases.md (M27.11): one order of nodes per system, kept by the coordinator in place of a node's priority, with its page's mockups (design-system/m27/placement.html) and the owner's picks

## 1.163.0 - 2026-12-22 - minor
- nodes in other places (M27.11, step 1): the gateway and the coordinator know a node in another place as a role of its own, with its own certificate, its own switch (a 2FA code turns it on) and the projects the owner picked; it is given only their jobs, acts only on jobs it claimed, never takes a home node's name, and its passes are no proof for smart CI. Nothing pairs one yet
- what such a node says of itself never holds back or misleads the home nodes: its slots, jobs, tools and test counts are kept apart (found in a review before it shipped); any node's claim naming over 4096 slots is refused
- remote.nodes_off and remote.node_name, with their fixes
- the gateway takes a key's pairing in force before a revoked one of the same key

## 1.162.12 - 2026-12-22 - patch
- design.md, phases.md (M27.11): the rule for which node runs a job is a default; an agent sees every node measured against its job and may choose one for its own jobs, its reason kept (the owner's decision)

## 1.162.11 - 2026-12-22 - patch
- design.md: Nodes in other places (M27.11), the design note with the owner's four choices, after asking Fable and Astra when a job should go to a node that is not at home
- phases.md: M27.11 started, its steps

## 1.162.10 - 2026-12-22 - patch
- a claim costs 20 ms in place of 2.4 s on a real node with 8,666 jobs and 144 retired projects: a query of 1.137.0 read the whole job history once for every project ever retired, twice a second, so the worker held most of a core and read 2.7 GB a claim, with the store's write lock held; only cleanups that wait are looked at now (retire_cleanup.py)
- each branch's last job (branch_lists.py), a project's names in another case and the orders a node has yet to take are read from indexes of their own; tests hold a claim's cost level as the history grows (test_claim_cost.py)
- troubleshooting.md: a worker that keeps a core busy

## 1.162.9 - 2026-12-22 - patch
- phases.md: M16.18, a light place beside the slots for jobs that hold one and use almost no cores, after M27.11; asked of Fable and Astra
- design-system/m16/light-place.html: its mockups, all of Fable's picks chosen by the owner, with the slots drawn as chips beside the rabbit and the feather

## 1.162.8 - 2026-12-22 - patch
- a job's cores, memory and activity count the containers its own command starts (`docker compose up` or `docker run` in a script): a real load test read 0.1 cores and 40 MB while its nine containers used 2 cores and up to 3.9 GB; found by the project folder they came from, as one job at a time runs there (worker/own_containers.py), on a Mac node too; the dashboard's "used by jobs" memory counts them as well
- they are outside a slice, so such a job's boost now says `partial` with their number; a slotted job's containers outside its slice add their memory, not only their CPU
- docs: design.md, agents.md, troubleshooting.md; still not counted: a job's own `docker build`, and a `docker run` that mounts nothing of the folder

## 1.162.7 - 2026-12-22 - patch
- phases.md: M27.11 no longer waits for hardware: a systemd container cut off from the LAN stands in for the second node, tried on the dev machine; its done-when written; M27.2 can use it too

## 1.162.6 - 2026-12-22 - patch
- phases.md: M27.11 waits until the owner has a second node

## 1.162.5 - 2026-12-22 - patch
- M33.5, M33.9, M33.10, M33.13 and M33.15 done: each seen on the real dashboard in Edge with drill jobs, moved to phases-done.md
- phases.md: what a real power cut (M23.12), a Storage question (M33.6) and a network fault (M33.16) showed

## 1.162.4 - 2026-12-22 - patch
- a running card's Output row froze at an old line ("guard 11 checked, 29s ago" for a job printing every second) when the job used little CPU: the stream sent a new queue only when the stage, CPU, download or progress moved; the last line and when it came now count too (common/view_marks.py `output_mark`), at most once per worker report and only while the card has the row; found in M33.9's check on the real dashboard
- the last line and a stage's failing line are kept without terminal codes, which vitest's colours left on the card as `[33m[2m`; one module takes them out for the summary, the test counts and the worker (common/ansi.py)
- troubleshooting.md: both; phases.md: M33.9, what its check found

## 1.162.3 - 2026-12-22 - patch
- phases.md: M31's heading and introduction are back, removed by mistake in 1.99.1, which left its tasks under M33

## 1.162.2 - 2026-12-21 - patch
- docs: features.md and how-it-works.md say that jobs from away are walled, compose builds included

## 1.162.1 - 2026-12-21 - patch
- M27.8 done: a Laravel-style compose project with its own Dockerfile (apt, composer) and a database passed from away through the real relay, built in its walled builder; its RUN lines reached the internet through the proxy and were refused the router and the node; nothing of the builder left after; moved to phases-done.md

## 1.162.0 - 2026-12-21 - minor
- M27.8 stage 3: a compose service with `build:`, sent from away, is built in a builder of the job's own on its walled network (BuildKit rootless, pinned by digest), its RUN lines out only through the egress proxy, never in the node's engine (worker/walled_build.py, builder_options.py)
- the builder's sandbox: mulebox's own seccomp profile in place of Docker's (builder_seccomp.json), `systempaths=unconfined`, every capability dropped but SETUID and SETGID, and on a kernel that restricts user namespaces the AppArmor rule `mulebox-builder` (common/apparmor_rule.py), installed by `mulebox remote setup`'s script or the line `mulebox setup` prints (client/builder_rule.py)
- a build's context is a tar the worker makes without following links (build_context.py); the image back is checked before `docker load`: one image, named only with mulebox's tag, every blob matching its digest (build_archive.py)
- a worker offers `walled-build` only after its probe built a RUN line in the real builder (builder_probe.py); `mulebox doctor` says whether each node builds walled; `remote.compose_build` now means the node cannot yet
- walled networks keep nothing of a project's own `enable_ipv6`, `ipam` or `driver_opts`, as an IPv6 network would put an address of the node on its bridge (Astra's review)
- contract schema 53, the skill; docs: install.md, Builds from away; away.md; troubleshooting.md; design.md, Compose from away, stage 3; errors.md

## 1.161.5 - 2026-12-21 - patch
- M27.20 done: the node upgraded itself from away through the real relay twice (1.161.0 to 1.161.2, 1.161.3 to 1.161.4), an older version refused before any code and the unsigned 1.161.4 refused before anything was installed; a failed trial stays with the installer's tests (the owner's decision); moved to phases-done.md, `--repair` to the parking lot
- the device's `follow` of an upgrade gives its node's usual upgrade time, so the command no longer says "no usual time yet" on a node with many upgrades (coordinator/upgrade_release.py)
- docs: install.md, Upgrading the node from away (how it works and each error); away.md; features.md; dashboard.md, Remote access (the header's relay icon in each state, the relay mark on cards); design.md, what the drills showed; interfaces-m1.md

## 1.161.4 - 2026-12-21 - patch
- the header's remote-access mark draws the relay's own icon, as job cards sent through it do, so each state looks different: crossed out (`route-off`) while away mode is off, grey `route` while connecting, `route` in ink once connected, the amber plug when unreachable (the owner's pick, after the globe looked the same off and connecting); RouteMark.tsx, design-system.md, phases.md
- a fetch's end waits for its last count to reach the node on a time of its own (client/node_count.py `LAST_S`), not the polling interval, which a test shortens: the gate failed once on a busy node when the last count came after that shortened wait

## 1.161.3 - 2026-12-21 - patch
- an upgrade asked from away is marked as sent through the relay, and its card keeps "Upgrade" with the relay's icon beside it, "Asked from <device> through the relay" as its name (the owner's ask, seen on the first upgrade from away); coordinator/upgrade_release.py, JobBits.tsx; design.md

## 1.161.2 - 2026-12-21 - patch
- the header keeps the remote-access mark while away mode is off, as a quiet icon alone (`globe-lock`, no box, no word), the door to the Remote access page's settings, audit log and settings history (the owner's ask); the node reports the route as `off` then, and nothing only when it has no gateway (dashboard/remote_route.py, RouteMark.tsx, lib/route.ts); design-system.md, design.md, interfaces-m2.md, phases.md (M27.10)

## 1.161.1 - 2026-12-21 - patch
- every `--code` reads `-` from stdin (client/code_arg.py, also used by owner_code.py): seen when `mulebox away on --code -` sent `-` itself as the code, which the gateway counted as a wrong one while the good code expired; `remote pair`, `remote setup`, `remote projects` and `check --code` did the same; troubleshooting.md entry
- phases.md: v1.161.0 released, the node and the gateway on it

## 1.161.0 - 2026-12-21 - minor
- M27.20 step 6: `mulebox remote upgrade <version> --code -` asks from away, only through the relay, for the node to upgrade itself to a signed release (`--node`, default the cluster's one node; `--detach`; `--follow <job>`; `--json`); a code is asked once at a terminal when the gateway needs one, an older gateway is said as one to upgrade at home, the row followed through the node's restart with each step and the end said, a fetch or check that failed said with its reason (client/remote_upgrade.py; setup_follow.follow takes how to read the row)
- the gateway lets a request's `dev_machine` field through an upgrade's strict check, as every request of the CLI carries one (serve/upgrade.rs); found while building the command
- the skill and contract 52: only on the user's word naming the version, a silent node is no failure, `upgrade.no_answer` followed later and never asked again; error codes `upgrade.at_home`, `upgrade.no_answer`; away.md, commands.md, design.md

## 1.160.0 - 2026-12-21 - minor
- M27.20 step 5, an upgrade asked from away: the gateway takes `upgrade` with action `release` (exactly the version, the node and the owner's 2FA code) or `follow` (a job id alone); for a release it asks the coordinator first whether the node can (`release_check`, which makes nothing and answers the new `upgrade_ok`), then checks the code, writes `upgrade_asked` with the device, node and version in its audit log, and passes the request on without the code (crates/mulebox-gateway/src/serve/upgrade.rs; `upgrade` on allow.rs's list)
- the coordinator allows a device from away `release_check`, `release` and `follow` only, and a lan device key no upgrade; a device's row is stamped with its name and key's fingerprint whatever its body says, and only that key follows it; `follow` answers the row's steps, state, outcome and, for a fetch that failed, why (coordinator/principal.py, upgrade_release.py)
- the dashboard's audit log says an upgrade asked from away in words; design.md, interfaces-m1.md

## 1.159.0 - 2026-12-21 - minor
- M27.20 step 4, the node fetches a signed release itself: `upgrade` action `release` makes an upgrade row only for a node that announces `upgrade-release-v1` and runs an older mulebox, one per node, the owner's alone (a worker key is refused it); its row is handed to the node with claims and heartbeats (`release_upgrades`) and kept with `renew` while the node fetches (coordinator/upgrade_release.py)
- the node's waiter `mulebox upgrade-fetch` (worker/upgrade_fetch.py, started by release_order.py) downloads only from the tag's GitHub release, redirects to GitHub's hosts only, each file capped; checks the manifest with its own mulebox-link, then the version, the wheel, its own version, the dependency lock and each gateway program against the signed digests (worker/release_fetch.py); builds the bundle a dev machine sends and goes on as a queued upgrade (upgrade_wait.proceed), forward only again just before the install; a failed fetch or check ends the row failed before its turn
- error codes `upgrade.not_newer`, `upgrade.not_signed`, `upgrade.fetch_failed`, `upgrade.check_failed`, `upgrade.unsupported`; interfaces-m1.md, design.md

## 1.158.0 - 2026-12-21 - minor
- M27.20 step 3: `mulebox setup` puts `mulebox-link` on every node, a worker alone and a Mac node too, beside the gateway, so a node checks a signed release with its own verifier before it upgrades from one (client/setup_rust.py; install.md, The binaries)
- phases.md: v1.157.0 released and signed, its manifest naming the wheel and the dependency lock

## 1.157.0 - 2026-12-21 - minor
- M27.20 step 2, always a way back: an upgrade whose store floor (migrate.READABLE_FROM) is above the store's schema keeps the store before the services restart, with the coordinator stopped but still enabled at boot, by SQLite's backup, after checking the disk has room; a failed trial puts it back before the version before starts, and a passed one drops it (services/store_copy.py, `mulebox service store-copy save|restore|drop`, run by install.sh with the new version's mulebox; `halt` in both service managers)
- a job sent during such a trial is said to be lost to the way back, not just unknown (coordinator/went_back.py, in `job.not_found`); error code `upgrade.store_copy`; venv.sh's prune check reads its name from a here-string (shellcheck SC2337); design.md (Upgrades on trial)

## 1.156.0 - 2026-12-21 - minor
- M27.20 step 1, the release side: every Python dependency of mulebox pinned with the SHA-256 of each of its files (mulebox/machine/requirements.lock, made by tools/lock_deps.sh), in the wheel and sent beside install.sh; a node's installer takes no other file (`pip --require-hashes`, venv.sh), at home too, and an older bundle with no lock installs as before
- release.yml attests the wheel and puts it on the GitHub release of the tag, from jobs that run nothing of the repository; binaries.yml finds a release release.yml made first
- tools/sign_release.py adds program `mulebox` to the signed manifest (tools/sign_wheel.py): the wheel, its digest from PyPI matched with GitHub's and named in release.yml's attestation (sigstore, pinned as for the binaries), and the lock, every file of it one PyPI has; same format 1, read by the upgraders already on nodes (the shared fixture holds both entries); docs/releasing.md, design.md

## 1.155.2 - 2026-12-21 - patch
- M27.20 design note (design.md, Upgrading the node from away): a device asks with one code, the node fetches the signed release from GitHub itself and checks it with its own mulebox-link, every Python dependency hash-locked in the signed manifest (at home too), forward only, a store copied before a jump so a failed trial always comes back, a device read bound to who asked; reviewed by Astra, decided by the owner (phases.md)

## 1.155.1 - 2026-12-21 - patch
- the Remote access page's audit log names each request from away in words ("Sent a job for `example-app`", "Read the queue", "Fetched part of a job's files") in place of the gateway's stream name `rpc` or `rpc-download-resume` (web/src/lib/remoteAudit.ts)

## 1.155.0 - 2026-12-20 - minor
- the Remote access page, part 2 (M27.10): an Audit log tab (every session and request from away, every pairing, code and change, newest first, the refused ones apart); the limits for each device changed on the Settings tab, a device's projects and compose permission changed under it, a raise or an addition with the owner's code, which the gateway checks; Active now says a device following a log (web/src/features/remote/)
- the gateway: an `audit` request reading the end of audit.jsonl and requests.jsonl, merged newest first, in pages that never split one second (crates/mulebox-gateway/src/audit_read.rs); a project taken off a device loses its compose permission too, so adding it again never brings compose back unasked; `compose` in `list`'s rows; what each device holds (uploads, live views) in status.json (registry.rs `held`)
- the node: `GET /api/remote/audit`, `POST /api/remote/limits|projects` (dashboard/remote_change.py), the node's projects for the page to offer (`known`); design.md (Audit log, the Remote access page), interfaces-m2.md

## 1.154.1 - 2026-12-20 - patch
- the Remote access page opens from the header's mark alone, shown while away mode is on; the Settings window's Remote access line is gone (the owner: a door in Settings was bad UX)

## 1.154.0 - 2026-12-20 - minor
- the Remote access page (M27.10 part 1, the owner's picks: page B, header mark 1): at `#/remote`, opened from the Settings window; the route from the devices away through the relay to the node with away mode, Active now (each transfer through the relay and each idle session), and tabs Devices (trust, projects, revoke), Settings (read only, with the commands that change them) and Settings history (web/src/features/remote/, lib/remote.ts, remoteActive.ts, state/remote.ts)
- the node serves it: `GET /api/remote` and `POST /api/remote/revoke|away-off`, read through the coordinator's request line to the gateway, whose audit log names "the owner on the dashboard"; only what lowers exposure is done from the page, with no code (dashboard/remote_api.py, gateway_admin.py `by`)
- the header's route mark shows at last: the machines panel carries `route` (nothing while away mode is off; away, connecting, unreachable or unknown), asked of the gateway at most every 10 s (dashboard/remote_route.py); the dev server's `remote`, `remote-off`, `remote-unreachable` and `remote-none` scenes; design.md, interfaces-m2.md

## 1.153.5 - 2026-12-20 - patch
- M27.10 decided by the owner: with away mode off the header shows nothing, and the Remote access page opens from an entry in the Settings window (phases.md)

## 1.153.4 - 2026-12-20 - patch
- seen in the real relay drill at a cut: the terminal said "2 B/s, about 149h 24m left" while next to nothing moved; under 16 bytes a second there is no speed and no time left, and a time left past a day is not said (client/transfer_progress.py)
- M27.21 done: through the real relay a 4 MB delta and a 1.5 MB fetch showed their progress in the terminal and on the deployed dashboard, each cut and resumed with nothing sent twice, every fetched file matching (phases-done.md)

## 1.153.3 - 2026-12-20 - patch
- seen in the real relay drill: a fetch's speed went missing, as bytes through the relay come in bursts (256 KB frames) read as several chunks at once, and the speed's window kept only two readings of one burst, which span no time; the last reading from before the window stays its start (client/transfer_progress.py, the node's count the same, coordinator/transfers.py)

## 1.153.2 - 2026-12-20 - patch
- seen in the real relay drill: the node counted a fetch by what it wrote, which the gateway and the relay buffered at once, so it said done in seconds while the dev machine had 4%, and the job's page never showed it; the client tells the node what arrived (`seen` in its `status` requests every 5 s, client/node_count.py `telling`), kept in a `relay_seen` table of its own and given as the fetch's count (coordinator/transfers.py); a relayed job's page keeps asking, so a fetch that starts after it opened shows; design.md, interfaces-m1.md, troubleshooting.md

## 1.153.1 - 2026-12-20 - patch
- seen in the real relay drill: a resume refused because the node still read the stream that dropped (`request.conflict`) sent the whole snapshot again (14.7 MB for a 2 MB delta); the client counts it as a drop and asks again (client/upload_resume.py)
- seen there too: the dashboard's sending line kept its first figure, as the queue's redraw mark had no transfer in it; it has, in steps of 2% of the whole, with a quiet transfer's time in 15 s steps and the relay mark (common/view_marks.py `transfer_mark`); troubleshooting.md

## 1.153.0 - 2026-12-20 - minor
- transfers through the relay on the dashboard (M27.21, the owner's pick): a waiting row whose files are on the way says it under its name, "Sending", a meter, the bytes of the whole, the speed, the time left and a resume; amber with how long no byte came after 30 s, or "Connection dropped"; "Sent" once all is there (web/src/features/jobs/SendLine.tsx, lib/transfer.ts)
- the job's page draws the route, the device away, the relay and the node at home, with the quiet leg on the device's side, the meter and one sentence; a finished job's fetch the route reversed, its page asked again while it moves (features/job/RoutePanel.tsx, useJob.ts)
- a job sent through the relay says "alice-laptop, via relay" with a route icon wherever its source shows, the icon alone on a running card, kept for good (`via_relay`, a `relay_jobs` table of its own)
- the node's count: a stream that ends short is `dropped`, not done, and stays in `transfer` with `quiet_s` for 10 minutes; `bytes_s` is the node's own speed over 20 s (`relay_transfers`, coordinator/transfers.py; the dev rows of 1.152's table are left alone); the CLI's line says dropped and the speed; the dev server's `relay` scene; design.md, interfaces-m1.md

## 1.152.2 - 2026-12-20 - patch
- the node's count seen through the real relay on 1.152.1: `status` said a 1 MB upload at 72% while it moved, and the client's line "all 1.0 MB handed to the link; the node has 655.4 KB"; mockups for the dashboard's part (design-system/m27/transfer-progress.html, options A to C, Fable's pick A)

## 1.152.1 - 2026-12-20 - patch
- seen on the real node through the relay: an upload's count stayed at 0 B for a minute and jumped to the whole at its end, as the node read the stream a megabyte at a time through a buffered reader, which waits for all of it; it takes what has come (coordinator/resume.py), so the count and the partial file's syncs follow the bytes

## 1.152.0 - 2026-12-20 - minor
- the node counts each transfer through the relay (M27.21, part 2): a row per stream in a `transfers` table of its own (no new schema version), the bytes it holds of an upload (its partial file) or has written of a fetch, the whole, the device and its resumes, written at most once a second (coordinator/transfers.py, resume.py, files.py)
- `status` and the queue give `transfer` while one moves or just ended; `mulebox status` and `queue` say it in a line ("sending the snapshot from alice-laptop through the relay: 12.0 MB of 40.0 MB (30%)")
- while an upload streams, the client asks the node's count every 5 s and shows it in place of what the link took, which ran ahead by the socket buffers; a node without it is asked three times, then left alone (client/node_count.py, transfer_progress.py); design.md, interfaces-m1.md

## 1.151.0 - 2026-12-20 - minor
- transfer progress through the relay (M27.21, part 1, the terminal): a snapshot, a delta and a fetch say how far they got after 2 s, bytes of the whole, the share, the speed of the last 20 s and time left; at a terminal one line rewritten in place, elsewhere a line every 10 s, and the time it took at the end; a resume starts the speed again (client/transfer_progress.py, upload_resume.py, download_resume.py)
- an upload through the relay goes into the link through a pipe that counts it (client/sshio.py); as the system's socket buffers take up to about 4 MB at once, an upload all with the link and not yet answered by the node says "handed to the link; the node is still taking it in" rather than a finished 100%
- `--json`: `{"event": "transfer", ...}` lines on stderr and `transfers` in the end object (client/json_end.py `active`, `appended`); the skill and contract 51 tell an agent a slow transfer is moving, not stuck; design.md (Transfer progress), agents.md

## 1.150.7 - 2026-12-20 - patch
- a job that ended before its first reading (a short isolated job, whose container list had not come yet) said its usage was "not measured (its node was older than this mulebox)" on a node of the same version; it says it ended before its first reading, or its node was older than 1.38, and `mulebox usage`'s "n of m" line the same (client/usage_commands.py)
- 1.150.6 committed a `.venv` symlink from a worktree, which replaced the main checkout's virtual environment on merge; it is out of git, and `.gitignore` ignores `.venv` as a file too
- relay docs from the drill: install.md and away.md say a compose project from away must be on the device's list too (`--add` first), and that a `fetch` from away moves at the node's own upload (a 3 MB fetch took 7 minutes on a line of about 7 KB/s up)

## 1.150.6 - 2026-12-20 - patch
- found through the real relay: `mulebox logs` right after `--detach` said the log had expired, as the status asked after an empty read named the first bytes the job wrote meanwhile; only a finished job's log is said expired now (client/report.py), with a troubleshooting entry
- `remote.code_needed`'s fix named `mulebox remote pair` for every action that asks a code, adding a project included; it says one code for this one action, or the command run by the user at a terminal
- `mulebox remote projects --add X --compose-on X` set only the compose projects, quietly; changing both at once is refused (one code each), and `--compose-on` for a project off the list says it is not usable from away yet and how to add it
- done-whens seen on the real node through the real relay: M27.14 (two picked projects, a third added by one code, its next job asking none) and M28.8 (the Linux-built link carrying every job command); M27.7's long fetch over a slow line and M27.8 stage 2 with the owner's permission seen too

## 1.150.5 - 2026-12-20 - patch
- the Docker mirrors pane offered every project that ever sent a job, retired drills included (130 on the real node), for giving a project its own list; it leaves retired projects out, as the Order window does (dashboard/mirrors_api.py)

## 1.150.4 - 2026-12-20 - patch
- the skill and contract 50: a download or pull that fails while `status` or `doctor` says the node does not reach the internet is the node's, not the code's; the agent tells the user and does not send the job again in a loop, and proposes a mirror when only Docker Hub is out
- a release-notes test passed only after another test had put tools/ on the import path (sign_release imports mac_try beside it); it puts it there itself
- docs for the internet mark: agents.md 1j, features.md (Machines and safety), troubleshooting.md (downloads failing in every project at once)

## 1.150.3 - 2026-12-20 - patch
- 1.150.2 released and deployed: Docker mirrors in Settings (M16.17) and the internet mark (M33.16) seen on the real dashboard in Edge, Check now answered by the real node

## 1.150.2 - 2026-12-20 - patch
- `npm run build` never exited (CI's web job cancelled at its limit): the dev server's stand-in started a 30 s timer for the internet check as its file loaded, and the Vite config loads it for a build too; the timer starts with the dev server now (web/dev/mock.ts)

## 1.150.1 - 2026-12-20 - patch
- a web test of the internet panel read the clock as its file loaded and expected "Checked 12 s ago" exactly; on a slow CI machine it read 13 s and failed; it now takes any number of seconds

## 1.150.0 - 2026-12-20 - minor
- whether the node reaches the internet (M33.16, the owner's ask and pick A): the worker checks by itself every 30 s beside its loop, a TLS handshake with Docker Hub, PyPI, npm, GitHub and the first mirror of the node's Docker mirrors, a host out only after two failed rounds in a row, each probe within one 5 s deadline on a daemon thread so a stuck name lookup never holds the round or shutdown, the next round 10 s after a failure (worker/internet.py, internet_probe.py); `internet` in every claim and heartbeat (common/internet.py), kept on the worker's row (coordinator/internet.py, schema 52), read as not known after 90 s, dropped when a claim or a job's heartbeat comes without it; Check now an ask of its own (`check-internet`, `internet_check`), answered only by a round that started after it
- the dashboard's header: a mark between the route mark and the notices mark, a quiet cloud when connected, a red "No internet" box, an amber "Partly" one, a dashed circle when not known, summing the online nodes; its panel with each host, its use, its answer and Check now, and with Docker Hub out a way to Settings' Docker mirrors; a notice under Stops work or To know, and a toast and a Done lately line when it is back (web/src/features/internet/); the dev server's `/api/dev/internet`
- `mulebox status` says a job's node without internet, `machine list` and `doctor` each node's; docs: design.md, design-system.md, dashboard.md, commands.md, interfaces-m1.md, interfaces-m2.md

## 1.149.0 - 2026-12-20 - minor
- Docker mirrors on the dashboard (M16.17, the owner's pick B of design-system/m16/mirrors.html): a Docker mirrors category in Settings with every node's list and each project's own under it; one list shows the order a job tries, a project's own sources on top and every node's rest locked under a divider; drag or Space and the arrows on a handle, the three dots (top, up, down, remove), an Add field checked as the node checks it, Remove this list, a project given its own list, and each list's changes with who made them; a change waits for Save, removing Docker Hub from every node's list asks first (web/src/features/mirrors/, state/mirrorEdits.ts, lib/mirrors.ts)
- `GET|POST /api/mirrors` on the dashboard (dashboard/mirrors_api.py): the lists, the projects that sent a job and the changes from the store; a change is the `mirrors` request's `set` or `clear` through the dashboard's `mulebox rpc`, recorded as the owner's on the dashboard; a change carries the list it was made from (`base`) and the coordinator refuses it when an agent or a terminal changed the list meanwhile, which the pane also says before Save; a project name with blanks around it is refused; each list's last 20 changes; a port in non-ASCII digits refused as the page refuses it; the Settings search finds a list by a project or a source; the dev server's mock and `mirrors-empty` scene
- the skill names `mulebox mirrors add <mirror> --project` for a slow or failing pull from Docker Hub, and says mirrors stay off `.mulebox.yml` (the owner's decision); docs: dashboard.md, features.md, design-system.md

## 1.148.4 - 2026-12-20 - patch
- the owner's picks: Docker mirrors in Settings B (changes on Save, removing Docker Hub asks first, no mirrors in `.mulebox.yml`), the internet mark A

## 1.148.3 - 2026-12-20 - patch
- mockups to pick from, by Fable: Docker mirrors in Settings (design-system/m16/mirrors.html, M16.17) and the internet mark in the header (design-system/m33/internet.html, M33.16)

## 1.148.2 - 2026-12-20 - patch
- M16.17 run on the real node: a project's own mirror served a compose service's image and a build's `FROM` image, each said in the log; the dashboard left

## 1.148.1 - 2026-12-20 - patch
- M33.16 in phases.md: a mark in the dashboard's header for whether the node reaches the internet, red when it does not (the owner's ask)

## 1.148.0 - 2026-12-19 - minor
- Docker mirrors (M16.17, the owner's ask): one ordered list of image sources for every node (Docker Hub, `docker.io`, alone until changed) and optionally one per project, which goes first, kept on the coordinator with every change and who made it (coordinator/image_sources.py, schema 51); `mulebox mirrors` lists and changes them (add, remove, move, set, clear, `--project`, `--json`), for the owner and agents alike; a device from away may not
- a claimed job carries its order (`image_sources`) when it is not Docker Hub alone; its script pulls each image it needs and the node lacks down that order, tags a mirror's copy with the job's own name, and says in the log which source served it: compose images, the `FROM` images of its builds (worker/dockerfile_from.py), an isolated job's image and the base of mulebox's own (worker/image_pull.py); a job from away only from public mirrors; with no mirror nothing changes
- contract 49 and the skill: agents change mirrors on the user's word; docs: design.md, Docker mirrors; features.md, commands.md, agents.md; error `mirrors.invalid`

## 1.147.3 - 2026-12-19 - patch
- a `jit` runner's round in a slot is removed once it ends (found in M16.14's last drill on the real node): its wrapper wrote `.mulebox-jit-done` only when its service started again, which a unit in a slot never does, so the folder, the slot and the grant stayed; the wrapper now writes it as the runner ends, and the worker counts a round whose service is gone with no job process as ended, which also clears a reboot's leftovers (runners/jit_files.py, jit_host.py); troubleshooting's entry
- M16.14 done: a run on a `jit` runner, boosted by the owner, got 5.5 then 6.3 cores against 1.5 then 0.5 for an isolated job capped to one core

## 1.147.2 - 2026-12-19 - patch
- M16.17: an agent may change a node's mirror list too, through `mulebox machine mirrors` with `--json` (the owner, 2026-12-19)
- M28.8: 1.147.1 released with Mac binaries built on Linux, each run on the dev Mac before signing, and deployed; the link's connect through the relay left open

## 1.147.1 - 2026-12-19 - patch
- M16.17 in phases.md: Docker mirrors in the owner's order, per node with a project's own added (the owner's ask and choice, 2026-12-19); mulebox pulls down the list itself, as Docker's `registry-mirrors` covers only Docker Hub and always tries mirrors first

## 1.147.0 - 2026-12-19 - minor
- the macOS binaries are built on Linux (the owner's decision, 2026-12-19, after Fable's and Astra's opinions): binaries.yml cross-builds both Mac targets on ubuntu-24.04 with cargo-zigbuild and zig, pinned by hash in .github/mac-cross-requirements.txt, for Rust's minimum macOS (11.0 Apple chip, 10.12 Intel), so a release never waits for GitHub's Macs; what was decided by the runner's system (musl tools, the static check, mulebox-slices) now by the target
- tools/macho_check.py reads a Mac binary's headers on Linux (chip, macOS version, only system libraries, and the code signature an Apple chip needs; an Intel binary has none, as from Apple's own linker), in the release and in ci.yml's new rust-mac job, which cross-builds both on every Rust change; the rust job's Intel Mac dropped, its Apple-chip Mac kept for the tests
- tools/sign_release.py runs every macOS binary of the release on the maintainer's Mac before signing (tools/mac_try.py: downloaded, matched against the signed statement's digest, `--version`, Intel through Rosetta), so a Mac binary that does not start is never signed and never installed
- docs/releasing.md: the release's file count corrected from sixteen to eighteen
- M28.8 in phases.md: the branch's Mac binaries run on the dev Mac, arm64 natively and Intel through Rosetta, and the arm64 relay served on the loopback

## 1.146.2 - 2026-12-19 - patch
- a `jit` or `once` runner's polls no longer stop for an hour after a boot (seen on the real node): `gh` answered without its token until the keyring was unlocked, and the signed-out limit (58 of 60 left) paused polls until that hour's reset; a limit under 1,000 an hour now pauses a minute and says `gh` answered without its token (runners/gh_poll.py); troubleshooting's entry

## 1.146.1 - 2026-12-17 - patch
- job slices drilled on 1.146.0 (M16.14): drill 2 passed (a run boosted by the owner got 5.1 to 5.4 cores against 1.0 for an isolated job) and drill 3 again (the cap lifted 17 s after the boosted job went quiet); a `jit` runner left open

## 1.146.0 - 2026-12-17 - minor
- a boosted job short of CPU holds the others to one core (M16.14, the owner's choice after drill 2): mulebox-slices reads the boosted slice's `cpu.pressure` and the node's idle cores on each `level`, caps every yielding slot to one core (`CPUQuotaPerSecUSec`) from a wait of 10%, and lifts it once the boosted job waits no more with a core idle or the boost ends; feature `press`, no worker or protocol change
- mulebox-slices' service split in two (service/mod.rs and service/weighing.rs), under 300 lines each

## 1.145.1 - 2026-12-17 - patch
- job slices drilled on 1.145.0 (M16.14): drills 1, 3, 4, 5 and 7 passed, 2 failed (a boosted job that starts a short process on every turn gets less than a yielding busy loop); results in design.md and phases.md
- M16.9 done: the owner's boost of a running GitHub run took the boost from the agent job beside it

## 1.145.0 - 2026-12-17 - minor
- the node's other jobs yield while one is boosted (M16.14): mulebox-slices gives every other slot systemd's idle CPU weight and the lowest I/O weight while any slot is boosted, and normal weights again once none is (a level, or the boosted slot closed); it keeps which slots are boosted, rebuilt from the worker's level each round; `yield` in its features. Drilled on the real node first: weights alone gave a boosted job 1.9 to 3.4 times an unboosted one's cores, idle about 8 times; the M16.14 done-when made relative (the owner's session comes first); M16.14 installed on the node with slices on, drill 6 passed

## 1.144.0 - 2026-12-17 - minor
- a new runner release builds the isolated runners' image once (M23.15): one build per image in the worker, which the other places wait for, in place of one per place at once; the base pulled alone, only when missing, with 6 hours in place of the build's 30 minutes; the build without `--pull`, so a base already on the node, or loaded with `docker load`, serves while the registry is out of reach; troubleshooting's entry for every isolated runner offline after a runner release

## 1.143.0 - 2026-12-17 - minor
- GitHub runs in slices of their own (M16.14, step 5): with slices on, a listening runner runs as `mulebox-listen-<name>` in its own runner slice, moved between layouts only while idle (and back when slices go off or the service is gone); `jit` and `once` rounds as `mulebox-run-<ULID>` in their grant's slot; an isolated round's container under `--cgroup-parent` in a slot of its own; boost and pause by the slot's level and freeze; a host runner's workflow containers stay where Docker puts them, said as `boost_reach` partial; the sweep also closes rounds and runner slices no one holds, never a registered runner's; a run's CPU read from its slice
- step 6: troubleshooting for a boost that seems to give nothing and for a job in a slice that lacks a login session, Job slices in features.md, the skill's words for `boost_reach` (contract 48)
- roadmap: M23.15, isolated runners stay up while their new image builds (seen today: all three went offline for runner 2.339.1 and built the same image three times over the slow line)

## 1.142.0 - 2026-12-17 - minor
- agent jobs in slices of their own (M16.14, step 4): with `slices` on and mulebox-slices answering, a job's host unit is started by the service in `mulebox.slice/mulebox-<ULID>.slice` (worker/slice_exec.py, slices_client.py), its environment in a sealed memfd and never in a unit's properties; isolated containers and Compose services placed in the same slice (`--cgroup-parent`, `cgroup_parent`) with no shares of their own; a boost raises the one slice and is sent again each round, a pause freezes it; the slot closed after the job's cleanup and a sweep for slots no job holds; the job's CPU, memory and wait read from the slice; `boost_reach` (full, partial, best-effort) in status and on the card; the worker reports `slices` (setting, state, why, version, weight) and announces `job-slices`; any failure keeps today's layout, said once (store schema 50)

## 1.141.0 - 2026-12-17 - minor
- job slices installed from the dev machine (M16.14, step 3): `mulebox setup <host> --slices` looks at each step and writes what needs root into one checked script with one sudo line for the owner, then turns `slices` on; `mulebox machine slices status|on|off`; `slices` and `slice_weight` are settings from afar (`machine config --slices --slice-weight`, the dashboard's Job slices panel); `mulebox setup` puts mulebox-slices on every Linux node; tried as root in an Ubuntu 24.04 container with systemd (a second run changes nothing, a changed script is refused)
- mulebox-slices prints its own unit files and configuration (`systemd-unit`, `slice-unit --weight`, `config --uid --gid`); the gateway's upgrader keeps it as its second program, each upgraded and switched back alone; setup's upgrade and an upgrade in line stage each program a node has; binaries.yml builds it for Linux and the signed manifest names it

## 1.140.1 - 2026-12-17 - patch
- roadmap: M34.8's done-when takes both forms of a smart skip, a skipped step and a skipped whole job (the owner's choice), so mulebox's own CI can show it

## 1.140.0 - 2026-12-17 - minor
- the root service that keeps each job in a slice of its own (M16.14, step 2): crates/mulebox-slices, protocol v1 over a socket only the owner's uid may use, `hello`, `open`, `start` (three files passed: the job's environment as a sealed memfd, stdout, stderr), `level`, `share`, `freeze`, `close`, `list`; units with fixed properties and no `Environment=`, the `exec-env` launcher, an audit line per change or refusal, bounds on connections, rate and size; its tests and pedantic clippy pass on Linux (run in a throwaway container on the node); not installed or used yet (steps 3 to 5)

## 1.139.1 - 2026-12-16 - patch
- the skill, from the train trial (M34.3): its update check names no stale schema (it said 44 while written for 47; a test now holds every schema number in it to its own), a train is built in a worktree of its own with an example name, a pass holds for a train squashed into the same files, the train is removed once landed, a subagent given its branches does not ask for them, and a long wait is not reported again when the caller already said to wait

## 1.139.0 - 2026-12-16 - minor
- a checkout that fetches only what changed (M23.14): the node keeps one bare copy of each repository its isolated runners serve, made by the worker, fetches a job's commit into it under refs/mulebox once the guard passes, and mounts it whole and read-only into the runner's container with GIT_ALTERNATE_OBJECT_DIRECTORIES, so checkout downloads only what the copy lacks; a broken copy is turned off and made again, every other failure is a normal checkout; `mulebox runner mirror list|reset`; its size under Storage; two reviews by Astra fixed
- job CPU that adds up and a boost that says why it uses little (M16.14, step 1): the node's CPU split by top control group each round, a job's wait for a core (`cpu_waiting_pct`, from cpu.pressure), "Boosted, using what it asks" in `status` and on the card; Astra's review fixed
- landed as one train with one full gate, run by a fresh agent with the skill alone (M34.3 done); M16.12 done (a 30-minute run waited 34 minutes in GitHub's queue and passed)

## 1.138.2 - 2026-12-16 - patch
- mulebox's own `related` job runs what a change reaches, not the whole suite, for a change to the dashboard, a mockup or a crate (M34.2): a file outside the package that no test names runs the tests that read one of its folders, else none (vitest and cargo test those); a related run had become longer than the full gate (the owner's report)

## 1.138.1 - 2026-12-16 - patch
- a job that ends while the dashboard's tab is hidden is not held on its card (M33.15): coming back no longer finds every end of the while waiting in line to leave, which made the Queue look stale (the owner's report); its result tab is still marked

## 1.138.0 - 2026-12-16 - minor
- why a CI step was skipped (M34.8, the owner's picks C and 1): the step that asked the node holds the answer (asked, what the node said, the job that passed with a link, when, how long, the time saved), each step the answer skipped says "Skipped: passed on the node" with its usual time, a step skipped for another reason stays plain; the card says "Tests skipped: passed on the node in job X" and History "saved about" only when a skip is proven; the node proves it from the runner's diary (each step's id, its script and its condition as written: one `steps.<asker>.outputs.passed != 'true'` term with only success()-like terms beside it, the asker running when the node was asked, nothing failed before), kept in ci_steps (schema 49) and given as `asked_in` and `skipped` on each answer; a no says only what the node answered; two reviews by Astra fixed

## 1.137.4 - 2026-12-16 - patch
- design note: a boost that reaches every part of a job (M16.14), the reduced build the owner decided after Astra's two reviews and Fable's and Astra's opinions: a slice per job under mulebox.slice, made by a small root service, containers placed by --cgroup-parent, a permanent slice per listening runner, the weight a node setting (50)

## 1.137.3 - 2026-12-16 - patch
- roadmap: M16.12 `once` seen on the node; M16.14 drilled (a boost never crosses user.slice and system.slice) and decided (a slice per job, the owner's pick B); M23.14's trial (a warm copy fetches nothing)

## 1.137.2 - 2026-12-16 - patch
- an upgrade card's test stops the clock, so a slow CI runner no longer reads "31s so far" for 30 (it failed CI's web job on 1.137.1)

## 1.137.1 - 2026-12-16 - patch
- Storage's Going next, its Run now line and the overview's project count leave retired projects out, also from a measurement the node took before they were retired (found retiring the example and drill projects on the real node)
- roadmap: M33.4 done (99 example and drill projects retired on the real node, one brought back by a job); a duplicate M33.15 entry removed

## 1.137.0 - 2026-12-16 - minor
- what kind of run, in History, the waiting list and on the job page (M33.14, the owner's pick A): every job is a full gate, related (for which job), ordinary, a CI run, an upgrade or a hold; a CI run the node answered says so ("Skipped: passed on the node in job X", linked, or "Ran in full"), the answer kept with the row that asked (schema 48, `gate_answers.asked_by`; the reservation key in common/run_keys.py); History is a table whose heads line up with its cells, with a Kind filter and its counts and periods (Today, Yesterday, 7 and 30 days, All, a custom range) with the count by result; the waiting list's Kind column replaces the inline Full gate mark; the job page names its kind under the title; `mulebox history --kind --period`, refused against an older node rather than shown unfiltered; Astra's review fixed

## 1.136.0 - 2026-12-16 - minor
- a card shows how its job ended before it leaves (M33.15, the owner's pick A): the turning ring closes into the result's colour and the check, cross or ban draws itself; the card holds 5 s (a failure 8 s, a cancel 4 s), paused while the pointer or focus is on it or the page is hidden, then gives its place back; the Passed, Failed or Recent tab marks the end until opened; with reduced motion the icon swaps at once; a fourth thing that moves by itself in the design system; Astra's review fixed

## 1.135.0 - 2026-12-16 - minor
- retired projects (M33.4, the owner's pick A and a page of its own): `mulebox project retire` (a preview, then `--yes`; an agent asks the owner first when kept files would go, `retire.code_needed`), `unretire`, `projects --all|--retired`; retiring frees a project's branch folders, mirror, private caches, last snapshot and kept files on every node (images and shared caches stay), refused while a job of it runs, waits or is paused, a hold or pin keeps it; each node cleans up when it can, asking the coordinator before each removal, so a project brought back is never touched by a late cleanup; a new job brings a project back by itself, cold; retired projects leave Usage, Statistics, Storage's lists, the Order window and the pickers, History marks their jobs; a Retired tab on Storage, a Retire action on Usage, Storage and History, a Retired page; retiring by itself after 15, 30 or 60 days without a job (off by default, a Retiring category in Settings) with three days' warning and Keep it; schema 47, contract 47, worker capability `project-retire`; two reviews by Astra fixed
- roadmap: M33.14 (what kind of run, picked A) and M33.15 (how a job ended, on its card), with their mockups

## 1.134.0 - 2026-12-16 - minor
- a quiet job that is working says so (M33.13, the owner's pick 1): on a running card's foot, in ink, "Quiet, still working" with what of the job's own moves (its CPU, reads and writes, a service busy; the worker reports which moved last, `activity.moved`) and "Quiet, as usual" with the stage's usual longest gap between lines over 3 or more passed runs (`job_steps.max_gap_s`, schema 46); "Looks stuck" in that stage waits for twice that gap, never less than today; each calm verdict says until when it holds (`holds_until`); the same words in `status`, check-ins and `--json`; the skill tells an agent to let such a job run (contract 46)
- a test runner's progress dots are never a job's last line: once a runner is known to run, a line of only its progress characters is counted as tests passed ("About 120 tests passed so far"), and the card shows that count with no Output row while only dots come
- Astra's review fixed: a container seen for the first time is no evidence of work, a calm verdict leaves the page when its evidence ends or the page is not connected, `...` or `END.` stay plain output, pytest's percentage lines keep their count, an old line never carries the dots' age

## 1.133.5 - 2026-12-16 - patch
- mockups for M33.13, a quiet job that is working says so, and the owner's pick (a verdict on the card's foot; no progress dots as output)

## 1.133.4 - 2026-12-16 - patch
- roadmap: M33.13, a quiet job that is working says so (the owner's ask); the rejected mockups of an output signal removed

## 1.133.3 - 2026-12-16 - patch
- roadmap: M34.8, why a CI step was skipped (the owner's ask)

## 1.133.2 - 2026-12-16 - patch
- a running card's output cursor is a thin teal line, not a thick blue block (the owner's ask)
- "Full gate" and "Related, for ..." sit on the job name's line, no longer raised by their icon (the owner saw it)
- the screenshots of the Settings window retaken (nodes, room for you, order, storage, agents, and the running cards); the old health tab's picture gone

## 1.133.1 - 2026-12-16 - patch
- roadmap: M33.11 done, seen on the deployed dashboard

## 1.133.0 - 2026-12-16 - minor
- one place for settings (M33.11, the owner's pick B): a gear in the header, in place of the Agents and Logo icons, opens one Settings window with Order, Nodes, Storage, GitHub CI, Agents and This browser down the left, the open category unfolding its parts (one line per node), one search across all of them and one Save; the Order, node settings, GitHub CI and Agents windows are gone, their bodies now its panes, and every button that opened one opens the window at its place; GitHub CI now waits for Save; a wider window token, `--window-wide`
- every check of each node, passing ones too, now under the table on the Machines page, as checks are not settings
- Astra's review fixed: an edit put back is no edit (it never overwrites another viewer's change), Save waits for a node's change on its way, a Save from before the window closed cannot overwrite a later one, and Order's Reset question is taken back on any move or edit

## 1.132.3 - 2026-12-16 - patch
- no stripe on one side of a box (the owner's strict rule): the Order window's chosen category, the picked machine, an agent's quoted reason and the Quick jobs settings lose their side bars and show by their whole box; Storage's and the space bar's marks are drawn as thin filled marks; `npm run lint` refuses a one-sided stripe; the rule in design-system.md, and the stripes taken out of the mockups
- roadmap: M33.11's mockups and the owner's picks (B, the gear in place of the Agents and Logo icons, a wider window token)

## 1.132.2 - 2026-12-16 - patch
- mockups for M33.11, one place for settings (design-system/m33/settings.html): an inventory of every setting today, then A, a flat list; B, a list that unfolds (Fable suggests); C, by what it applies to; the header's settings icon, search across categories and the pages' shortcuts, at 1432 px and 390 px, dark and light

## 1.132.1 - 2026-12-16 - patch
- roadmap: M33.12 done, seen on the deployed dashboard with a real related run beside full checks

## 1.132.0 - 2026-12-16 - minor
- M33.12 built, the user's pick C (Fable's): a related run is marked "Related, for check" while it runs or waits and ends as "Related passed", "Related failed" or "No test reached", never the pass's green; a full run of a gate job is marked "Full gate"; a job's page writes the meaning out under its head. The dashboard's queue rows, history rows and job page carry `scope`, `narrows` and `gate` (coordinator/gate_mark.py)

## 1.131.2 - 2026-12-16 - patch
- mockups for M33.12, related or full on the card (design-system/m33/related-full.html): A, a mark beside the name; B, the result says it; C, the mark until it ends, then the result (Fable suggests); each on running and waiting cards, finished rows and the job page, at 1432 px and 390 px, dark and light

## 1.131.1 - 2026-12-16 - patch
- time saved, seen on the real node: the yes answers given before 1.131.0 kept no usual length and read "about 0s"; they now take the job's usual length today, and a total with no length known says so in words (`mulebox stats`, the band)

## 1.131.0 - 2026-12-16 - minor
- M34.6 built, the user's pick A (Fable's): Statistics gain a band under the job minutes, "Time saved, apart from job minutes", with CI runs not run (each yes once per GitHub run and job, at the usual length kept on the answer) and related runs beside an estimate of the full runs they stood in for, by project, with its own Today or All time switch; `mulebox stats` says the same; never summed, nor added to job minutes
- schema 45: `jobs.narrows` (the full job a related run stands in for, sent by the client) and `gate_answers.usual_s`; the `stats` reply gains `saved` (coordinator/time_saved.py)

## 1.130.9 - 2026-12-16 - patch
- mockups for M34.6, time saved in Statistics (design-system/m34/time-saved.html): A, a band of its own under the job minutes (Fable suggests); B, lines in the cards and columns in the table; C, a tab of its own; each at 1432 px and 390 px, dark and light, with the data questions the build must settle

## 1.130.8 - 2026-12-16 - patch
- roadmap: M34.7 done: an agent with the skill alone reported smart CI and switched mulebox to standard on its own, leaving smart to the user's yes; on the dashboard the switch showed with its maker, a gate run said no in standard (the 3.12 run ran) and yes once switched back (skipped)

## 1.130.7 - 2026-12-16 - patch
- roadmap: M34.4 done; on #19 with both slots full the gate job got its own runner in 26 s, its slot in 1 s and the yes 20 s later

## 1.130.6 - 2026-12-16 - patch
- mulebox's own gate job runs on an isolated runner kept for it (label `mulebox-gate`, `CI_GATE_RUNS_ON` to move it; the owner's choice), as it waited 4.5 minutes for one of the two shared runners behind the same push's heavy jobs; agents.md and github-runners.md advise the same for any project

## 1.130.5 - 2026-12-16 - patch
- roadmap: M34.5 done (#17 skipped the 3.12 run after a full check, #18 without one ran it); M34.4's drill with the slots full: the slot came in 1 s, but the gate job waited 4.5 minutes for one of the node's two isolated runners, both busy with main's CI

## 1.130.4 - 2026-12-16 - patch
- a job whose worker lease ran out ends when its worker was last heard (leases.last_heard: the lease minus its 120 s), not when the coordinator noticed: after the power cut of 2026-12-13 a job that ran about 10 s read "interrupted in 2h 02m" (M23.12); never before its start, and rows with another lease length unchanged
- troubleshooting: that entry, and `mulebox passed` on an isolated runner with no project named

## 1.130.3 - 2026-12-16 - patch
- roadmap: M34.4 and M34.5 seen on mulebox's own pull request #17, the sealed runner's gate answering yes in about a second and the 3.12 run skipped; the no half still open

## 1.130.2 - 2026-12-16 - patch
- mulebox's own CI asks the node first (M34.4, M34.5): a `mulebox-gate` job on the node's isolated runner runs `mulebox passed check`; on a yes the Python 3.12 run, the one the node's full check equals, is skipped (the owner's choice, 2026-12-16), while 3.13 (now its own job, `test-newest`, with the same steps), the Mac, the Rust and the web front end always run; on GitHub's machines (forks, other accounts) there is no mulebox, the answer is no and everything runs
- a last job, `ci done`, passes only on the gate's yes or a passed 3.12 run, as GitHub counts a skipped job as passed

## 1.130.1 - 2026-12-16 - patch
- the helper's test (tests/runners/test_place_gate.py) cleared of GitHub's run variables: under CI the host side's question got a `run_url` the helper's bare environment did not, so the two differed in the test alone

## 1.130.0 - 2026-12-16 - minor
- M34.4: a sealed runner's `mulebox-gate` job can ask whether its files passed (design.md, Asking from an isolated runner): the node writes a read-only helper into the place's hooks folder, mulebox's own `client` and `common` with PyYAML's Python part, and the started hook puts its `mulebox` (only `passed`) on the job's PATH once the node let the job in as `mulebox-gate`
- the helper computes the question as a host runner does (passed_commands.ask now takes the way to the node) and writes it to its round's `io` folder; the node (runners/place_gate.py) reads at most 4, each a regular file of at most 64 KiB through no link and never blocking, with the request's fields only, for the runner's named project only, never after a handover, and asks through its own link
- `mulebox runner caches <runner> --project <project>` on an isolated runner names the project only: no .env, no restart, no cache for its containers
- common/safefile.read_bytes reads `limit + 1` bytes so an oversized file is seen; the decision on an isolated runner's job moved from place.py to place_bridge.decide (place.py back under 300 lines)

## 1.129.2 - 2026-12-15 - patch
- CI runs its Rust jobs (four machines, two of them GitHub's scarce Macs) only when a push or pull request touches the Rust: crates/, the Cargo files, rust-toolchain.toml, deny.toml or ci.yml; any doubt runs them, and the release still builds every target every time (the owner's ask, after a release waited hours for an arm64 Mac)

## 1.129.1 - 2026-12-15 - patch
- design note (design.md, Asking from an isolated runner; M34.4): how a sealed runner's job asks the node whether its files passed, through its round's own `io` folder: mulebox's own question code in a read-only helper, the node checking and forwarding it only for an admitted `mulebox-gate` job of the place's mapped project; Astra's review taken in

## 1.129.0 - 2026-12-15 - minor
- M34.7: smart or standard CI on the dashboard (the user's pick, option A of design-system/m34/smart-ci.html): a "GitHub CI" button beside Order opens one window with the node default, every project CI asked about or set (its mode and where it comes from, what its workflow does, Default, Smart, Standard) and the recent switches with their makers
- GET and POST /api/gate (dashboard/gate_api.py): the projects from gate_answers and gate_modes, the week's questions and skips; one switch at a time, exactly one target (Astra's review); a switch is the coordinator's own `gate` request through `mulebox rpc`, made by the dashboard
- the dev server answers it with the mockup's four projects

## 1.128.0 - 2026-12-15 - minor
- M33.5: drag a waiting row to its place (the user's pick, option A of design-system/m33/drag-order.html): a handle at the row's left, the row held where it would land, the start column showing what the move would change, a row not boosted kept under the boosted ones, Space, arrows and Escape by keyboard; the drop sends the arrows' own moves and says the new place and start
- GET /api/queue/preview (dashboard/order_api.py, estimates.preview): every waiting row's start as if a held row stood at a place, played by the coordinator's own estimate; nothing moves
- the dev server answers the preview, for the `starts` scene

## 1.127.0 - 2026-12-15 - minor
- M16.13: the dashboard says when each waiting job starts (the user's pick, option A of design-system/m16/start-estimate.html): a "Starts in about" column first of the row's figures, its end as the tip, "not known" with who ahead has no known end, "when resumed" for a paused job
- a GitHub run likely to be cancelled says by how much it passes its limit, with Boost and what it would change; the node's choices (boost, another node free now, GitHub's runners) lead the three dots, and the job's page has "When it starts" and "Start sooner"
- dashboard/estimates.py: the start estimate on the queue rows as times (`start_at`, `end_at`), with a likely-cancelled run's limit and send time; the queue's fingerprint redraws on its minute (status.estimate_mark)
- the dashboard's server passes the node's slot count to the estimate; the page reads every node time against the node's clock (useNodeNow)
- the dev server's `starts` scene

## 1.126.0 - 2026-12-15 - minor
- M33.9: a running card with no progress bar shows its last output line and how long ago it came (the user's pick, option A of design-system/m33/live-card.html), a cursor blinking after a fresh line, the line dimmed once quiet
- the card's `doing` carries `last_line` (redacted by the worker) and `output_at` (dashboard/data.py)
- a boosted job using little while its node has a core free says "Boosted, using what it asks" on its card (M16.14's wording)
- design-system.md: the Output row, and the blinking cursor as a third thing that moves by itself
- the dev server's `looks` scene has jobs writing a line every 2 s, one boosted, and a count with no total

## 1.125.5 - 2026-12-15 - patch
- A job waiting for a job on its own branch no longer keeps a free slot from the GitHub runs behind it (and so from the agent jobs behind those): a run's rows ahead skip an agent job whose branch folder is busy, as the claim already did (coordinator/reservations.py); seen on the real dashboard with one job running, a free slot and four waiting

## 1.125.4 - 2026-12-15 - patch
- The skill and contract schema 45: runs of a `jit` or `once` runner wait in GitHub's queue (`github_waiting` in `queue --json`, and their row in the line); for a run cancelled for its time limit the agent proposes `runner mode jit|once` to the user beside step limits, and never sets a runner's mode itself; docs/agents.md says the same when moving a workflow to mulebox runners

## 1.125.3 - 2026-12-15 - patch
- Docs: "How GitHub runners work" (docs/github-runners.md), a guide on the website, on GitHub's clock and the runner modes `listen`, `jit` and `once` and how to pick one; linked from Node configuration, Features and the home page's runners section; troubleshooting for a `jit` or `once` runner that takes no job and a `once` runner back in `listen`

## 1.125.2 - 2026-12-15 - patch
- M16.12, Astra's review: a `--once` round whose state cannot be read is kept; a waiting row moved to another node takes its runner's size; a row is granted only while its runner names its job (a runner resting after a failure gets none); jobs that fit two runners are spread over them

## 1.125.1 - 2026-12-15 - patch
- M16.12 step 3, Sol's review: a stale reservation file no longer keeps an idle `--once` round; a grant for a runner whose last round is ending waits instead of falling back to `listen`; a failed stop keeps the slot; pause, boost and the CPU reading follow the round's own unit

## 1.125.0 - 2026-12-15 - minor
- M16.12, step 3, `once`: a runner set to `mulebox runner mode <runner> once`, for a repository whose admin the owner is not, has its service stopped and runs `run.sh --once` for one job once the line grants it a slot (a transient unit of its own, runners/once_host.py); a round given no job in 90 s is stopped and its slot given back; a round that fails before any job puts the runner back in `listen`; runners newer than 2.339.0 and launchd nodes are refused
- The coordinator grants one slot per runner at a time; a grant file binds only a runner in `jit` or `once` mode

## 1.124.3 - 2026-12-15 - patch
- Roadmap: M16.12 step 2 seen on the real node, a drill run of a 1-minute limit waiting 2m 13s in GitHub's queue and then passing on its own just-in-time runner, cleaned up after

## 1.124.2 - 2026-12-15 - patch
- CI: two tests that failed on a slow runner made steady: the dashboard's health notice read "checked 21 s ago" when a second passed between building its node and drawing it (the page's clock now held still), and the redaction speed check allowed 3 s where a busy runner took 3.5 s (now 15 s, still far below what runaway backtracking takes)

## 1.124.1 - 2026-12-15 - patch
- M16.12 step 2, Sol's review: a retried bind gets its row again; a waiting row moves to a node that reports its job when its own went away; only the slots a worker holds are renewed (`held` in `gh_queue`) and a grant for a runner no longer in `jit` is given back; a coordinator restart drops an unused slot; an ended runner is removed even with a stale reservation file; the slot's own size goes to its runner

## 1.124.0 - 2026-12-15 - minor
- M16.12, step 2, `jit`: a runner set to `mulebox runner mode <runner> jit` (the node's `gh` an admin of the repository) has its service stopped; its queued GitHub jobs stand in mulebox's line where GitHub put them, and once the line has room the node makes a just-in-time runner for the slot, so the run waits in GitHub's queue, where its time limit does not count (coordinator/gh_rows.py, runners/jit_host.py, jit_files.py)
- `gh_queue` names the `jit` runner and size of a job and its reply the granted slots (`github-grants`); `reserve` takes `grant`; a slot never used leaves no history
- `runner list` shows a `jit` runner as such; `runner caches` leaves its service stopped

## 1.123.1 - 2026-12-15 - patch
- Roadmap: M16.12 step 1 seen on the real node, a queued run of the drill repository shown as waiting in GitHub's queue and gone once the runner took it

## 1.123.0 - 2026-12-15 - minor
- M16.12, step 1, watch only: `mulebox runner mode <runner> listen|jit|once`; the worker reads the queued GitHub jobs of its `jit` and `once` runners' repositories every 10 s (ETags, so an unchanged list is free; paused near the token's limit) and the coordinator keeps them as rows waiting in GitHub's queue, shown in `mulebox queue` and `github_waiting` in its `--json`; nothing granted yet, the runners listen as before
- New message `gh_queue` (worker), announced as `github-queue`; new error code `runner.poll_paused`

## 1.122.12 - 2026-12-15 - patch
- Design: M16.12's poll checked on GitHub, a 304 on an unchanged list of queued runs costs nothing against the rate limit

## 1.122.11 - 2026-12-15 - patch
- Design: M16.12 changed by the owner after Fable's and Astra's opinions on what GitHub supports (`--once` warned as going away, just-in-time runners admin-only): three runner modes, `jit` for admin repositories, `once` opt-in for a developer's, `listen` the default and fallback

## 1.122.10 - 2026-12-15 - patch
- Design and roadmap: M16.12's `--once` build decided by the owner (opt-in per runner first, no standby, a 7-day keep-alive, the runner's version pinned with a tested ceiling), with Fable's review

## 1.122.9 - 2026-12-15 - patch
- Design: M16.12's `--once` build, a host runner listening only for a slot the line granted to a waiting row polled from GitHub's queue, so a run's wait does not count against its time limit; Sol's review taken in, the owner's questions listed

## 1.122.8 - 2026-12-15 - patch
- Roadmap and design: M23.14 decided by the owner, every recommendation of the note (B as Fable corrects it: the whole bare copy mounted read-only, the job's commit kept under a ref)

## 1.122.7 - 2026-12-15 - patch
- Roadmap: M34.4 and M34.5 drilled on a real pull request on the node's host runner: yes skipped the heavy job, a moved main ran it, both green; isolated runners still open

## 1.122.6 - 2026-12-15 - patch
- Design note for M23.14, a checkout that fetches only what changed: the slow checkouts were on isolated runners, which start empty; a bare copy per repository on the node, borrowed through git alternates, measured at 338 KB in place of 12.5 MB; options A (a seeded folder) and B (the environment), Sol's opinion (B), the owner's choices open

## 1.122.5 - 2026-12-15 - patch
- `mulebox passed` works in a job on the node's runner: the started hook adds `~/.mulebox/bin` to the job's PATH, and with no client config the question goes through the node's own link (found on a real pull request of the drill repository: `command not found`, then `client.toml: file not found`)
- docs/agents.md: the heavy job's condition takes `!cancelled()`, so a failed gate job runs it in full instead of failing the confirming job; a troubleshooting entry

## 1.122.4 - 2026-12-15 - patch
- Roadmap: the user's mockup picks, all Fable's A: M33.9 live card, M33.5 drag to reorder, M34.7 smart CI window, M16.13 start estimate, and M33.4 retired projects with a page of its own for their history

## 1.122.3 - 2026-12-15 - patch
- mulebox's own `related` job: `mulebox check related` runs only the tests a change reaches, picked by tools/related_tests.py (a module's `test_<name>` files and its importers, the tests that read a changed doc, the whole suite for what no test reaches); on the node one module and a doc ran 71 tests in 10 s against 3m 04s for the full gate

## 1.122.2 - 2026-12-13 - patch
- Roadmap: M16.16 done; on the real node set to 2, two boosted jobs ran side by side and a third waited, and set back to 1 a new boost took over

## 1.122.1 - 2026-12-13 - patch
- Roadmap: M23.14, a CI checkout that fetches only what changed, from a copy of the repository kept on the node (a slow line made a checkout take over 10 minutes)

## 1.122.0 - 2026-12-13 - minor
- A website on GitHub Pages (typerhack.github.io/mulebox): a home page that presents mulebox (agent-first install, related tests and smart CI, the queue, runners, remote access and post-quantum, the mule) and a searchable docs site built from docs/*.md, light and dark; designed and built by Astra over eighteen rounds of the owner's review
- README made short, pointing to the site; the old README's parts moved into docs (overview, features, how-it-works, dashboard, commands, setup, away, development)
- docs/away.md says why Apple jobs stay at home

## 1.121.0 - 2026-12-13 - minor
- Dashboard: a fifth logo, E Mule head (the mule of the website), is the default mark and tab icon (the owner's pick); C Shoe gauge stays a choice on the Logo page

## 1.120.2 - 2026-12-13 - patch
- Docs: why Apple jobs are refused from away, in install.md and the troubleshooting entry for `remote.apple_refused` (the owner's ask)

## 1.120.1 - 2026-12-13 - patch
- vitest's `No affected test files found` and `No test files found` read as none ran: an ordinary job that tested nothing fails with exit 8 instead of passing with no count (reported by a project's agent)
- A related run whose runner ran none ends passed with the verdict `unreached`, its end line saying no test reaches the changed files and that nothing was tested (was: none ran failed it)
- docs/agents.md, design.md, the skill and a troubleshooting entry

## 1.120.0 - 2026-12-13 - minor
- Related runs: `base:` on a related job names the branch the change is counted from, for projects whose pull requests target a branch other than the default (a real report: every related run fell back to the full job)
- Related runs: a package.json or npm lockfile changed only in its version is left out, so a release bump no longer forces the full job (client/version_bump.py)
- Skill, agents.md, design.md and a troubleshooting entry say so

## 1.119.6 - 2026-12-13 - patch
- Roadmap: M33.12, a card says with an icon whether a job ran only the related tests or is a full gate (the owner's ask)

## 1.119.5 - 2026-12-13 - patch
- Roadmap: M33.11, one place for settings, a settings icon in the header and one window like the Order window (the owner's ask); M33.4 retiring as the owner decided: a Retired tab on Storage and a Retire button on Usage's rows and elsewhere, no view of its own

## 1.119.4 - 2026-12-13 - patch
- Roadmap: M14.19 done, a fresh start each day seen on the node after its first boot of the day

## 1.119.3 - 2026-12-13 - patch
- One Order button, at the right end of the Jobs box's tab row while the Queue tab is shown, in place of one on each waiting line's heading and a line at the bottom when nothing waited (the owner's ask): the order is one setting for the node, so its button keeps one place; the Order window is mounted in the Jobs box; `Tabs` takes an `end` slot beside the tab list
- Roadmap: M34.2's related runs seen on the real node (a source change ran only its test, a config change ran the full job, a full check never answered from a related pass) and a fresh agent with the skill alone used them as the skill says

## 1.119.2 - 2026-12-13 - patch
- The skill's train steps as labelled bullets, not numbers, which the skill test reads as exit codes (the first full gate after the power cut found it)
- Roadmap: the real power cut of 2026-12-13 seen on the node (M23.12): services up unattended, the running jobs interrupted and not replayed, nothing left; found that an interrupted job's elapsed time counts the outage

## 1.119.1 - 2026-12-13 - patch
- Fable's review of the Order window fixed: the focus goes to the entry picked (on a phone to the way back, then back to the entry); each screen starts at its top; Escape in a find clears it before closing; every GitHub run a fixed row on top of its category; the phone list keeps the unsaved dot; search results counted in a status line; one line for a name not found, naming only the kinds offered; the CLI levels note only where such a level is stored, and "see All" only when All lists more; Levels' "N set" opens its category; Aging's stepper says min; on a phone the window held to the top, Rules titled "Rules, strongest first", Save kept beside its button

## 1.119.0 - 2026-12-13 - minor
- The Order window sorted into categories (M33.2 again, option D of design-system/m33/order-2.html, the owner's pick): a list down the left in two groups, How equals are ordered (Order, Rules) and Who goes first (Projects, Branches, GitHub runs), each with its state in words and a dot while it holds an unsaved edit; one category open at a time, at one window height; one search in the head across projects, branches and workflows, grouped by kind; on a phone the list first, then a category with a way back
- Custom's sentence points to the Rules category; the Window takes a `tools` slot beside its title
- design-system.md's Queue order rewritten for D; tests for the categories, the search across them, the unsaved dot and the phone's back

## 1.118.4 - 2026-12-13 - patch
- Mockup: Astra's Order window (E, the same categories as tabs across the top) drawn beside Fable's D in design-system/m33/order-2.html, with how they differ

## 1.118.3 - 2026-12-13 - patch
- Dashboard: the header's Storage count leads to what it counts: following it scrolls Storage's Overview to its "To decide" questions and focuses them (the owner could not find the question the number meant); the questions stay both there and in the notices panel, the owner's choice. Fable's second Order window page, design-system/m33/order-2.html (D: the window sorted into categories down its left side, Order, Rules, Projects, Branches, GitHub runs; Fable's pick, Astra's tabs alike)

## 1.118.2 - 2026-12-13 - patch
- Dashboard, the owner's asks: a notice never moves the page down: the line kept above the top row for what stops work is gone, and stopping notices live under Stops work in the notices panel, the mark carrying their level and count; on waiting rows the usual time and the time waited stand at the left of their columns, under left-aligned headings, the row's marks after the figure; docs and README follow (their pictures of the old line to retake after the deploy)

## 1.118.1 - 2026-12-13 - patch
- Roadmap, M33.4: agents may retire projects too (the owner's decision)

## 1.118.0 - 2026-12-13 - minor
- M34.4 and M34.5, the owner's decisions: CI's question job is the workflow job `mulebox-gate`, whose run takes its node's quick place from its first run whatever the order mode, so it answers in seconds with every slot busy (coordinator/gate_job.py); smart CI skips at once, with no watch-only phase, the node's default and each project's own setting deciding; docs/agents.md has the workflow jobs (the question, the heavy job's condition, a last confirming job); contract 44 and the skill

## 1.117.2 - 2026-12-13 - patch
- Mockups to pick from, by Fable: docs/design-system/m34/smart-ci.html (M34.7, the dashboard's switch: A a GitHub CI window beside Order, B a mark on each project, C in the Order window; Fable picks A), m33/retired.html (M33.4: A a part of Storage, B a view of its own, C kept with History; Fable picks A) and m16/start-estimate.html (M16.13 on the dashboard: A a "Starts in about" column, B a sentence on the reason's line, C the line on a clock; Fable picks A)

## 1.117.1 - 2026-12-13 - patch
- Fixes from Sol's review of 1.115.0 to 1.117.0: `passed` answers no after a later failure of the same files even when that job never started (no exit code); the node's default for smart or standard CI is the owner's to change, a device key gets `gate.owner_only` (docs/errors.md); any error before `mulebox passed` asks (no project, a checkout git cannot read) is a no with `passed=false` and exit 0, so CI never fails or skips on it; lowering a node's slots below its boosts in node settings brings the boosts down with them

## 1.117.0 - 2026-12-13 - minor
- M16.16, how many boosts run at once, the owner's to set: the node setting `boosts` (1 by default, at most its slots) in node.toml, `mulebox machine config --boosts` and a Boosts at once panel in node settings; under it a waiting boosted job starts beside the running boosts, past it a new boost takes over the oldest (coordinator/boosts.py); a plain job still waits while any boost runs; a GitHub run counts as one boost

## 1.116.1 - 2026-12-13 - patch
- Mockups to pick from, by Fable: docs/design-system/m33/live-card.html (M33.9, a running card that looks dead: A an Output row, B the last minute as ticks, C a line across the foot; Fable picks A) and drag-order.html (M33.5, drag to reorder: A a handle, a gap and a column of start times, B the whole row and a line between rows, C the line on a clock; Fable picks A)

## 1.116.0 - 2026-12-13 - minor
- M34.7, smart or standard CI on the node and in the terminal: a node default and a setting per project, the project's winning, every switch kept with who made it (coordinator/gate_mode.py, schema 44); a standard project's question gets no and is not recorded, and its related runs run the full job; `mulebox gate status|on|off|clear [--default] [--json]` (client/gate_commands.py) says the mode, why and whether the workflow asks; contract 43 and the skill: an agent may switch to standard, to smart only on the user's yes

## 1.115.0 - 2026-12-13 - minor
- M34.4, CI asks the node: `mulebox passed [job]` fingerprints the checkout the git way (the snapshot's own walk, client/checkout_tree.py) and asks whether exactly those files passed the full job with the same recipe; the node answers yes only for the latest-finished, full, verified run within 24 hours (coordinator/passed.py), keeps every answer (`gate_answers`, schema 43), and the command writes `passed=true|false` to `$GITHUB_OUTPUT` and always exits 0; docs/agents.md shows the watch-only workflow job

## 1.114.2 - 2026-12-13 - patch
- M34.3: the skill and contract (schema 42) teach trains: two or three ready branches merged on the default branch as it is, one full check on the train, the branch a failure points at sent back, else the train halved; with the user's yes and the project's own git rules

## 1.114.1 - 2026-12-13 - patch
- From Sol's review of 1.112.0 to 1.114.0: the run of the same files that finished last decides whether a result is given back, not the one sent last (an older run failing after a newer one passed hid nothing); a waiting row whose start is not known keeps its node's room on a node of known size, so no row behind it is said to start first; a row is never played on a node it can never fit on
- Left as designed: a result given back for files that differ only in `ignore_changes` paths posts its GitHub status, as those paths are declared never to change a result

## 1.114.0 - 2026-12-13 - minor
- M34.2, testing only what changed: a job may `narrows` another, with `{files}` in its `run` and `full_when` paths; `mulebox check related` works out the change on the dev machine (the merge base with the default branch, uncommitted and untracked files, the excludes) and runs only those tests, or the full job when in doubt (a `full_when` or built-in path such as a lockfile or manifest, a deleted or renamed file, over 300 files, no merge base), saying why; nothing changed runs nothing
- A related run is marked `scope: related` (schema 42): no GitHub status, never given back, not held to the full job's test count, no baseline; a node that does not echo the scope gets the full job instead
- Contract schema 41 and the skill: use the related job while coding, and the full job before saying the work passed

## 1.113.0 - 2026-12-13 - minor
- M33.10: a running job whose runner counts tests with nothing to measure them against (no counter of its own, no last pass of the same command, too short a history, as a `mulebox run` of vitest) gets progress source `count`: "466 tests so far (vitest; nothing earlier to measure against, so no percentage)", `pct` null, in `status`, the check-ins and `--json`, never as an event; the card says the count under no bar and the job page's Progress panel shows it "counted, no total" (the owner's report: a `run` job looked like no signal at all beside a `test` job at 5%)
- Contract schema 40 and the skill: a `count` is said as a count, never a percentage

## 1.112.1 - 2026-12-13 - patch
- M16.13: a waiting job's start estimate plays job sizes: on a node that reported its cores and memory a row waits until its size fits beside what still runs there (a job with no size counted as a slot's share), and no row behind one kept waiting for room starts there first (coordinator/estimate_room.py). Seen 2026-12-12: an estimate said "starts now" while a 5-core job left too few cores for an unsized one

## 1.112.0 - 2026-12-13 - minor
- M34.1, a pass that can be trusted: while the snapshot is written each file's git blob id is computed beside its sha256 (client/git_tree.py), and the files are compared with the tree of the commit read before; the job keeps `commit` (that commit, or "" when any file differs, is untracked or missing), `tree` (the files told the git way, the same across umasks) and `left_out` (tracked files not sent), schema 41, shown in `status` and the result
- A GitHub status goes only to the commit the snapshot was exactly: a file changed or a commit made between the question and the snapshot posts nothing and says so (seen on the real node with a commit made mid-check; before, it would have posted `success` for files that never ran)
- An earlier result is given back only from a full run: not a pass let through with `--fewer-tests`, nor a `--from-stage` rerun, and never past a later failure of the same files, even one from an older mulebox

## 1.111.4 - 2026-12-12 - patch
- Roadmap: a `mulebox run` command shows no progress, as vitest has no counter and an ad-hoc command has no earlier pass to measure against (M33.10, the user's report)

## 1.111.3 - 2026-12-12 - patch
- Design and roadmap: agents read and use the smart CI switch (M34.7): `mulebox gate status` and the contract say smart or standard and why, the skill explains it, an agent switches to standard on its own and to smart only on the user's yes, every switch kept with who made it

## 1.111.2 - 2026-12-12 - patch
- Design and roadmap: smart CI is the default with a switch to standard CI (M34.7, the owner's decision): a default in node settings and per project, on the node rather than in the workflow, taking effect at once

## 1.111.1 - 2026-12-12 - patch
- Design and roadmap for one full gate per change set (M34, the owner's decision): agents test only what they changed while coding, ready branches go on a train with one full gate, and GitHub CI asks the node whether exactly those files passed; a pass bound to the files and recipe that ran; time saved in Statistics. Asked of Fable, Astra and Sol, with the node's history of the week as evidence
- Roadmap: the start estimate ignores job sizes (M16.13); sized and unsized jobs together in the parking lot

## 1.111.0 - 2026-12-12 - minor
- A waiting row says who moved or boosted it: "boosted by Claude Code, goes first", "moved to the front on the dashboard", "moved by hand, just behind <job>"; every job control now carries the client's `by` (the agent and session, the dev machine), kept in the steering log, and the dashboard draws the agent's icon for an agent, the hand for a person and the boost for a boost; an upgrade sent to go first shows mulebox's own mark, not a hand (the owner's report: an agent's boost read as "moved to the front by hand")
- A waiting boosted job leads every row moved to the front, whatever moved later: Move to the front puts a job just behind the boosted ones (the owner's decision, after a boosted job was passed three times by jobs moved to the front)
- A hold an agent asked for shows the agent's icon on its card, its waiting row and its notice
- An upgrade's waiting row shows how long an upgrade usually takes on its node, and counts in the line's usual total (it was left out from before upgrades kept their times)
## 1.110.3 - 2026-12-12 - patch
- The skill, README, agents.md and install.md brought in line with mulebox as it is, after three reviews by Astra 6.3: the start estimate, who may steer, one boost per node, order modes and the `place:` line, GitHub's clock, the upgrade row, the notices panel; three contradictions in the skill settled (an existing `.mulebox.yml` changed only with the user, except a key `[config.invalid]` names; a branch reset only with the user's yes; `--on` another node only if they agree); exit 3 read as unreachable only with a mulebox error line, also in the contract; claims made exact (reuse within 24 hours, Compose containers kept 15 minutes after a failure, a hold up to 24 hours, a Mac's services start at login)
- `mulebox setup`'s first job runs on any system (`os: any`), so a Mac-only install passes it
- The README's pictures retaken from the stand-in data, with three new ones (the notices panel, the quick lane, the upgrade row), captions matched to them; the README's first steps name the git commit, `python3-venv`, `doctor`, `init --check` and `os: macos` for Mac-only nodes; the clone install is editable

## 1.110.2 - 2026-12-12 - patch
- M16.13: the queued event of `mulebox events` and the watch stream carry a waiting job's start estimate, as the contract says; it had only the job's usual length (found by Astra's review)
- From away, a waiting job keeps its estimate's `choices`: the filter that leaves out the history's `choices` and the dashboard's address now does so only at the top of a reply

## 1.110.1 - 2026-12-12 - patch
- The skill: a waiting job's choices go to the user also when its start is not known, each with the start the latest `status` gives (found by an agent trial on the real node, M16.13)

## 1.110.0 - 2026-12-12 - minor
- M16.13: a waiting job says when it should start and end ("estimate: starts in about 18m, done in about 25m") in `mulebox status`, `mulebox queue`, their `--json` and the queued event. coordinator/start_estimate.py plays the line forward slot by slot from the running jobs' usual lengths; a job ahead with no history makes the start "not known" and is named, never guessed
- With it, what would change it when the start is 15 minutes or more away (`faster:`): a boost and the start it would give, another node free now for a job sent `--on` a node, GitHub's own runners for a GitHub run; and a GitHub run whose estimated end passes its time limit is said likely to be cancelled
- The skill (contract 39): the agent gives those choices to the user and never picks one itself
- The skill and the contract point to the setup steps by their full link: an agent in another project has no `docs/agents.md` of mulebox's to open (seen in M19.2's trial)

## 1.109.14 - 2026-12-12 - patch
- Roadmap: M23.13 done, a failed upgrade trial over a migrated store drilled on the real node; M19.2 done, an agent's `init` in a worktree; M16.12's `--once` trial recorded, a job waiting in GitHub's queue taken by a runner started only then, and lost by none stopped or killed

## 1.109.13 - 2026-12-12 - patch
- M23.13: a version put back by a failed upgrade trial opens the store the newer one migrated, with every job sent during the trial. The store keeps `readable_from`, the lowest schema version that may still use it (migrate.READABLE_FROM, 40); a mulebox at or above it opens a newer store as it is, and the newer one finds nothing to redo when it comes back. Until now every schema bump left a put-back coordinator refusing the store (`SchemaTooNew`), so the trial meant to keep the node up left it down

## 1.109.12 - 2026-12-12 - patch
- Roadmap: M33.9, a running card that looks dead: a job with no progress estimate and little CPU shows only "Cores 0.0", while `status` has its stage, recent output and last line

## 1.109.11 - 2026-12-12 - patch
- Roadmap: M16.11 done, a short CI run going ahead of a full line in the quick place on the real node, with its reason in `mulebox queue` and on the dashboard

## 1.109.10 - 2026-12-12 - patch
- Roadmap: M33.8 done, both layouts seen on the deployed dashboard in Edge at desktop and phone width

## 1.109.9 - 2026-12-12 - patch
- Roadmap: M16.15 done, checked on the real node on 1.109.8 with the line full: a run cancelled on GitHub while it waited left the line in 11 s, GitHub finished it in 26 s and the runner took the next run at once

## 1.109.8 - 2026-12-12 - patch
- M16.9 fixed: a waiting GitHub run no longer starts beside a running boosted job. Seen on the real node: the owner boosted a waiting CI run, and a second boosted run started 3 s after it, so two boosts shared the node. An agent job's claim already kept off a node running a boosted job; a GitHub run's slot grant checked it only for the quick place (coordinator/reservations.py)

## 1.109.7 - 2026-12-12 - patch
- M16.15 follow-up: a run GitHub cancelled while it waited ends at once and its runner takes the next run. Seen on the real node with 1.109.5: the row left the line in 6 s, but the hook's script then killed the job's process, so the job never reported its end and GitHub gave the runner nothing for its 5-minute cancel timeout. The hook now exits 3 on a cancel (`layout.CANCELLED_EXIT`), and both scripts, the host's and an isolated runner's, let that job end; every other failure is still killed
- The owner's choice: a cancelled run's `if: always()` and `cancelled()` steps run without a slot, as on any GitHub runner, rather than a runner held 5 minutes after every cancel
- Sol's review fixed: only a whole line of the runner's own counts as the cancel (its time and `INFO Worker` first), as the diary holds the job's own text, which could otherwise end its wait and skip the kill; a runner whose hook scripts cannot be rewritten no longer stops the others
- The worker's start rewrites a host runner's hook scripts that differ from its version's (`layout.refresh_hooks`): only `runner add` wrote them, so an upgrade never reached them

## 1.109.6 - 2026-12-12 - patch
- M33.8 follow-up: a level's name in the Order window is never broken, not even inside one long word; it keeps one line, its High, Normal, Low go under it, and a name longer than the whole row ends in an ellipsis with the full name on hover. Seen on the deployed dashboard, where repository names such as `example-org/example-app` broke in two

## 1.109.5 - 2026-12-12 - patch
- M16.15 fixed: a GitHub run cancelled while it waits for a slot leaves the line within seconds. GitHub never tells the started hook, so the hook reads the cancel in its job's own runner diary (runners/cancel_watch.py) and releases as cancelled, also when a slot was just granted (`hook.cancelled`); a runner's next job ends a reservation the last one left (runners/hook_leave.py). Found in a drill, where a dead row first in line held real jobs of two projects for about 8 minutes
- Sol's two reviews fixed: the earlier reservation's release retried on a lost link before its file is replaced and kept when the hook gives up; a cancel before the hook began counts; the whole diary read before a grant is taken

## 1.109.4 - 2026-12-12 - patch
- Roadmap: M33.1, M33.2, M33.3 and M16.10 done, checked on the real node and the deployed dashboard; M16.9 (agent jobs), M16.11 (agent jobs), M16.12 (the wait line), M32.5, M33.6 and M33.8 seen in part, with what is left
- Roadmap: M16.15, a run cancelled on GitHub while it waits stays first in line and holds back the jobs behind it (found in the drill: real jobs waited about 8 minutes)

## 1.109.3 - 2026-12-12 - patch
- M33.8 fixed: in the Order window a level's name keeps at least 150px and breaks only between words (the GitHub row read "Every GitHub ru / n"; "drill-compose- / 08"); its High, Normal, Low go under it when narrow
- M33.8 fixed: under "Usually runs" and "Waited" a waiting row shows the figure alone ("3m 10s", "none yet", "9m 14s"), with no icon and no repeated word, the words kept for a screen reader; a folded row keeps "usually" and "waiting"

## 1.109.2 - 2026-12-11 - patch
- Roadmap: M16.14 corrected, the owner boosted with both jobs running to finish the run sooner; whether its step asked little or was starved is not known, the drill settles it

## 1.109.1 - 2026-12-11 - patch
- Roadmap: M33.8, two layout bugs seen on 1.109.0 (the Order window's GitHub row, the waiting row's columns); M16.14, a boost that seems to do nothing (a boosted run's step asked little CPU; the runner's user unit and Docker's system.slice to measure)

## 1.109.0 - 2026-12-11 - minor
- M33.1 built, the user's pick (A): usual time on every waiting row, in its own column where the line has room, folded under the name on a phone; the lane sums the line ("5 waiting, usually about 14m in all")
- M33.2 built, the user's pick (B), with M16.11's UI: the Order panel is a window with the order choice (Arrival, Quick jobs first, Custom) across the top, a sentence each and the quick limit with how many waiting jobs it counts as quick; the switches on the left (a change moves the choice to Custom, with Undo), searchable levels on the right; the queue shows the quick lane's reasons, the job in the quick place and the place on its machine
- The dashboard's API adds `quick_now` to `/api/queue/rules`, `place` on a running row and `quick_place` on a machine
- Sol's review fixed: a job in a quick place never counts against a slot; no place shown for a node whose free memory cannot be told; switches copied into Custom saved as shown; Undo takes back only its own switch after later edits; focus goes to an added level; long search text wraps; Set counts levels as edited; a usual of 0 s reads "under 1s"

## 1.108.0 - 2026-12-11 - minor
- M33.6 built, the user's picks (all Fable's): notices in one place. The strips under the header are gone: a notices mark in the header (count of what waits, worst level) opens a panel with every notice and its action under Stops work, To answer, To know and Done lately; only what stops work stays on the page as one line; toasts for an answer, a lifted pause and a boost that moved to another job (M16.9); a hidden notice returns the next day or when it gets worse
- Storage's questions in the panel from the Storage page's own component, one answer for both; the remote-access route mark of M27.10 built, absent until the node reports a route
- Sol's review fixed: confirmations and hiding keyed per pause, one answer per request, a resting node not counted as able, an undone answer's toast gone, the mark counting requests, hidden notices merged across tabs, Escape from anywhere, no sideways scroll at 320 px

## 1.107.0 - 2026-12-11 - minor
- M33.3 built, the user's pick (A with C's legend): the Storage page in parts. The ruler, its legend as links to each part, and the cleanup line on top; tabs Overview, Projects, Caches and tools, Docker, History, each with its own address (`#/storage/<tab>`); the Overview opens with Storage's questions said in full (Keep it, Clean it), then the next folders to go and a line per part; histories show 10 and all on demand
- `StorageQuestion` and `lib/storageQuestions.ts`, shared with the notification center (M33.6), one copy of each answer, kept across tabs (`state/storageAnswers.ts`)
- Two rounds of Sol's review: a clean an offline node never got (or may still hold) is never said done, the question stays and names the node (the Projects action and the low-space review too); the tabs stand with no report; a keep leaves every forecast at once; package caches kept in the lists after a clean; focus after links, Cancel and dialogs; long names wrap

## 1.106.2 - 2026-12-11 - patch
- M33 mockups (docs/design-system/m33/: usual time, the Order window with the order choice, Storage in parts, notices and the header mark) and the user's picks: M33.1 A; M33.2 B, a window with two sides; M33.3 A, tabs, with C's legend; M33.6 Fable's picks (a panel from a header mark, two marks, Storage's questions in both places as one)

## 1.106.1 - 2026-12-10 - patch
- Roadmap: M16.10 run on the real node (a run cancelled by GitHub's limit left nothing behind and the next passed with no sudo); M32.5 seen ending on "Upgraded to 1.106.0" through a real upgrade

## 1.106.0 - 2026-12-10 - minor
- M16.13, who may boost: a job is its sender's, known by the key that sent it (a device by its key's fingerprint, read from its own unchanged authorized_keys line); an agent may cancel, pause, resume and give up its own jobs' boosts; another's job, GitHub runs included, is the user's (`job.not_yours`)
- Two lifts (boost or move first) in a row of one project go as asked; the third needs the owner's 2FA code (`boost.code_needed`, `--code`, one use, checked by the gateway with a lockout per key) and its answer suggests a project level; order rules and project levels are the owner's (`order.code_needed`); a lift made no-op while the code was checked says the code was used
- The dashboard stays the owner's and unguarded (the owner's decision): every steering of a job and change of the order rules is kept with its origin (dashboard, owner or device), shown by `mulebox status` (`steered`) and `mulebox queue rules`; new data in tables of their own, so a rolled-back upgrade still opens the store
- The skill: ask the user first, naming the job and what the lift would change, and act only on their confirmation; contract schema 38

## 1.105.1 - 2026-12-10 - patch
- M16.10 fixes from Sol's second and third reviews: a run's containers known by their own environment first and by a window from the slot's grant, each asked on its own, one that cannot answer never removed; a crashed run closed at its diary's last write, later containers kept and named; runs kept until their containers are proven gone; removal judged by the whole new listing
- The helper's name recorded before it starts and cleared once gone: only a named helper not proven gone fails the started hook (which releases its slot); Docker down with none named is a warning; one deadline for the started hook, no docker call once it has passed; the late log's minute counts from the real release
- Owners should not start Compose stacks from a runner's checkout: one started during a run is taken for the run's (design.md, troubleshooting)

## 1.105.0 - 2026-12-10 - minor
- M16.12, the workflow side: a GitHub run waiting for a slot says GitHub's time limit counts the wait, in its log, `status` and `queue` (`github_clock`, its own timeout-minutes when the hook can read it from the runner's own checkout, kept in a table of its own so the store keeps its version); an isolated run's waiting line says so too
- `doctor` and `init` warn of a tight job-level `timeout-minutes` on mulebox runners, with the step-level fix; the skill has the agent propose it and never edit a workflow unasked; troubleshooting entry
- Hardened after Sol's reviews: git run only on the runner's own `.git`, with no GIT_* of the caller, no replace objects, killed with its process group at 5 s; workflow YAML read with no aliases and bounded; nothing in a workflow can stop a reservation; linked folders and non-files skipped

## 1.104.0 - 2026-12-10 - minor
- M16.11 built: order modes for the line, Arrival (the default, today's line), Quick jobs first and Custom, as presets over the rules (stored apart and stamped, so an older coordinator's write is noticed); `mulebox queue rules --mode`
- The quick lane: a job with at least 3 passed runs whose longest recent run is under the limit (60 s) passes a long job once, then the long job has the next turn; never a job with no history or a GitHub run with no workflow name; reasons in words ("quick lane: usually 5s")
- One extra quick place per node beside full slots, for one quick job at a time: never on a held node, beside a boosted job or over a big job's kept room, only within really free memory dated by the worker's own reading, its job counted in later size checks; upgrades and holds sent behind are passed once, then go first
- Four rounds of Sol's review fixed before merging; the Order window's UI waits for M33.2

## 1.103.2 - 2026-12-10 - patch
- M32.5 fixes from Sol's second review: late build-check, health and stream answers never undo newer ones; the machine list read while an upgrade's ending is checked, plain words after 3 minutes ("unconfirmed"); the followed upgrade carried across the reload

## 1.103.1 - 2026-12-10 - patch
- Roadmap: M23.13, a trial's rollback over a newer store: a schema bump leaves a rolled-back coordinator refusing the store

## 1.103.0 - 2026-12-10 - minor
- M16.10 built: after every GitHub runner job, and before the next checkout, the runner's hooks remove the containers that run's Compose left in its `_work` (only those created inside the run's window, `.mulebox-run`) and give root-owned files back through a throwaway container (no sudo; hard-linked files never), saying so in the run's log; nothing is given back while a run's container remains; the started hook's repair is held to 60 s
- `mulebox status` says a run was cancelled on GitHub and how long of it waited in mulebox's line (a release carries `ended_s_ago`); cancelling a waiting job says it never started; `mulebox cancel` on a GitHub run in a slot says to cancel it on GitHub; troubleshooting entry for checkout failing with EACCES after a cancelled run

## 1.102.0 - 2026-12-10 - minor
- M32.5 built: a dashboard page left open through an upgrade keeps its last queue and says it is restarting, draws the upgrade card as last heard (a Try now after a long silence), reloads on a new version or build carrying its view, and says "Upgraded to X" only after reading the node's version and health itself; a page that carried nothing asks the queue over HTTP at once
- Fixes from Sol's review before merging: the build check retried, a worker checked only against its own report, health answers stamped when asked, session storage refused safely, the banner kept past the last 20 jobs

## 1.101.8 - 2026-12-10 - patch
- Roadmap: M16.12 decided for repositories the owner is not admin of: workflow advice first (status, init, doctor, the skill), then a trial of the runner started with `--once` only when there is room; one-job runners later, opt-in

## 1.101.7 - 2026-12-10 - patch
- M16.12 design note: a GitHub run's clock starts only when the node has room: one-job runners made on demand, a standby while a slot is free (deleted from GitHub before the slot goes elsewhere), and a waiting row per queued GitHub job read by polling; the owner's questions and the real-node trials listed

## 1.101.6 - 2026-12-10 - patch
- Roadmap: M16.13, a boost only on the user's confirmation of the agent's own question (yes, agree, go ahead), never on silence or an earlier yes

## 1.101.5 - 2026-12-10 - patch
- Roadmap: M16.13, who may boost, the user's decision: after the user's yes in the conversation, the third boost in a row of one project needs the 2FA code and suggests a higher project level; an agent alone steers only its own jobs

## 1.101.4 - 2026-12-10 - patch
- Roadmap: M16.13, a waiting job's start estimate and the choices that would change it, for agents to give the user; whether a boost needs the user's confirmation asked of Fable and Sol

## 1.101.3 - 2026-12-10 - patch
- M32.6 done: on the real node the upgrade's row showed the gateway step, and a waiter killed in its trial was reported by the worker, its row ended failed

## 1.101.2 - 2026-12-10 - patch
- Roadmap: M16.11 decided after Fable's and Sol's opinions (Arrival, Quick jobs first, Custom; a quick lane ahead and beside, one extra place per node); M16.12, a GitHub run's clock starts only when the line has room

## 1.101.1 - 2026-12-10 - patch
- Roadmap: M16.11, order modes for the line (arrival, smart: short jobs first), with the line order's UI redesigned beside M33.2's Order window; opinions of Fable and Sol first

## 1.101.0 - 2026-12-10 - minor
- One boost per node among running jobs (M16.9, the user's decisions): boosting a running job or a GitHub run takes the boost from any other running on its node, as boosted jobs share a node equally; the CLI, the dashboard and `--json` (`boost_taken_from`, and `--json` now on all eight job controls) say which job is back to normal; waiting jobs may all still be boosted
- design.md, install.md, interfaces, README and the skill say so; tests for the coordinator, the CLI, the dashboard API and the job page

## 1.100.2 - 2026-12-10 - patch
- Roadmap: M16.10 with what the project's agent found: GitHub's time limit counts the wait in mulebox's queue, and files are given back only after the run's containers are gone; status names the wait, troubleshooting says to set `timeout-minutes` with the queue in mind

## 1.100.1 - 2026-12-10 - patch
- Roadmap: M16.10, a runner's workspace given back after every run, from a project's agent: a run cancelled on GitHub left root-owned files in the checkout and broke every later checkout of that runner

## 1.100.0 - 2026-12-10 - minor
- The gateway inside the upgrade's row (M32.6): from a signed release, the dev machine fetches and checks the gateway, its upgrader, the manifest and its signature before the row exists (client/upgrade_rust.py) and sends them in the bundle; the node's waiter upgrades the gateway as a step after the trial (worker/upgrade_gateway.py), so the row holds the node until all of mulebox is on the new version. With no signed release or no upgrader, no step, and setup upgrades it after the row as before
- An upgrade whose waiter stops is still reported (M32.6): the waiter holds a lock on its bundle and keeps its result there, synced; once a minute the worker reports what a bundle with no waiter left (its result, or failed for an install that started), and marks a report the coordinator refuses (worker/upgrade_left.py)
- Hardened after Sol's review: the gateway staged with no link followed; the lock handed to the installer and programs, an open step given time, the trial's verdict kept as soon as known, each bundle settled under its lock; steps said again without `gateway` to an older coordinator; a hung signature check falls back
- The card shows the Gateway step once heard; the gateway's paths in common/gateway_paths.py for the dev machine and the node; design.md (An upgrade you can watch) and tests for each part

## 1.99.4 - 2026-12-10 - patch
- M32.7 fixed for real: seen in its drill on the real node, a `setup` started in the background (`&`, as agents run it) still left its first job in line when killed, as its child check inherited an ignored SIGINT and never heard the take-back; the child now starts with SIGINT as usual, and setup says the child's own last line ("... cancelled"); drilled again, the job ended cancelled

## 1.99.3 - 2026-12-10 - patch
- A `mulebox setup` killed (a `timeout`, a closed terminal) while its first job waits takes that job back, as Ctrl-C did (M32.7, the user's ask): seen on the real node, the job stayed in line 20 minutes with nothing waiting for it; the kill-as-Ctrl-C helper moved from fetch to common/interrupts.py, setup's first job to client/setup_prove.py (setup.py was past 300 lines), troubleshooting entry

## 1.99.2 - 2026-12-10 - patch
- Roadmap: M33.6 takes Storage's questions (an idle project's "Clean it?", counted on the Storage tab with nothing on the page saying what the number is), to settle with Fable whether they move to the notification center, the user's ask

## 1.99.1 - 2026-12-10 - patch
- M32.4 and M33.7 done: on the real node an upgrade said its usual time in the terminal and on its card, and both waterfalls' axes read five different, even times in Edge

## 1.99.0 - 2026-12-10 - minor
- An upgrade's usual time per node (M32.4): the median of each step and of the node's part as a whole over that node's last 10 passed upgrades that reported their steps (coordinator/upgrade_usual.py), the wait for the turn and the dev machine's prepare and send left out
- `status` gives it as an upgrade's `usual`, and `setup --when-idle` says it once as the upgrade starts installing ("usually about 1m 28s here, from 3 upgrades", or that there is none yet); the card draws a tick where each step usually ends and says the same under its steps
- design.md (An upgrade you can watch, Usual time) and tests for each part

## 1.98.3 - 2026-12-10 - patch
- A waterfall's time axis says each time once (M33.7, the user's ask): it cut any length in quarters and rounded each label to whole minutes ("0, 45s, 2m, 2m, 3m"); now the scale rounds up to an even step (1s to 1d) and the five labels are exact ("0, 30s, 1m, 1m 30s, 2m"), on a job's Stages panel and an upgrade's card; M33.7 added to the roadmap

## 1.98.2 - 2026-12-10 - patch
- M32.3 done: on the real node an upgrade's card showed the step under way through the restart and every step's result after it

## 1.98.1 - 2026-12-10 - patch
- An upgrade's card leaves out the time the row waited for its turn: seen on the real node, 2.5 minutes of waiting between send and install squeezed the node's steps to the scale's right edge; waiting is kept apart, as design.md says

## 1.98.0 - 2026-12-10 - minor
- An upgrade's steps are reported as they happen (M32.3): prepare and send from the dev machine, then install, restart services, the 60 s trial and programs from the node's waiter, which reads the installer's marks (`mulebox step:`, only when it asks) and keeps them in a synced `steps.jsonl` beside the bundle, so the new version's report says them all again after the restart
- The coordinator keeps them in `job_steps`, one row a step, refused once the row has ended (`upgrade` action `step`); `mulebox status` gives them, and `setup --when-idle` says the step under way
- The dashboard draws them on the upgrade's card as a waterfall (option A of upgrade-row-mockup.html), the steps to come grey with no bar; the queue's fingerprint hears each step's end and result
- design.md (An upgrade you can watch: job_steps in place of a table of their own, the gateway not yet a step) and tests for each part

## 1.97.3 - 2026-12-10 - patch
- `setup --when-idle` whose upgrade is cancelled while it waits says so and that nothing was installed, in place of pointing to an installer's output there is none of. M32.2 done on the real node (phases-done.md)

## 1.97.2 - 2026-12-10 - patch
- M32.2 hardened after Sol's review of the code: the waiter asks again on a passing fault of the coordinator and stops only on a real no; the coordinator keeps an upgrade's log before its ending, so a restart in between loses no log; after an upgrade in line a new offer's worker restart waits for running jobs (`service restart --when-idle`), as a waiter before 1.97 leaves offers to the dev machine; the row is followed where it is known (this dev machine's coordinator, else the node itself); any refusal to put it in line falls back to the drain; Ctrl-C asks the coordinator once to cancel, which says no to one installing. Left for M32.3: the gateway inside the row, and the result kept on the node across a waiter's death

## 1.97.1 - 2026-12-10 - patch
- The dashboard's Cancel works on a waiting upgrade: it refused every row but a job ("this is not a job that can be cancelled here"), though the coordinator cancels a waiting upgrade; an upgrade already installing is now refused with the coordinator's own words (409), not a failure (502). Found on the real node during M32.2's check. dashboard/cancel.py, a test, troubleshooting.md

## 1.97.0 - 2026-12-10 - minor
- `mulebox setup <node> --when-idle` is now a tracked upgrade (M32.2): the bundle goes into the node's line as `--queued` sends it, first, and the node's waiter installs it; the dev machine follows the row, saying where it stands, and goes on with setup once it passed. No drain any more (kept only for a node older than 0.89), so the queue shows the upgrade, the strip one line, and Cancel lets the node go. Ctrl-C takes it back while it waits. client/setup_follow.py, setup.py, setup_queued.py
- The waiter finds the node's offers while its row still holds the node (a worker restart for a new offer stops no job), and says its result again until the coordinator has it, as the coordinator may be restarting from that very upgrade; the log stays on the node if it never could. worker/upgrade_wait.py
- The coordinator: a late ask never brings back an upgrade whose lease has run out, and `done` said again for an upgrade that ended the same way is answered as before (Sol's review). coordinator/upgrades.py
- install.md, README and design.md (An upgrade you can watch) say so; tests for each

## 1.96.12 - 2026-12-10 - patch
- The relay's image needs no step by hand: it is public with the repository, pulled with no login on 2026-12-10. releasing.md and M27.13 said it had to be made public once in the package's settings; that was wrong. Docs only

## 1.96.11 - 2026-12-10 - patch
- M32 design note revised after Sol's review: both ways hand the bundle to the node's waiter, `--when-idle` follows the row (a dev machine that dies mid-install left no one knowing how it ended); `turn` refuses a lapsed row; the ending kept on the node and retried until acknowledged; step events keyed by start and end, sent only by the row's own node; the gateway a step after the trial; the queue's fingerprint holds the last step; features asked of the node's own coordinator. Docs only

## 1.96.10 - 2026-12-10 - patch
- Design note for M32, an upgrade you can watch (design.md): `--when-idle` and `--queued` as one tracked row, the dev machine's row renewed like a hold in place of the drain, the Rust programs fetched before the node is held (the 2.5 min hold seen on 1.96.2), steps kept on the node across its own restart, endings upgraded, undone and lost contact, the usual time per node. M32.1 done (the user's pick, option A). Docs only

## 1.96.9 - 2026-12-10 - patch
- CI: a `ci` run whose macOS arm64 jobs GitHub never started (no machine found, cancelled with no step run, four times on 2026-12-09) is rerun by itself, at most twice, by the new `ci rerun` workflow; the user's choice over moving the jobs to Intel, so CI keeps testing Apple Silicon. It runs no code of the repository's, acts only for this repository's runs, retries no real failure and no run a newer push replaced; tests/test_ci_workflow.py holds it to that. docs/releasing.md

## 1.96.8 - 2026-12-09 - patch
- Roadmap: M16.9 decided by the user: one boosted job per node among running jobs, a new boost taking over from the old one (which goes back to normal, said in the answer); waiting jobs may still be boosted freely and run one by one; GitHub runs the same. Docs only

## 1.96.7 - 2026-12-09 - patch
- Roadmap: M16.9, one boost per node (the user's decision): boosted jobs on one node share it equally, so a second boost undoes the first while still keeping new jobs off the node. Whether a new boost takes over or is refused, and how waiting and GitHub runs count, is left to the design. Docs only

## 1.96.6 - 2026-12-09 - patch
- Roadmap (the user's asks): M27.21, the progress of sending and fetching through the relay, in the CLI, on the job's card and in Active now; M33.6, notices in one place (a notification center with a mark in the header, toasts) in place of the stacking strip, with Fable's opinion first. Docs only

## 1.96.5 - 2026-12-09 - patch
- Roadmap: M33.5, dragging a waiting job to its place in the line (the user's ask), with the usual times shown while it moves and a keyboard way too. Docs only

## 1.96.4 - 2026-12-09 - patch
- Roadmap: M33, a tidier dashboard (the user's asks): the usual time on a waiting row, the Order window redesigned with tabs and a search, the Storage page sorted into parts, and retired projects (by hand, by an agent or after a time without jobs; a Retired page; retiring frees its folders, caches and images, its history kept; a new job brings one back), each with Fable's (and for retiring Sol's) opinion first. The user's picks recorded: M32.1 option A, M27.10 page B with header mark 1. Docs only

## 1.96.3 - 2026-12-09 - patch
- A GitHub run waiting in line can be boosted, as a job can (the owner's ask: its menu had no Boost while it waited): it goes first, and its runner is boosted once it runs, its machine taking no new job beside it. Pause stays for a running one only. The coordinator, the dashboard's menu ("Goes first, then gets its machine to itself"), tests, design.md and the interface table

## 1.96.2 - 2026-12-09 - patch
- Roadmap: M27.20, upgrading the node from away (the user's ask): a paired device asks with one 2FA code, the relay carries only the request and the answers, the node fetches and checks a signed release itself, upgrades when idle with the trial, and reports through M32's tracked upgrade. Not built

## 1.96.1 - 2026-12-09 - patch
- A vitest job now shows progress (seen on the real dashboard: a job of 7830 vitest tests ran 10 minutes with no Progress row). Vitest prints no counter of the whole run, and its per-test lines were not read; its line for each test file as it ends carries the file's count (`✓ tests/a.test.ts (6 tests)`, failed and skipped files too), now added up and compared with the last passing run's count, as for the other runners ("about 40% (vitest: 3100 tests so far of the 7830 its last pass ran)"). Lines nested under a file and other tools' lines are not read. Its first run has no last pass to compare with, so it still shows none

## 1.96.0 - 2026-12-09 - minor
- M27.13: the relay as a Docker image. binaries.yml's new image job makes `ghcr.io/typerhack/mulebox-relay` from the two Linux musl binaries the build jobs attested (crates/mulebox-relay/Dockerfile: no base image, so no shell; user 65532; nothing compiled or run), one image per chip and their index, attests the index in the registry, and puts `mulebox-relay-<version>-image.txt` (the image by its digest) with its SHA-256 on the release. `mulebox relay plan|install --docker` (relay/docker.py, docker_plan.py) pulls exactly that digest, checked like the binaries (or `--image` for one built on the VPS), names it `mulebox-relay:installed`, makes the volume `mulebox-relay` for the homes, and writes a thin service around `docker run --rm`: read-only, `--cap-drop ALL`, no new privileges, user 65532, the VPS's network with the relay on the loopback as before (no published port, no Docker firewall rule), the settings read-only; `Restart=on-failure`, off unless switched on and after a restart. The web server's site, `on`, `off`, `status`, `check` and the sudo rule's systemctl lines are unchanged. `home add|list|remove` and away mode's `until` run the image on the volume with no network; `mulebox away` tries the program's line, then the image's. Docker's steps are `maybe` in a plan without root (left out of its digest); an upgrade removes the old image; switching between program and Docker is refused; uninstall removes the container, the image and, with `--purge`, the volume. New code relay.docker; relay.md, releasing.md, design.md and troubleshooting say how
- Drilled on a Mac's Docker with v1.95.0's released aarch64 musl binary (its SHA-256 checked) built into the image and run with install's exact flags behind a throwaway nginx with the site `plan --print` writes: every path a 404, a wrong token a 404 counted by the relay, the home's real token (added through the image) a 101, the relay stopped a 404; no `sh` or `/bin/sh` in it, uid 65532, a write to its root refused (read-only file system), no capabilities, no port published; the homes and away mode's end kept in the volume across a stop and a new container; away mode's end reached stopped it with exit 0. Everything made was removed after

## 1.95.6 - 2026-12-09 - patch
- Dashboard: a waiting row could stay "Moving" with its arrows off until the page was reloaded (seen on the real dashboard). The row remembered the place a move was sent from and waited while the job was still there, clearing it only on a refused move: a move the server took that left the job at its place (an order rule put it back), or a job that came back to that place later, kept it. The row now waits only while its move is being sent. Tests for both endings

## 1.95.5 - 2026-12-09 - patch
- `mulebox relay install --expect <digest>` on a relay already installed refused every time: the plan, made without root, cannot read the owner's sudo rule, and counted the `visudo` check that follows it in its digest, while root's install, which reads the rule, has no such step. That check is now as uncertain as the rule and stays out of the digest. Found in a drill of M27.5's open part in a throwaway Ubuntu with systemd and nginx, which also saw a second install as root change no file and `uninstall` leave nginx and its other site as they were. A test, a troubleshooting entry

## 1.95.4 - 2026-12-09 - patch
- Mockups to pick from, by Fable, final versions (their drafts went into 1.95.3 by mistake): docs/design-system/upgrade-row-mockup.html (M32.1: an upgrade you can watch, three options, every state from waiting to undone and lost contact, at desktop and 390 px) and docs/design-system/remote-access-mockup.html (M27.10: the Remote access page, three options for the page and three for the header's route mark, the strip lines and "Submitted via relay"). Each page says what the node must report that it does not today. Docs only

## 1.95.3 - 2026-12-09 - patch
- Roadmap: M27.8's walled compose jobs seen on the real node (1.95.0): the job reached its service directly and PyPI through the proxy, the router and the node were refused, and the service could not reach the router. Docs only

## 1.95.2 - 2026-12-09 - patch
- Roadmap: M32, an upgrade you can watch (the user's ask, seen during a `--when-idle` upgrade; Fable's and Sol's opinions merged): one tracked upgrade row for both setup ways, its steps, the usual time from past upgrades and the page kept across the coordinator's restart. Next, from its design note and mockups

## 1.95.1 - 2026-12-09 - patch
- Roadmap: M31, mulebox in the desktop's bar (the user's idea; Fable's and Sol's opinions merged): a status command over the existing route, a Waybar module, an AppIndicator tray, a macOS menu-bar item and notifications off by default. Not built

## 1.95.0 - 2026-12-09 - minor
- Dashboard: the header on a phone (under 761px) is two lines, the user's pick of three options (docs/design-system/phone-header-mockup.html, option A): the name, the live mark (an amber box when not connected), the out-of-step mark, Queue actions and three dots on one line, the six views edge to edge on the next. The three dots open a menu with Agents, Logo, Meters and Theme (each three choices at once), Sign out and the version, in place of the loose cluster of icons on a line of its own. The desktop header is unchanged. design-system.md says how; the mockup's phone frames load only from its top page

## 1.94.0 - 2026-12-09 - minor
- M27.8, compose from away, stage 2: the owner allows a project's compose jobs from away per device, in the gateway's devices table (`mulebox remote projects --compose-on <project>` with one 2FA code, `--compose-off` with none); the gateway passes the list to the coordinator, which lets such a job through and asks for a worker offering `walled-compose` (new, so older workers never claim one). The worker walls its services (worker/compose_walled.py): every network internal with no node address, the default one declared, every service pointed at mulebox's egress proxy with `NO_PROXY` naming every service, the proxy joined to each network before the services start; refused: `build:` (`remote.compose_build`, stage 3), host or bridge networking, host or another container's pid or ipc, external networks, other drivers, `host-gateway`; every image's registry must resolve to public addresses before any pull (`remote.registry_private`). Contract 36; install.md, troubleshooting, the skill, README and design.md say how

## 1.93.0 - 2026-12-09 - minor
- M27.15: `mulebox remote setup`, remote access set up from the dev machine as far as an agent can take it. It looks at every step over the owner's ssh (the node's programs, the relay from outside, the gateway's user, store and sudo rule, the upgrader, the entry folder, the relay address, the service, 2FA, the coordinator's entry, this dev machine's pairing), says what it found and what is left and by whom (`--json`, new codes remote.no_relay, remote.setup_programs, remote.setup_owner_step, remote.setup_unsigned), asks once whether a relay is set up, and puts every root step into one script on the node with one sudo line for the owner: the line checks the script's SHA-256 before running it, and the script checks the gateway and its upgrader against the signed manifest, so a job that changed a staged file gets nothing run as root. The owner types the relay's home token and scans the 2FA code there; then `remote setup` restarts the coordinator for its entry and pairs with `--code`. Contract 35; skill, README, install.md and design.md say how
- Run in a throwaway Ubuntu container with systemd as a fresh node, with the 1.91.0 release's programs: the line did every root step, a second run changed no file, a changed script or gateway was refused with nothing run. Found there and fixed: `mulebox-gateway relay set` printed its "(not shown)" prompt before turning echo off, so a token typed or pasted at once was shown; the service's state is read without D-Bus, which a node's user may not have

## 1.92.1 - 2026-12-09 - patch
- Roadmap: M27.10's mockups also show connectivity (the user's ask, after reviews by Fable and Sol): the route as a mark in the header, live transfers through the relay on the Remote access page, job cards submitted via relay, and the node reporting transfers in progress and a job's origin first

## 1.92.0 - 2026-12-09 - minor
- M27.14: projects from away, picked by the owner. The gateway's `projects` request reads or sets a device's list: a list that adds a project asks the owner's 2FA code, taking projects off asks none, each change in its audit log. `mulebox remote projects` shows the node's projects newest first with when and from where they last ran, as a checklist at a terminal, with `--add`, `--remove`, `--set`, `--device` and `--json` for an agent to propose a list. From away, a submit of a project off the list is refused by the gateway before any upload (`remote.code_needed`); `mulebox check --code <code>` (and `run`) adds it once, the code checked and taken off before the node sees the request. The contract goes to 34; the skill, install.md, troubleshooting and design.md say how
- The end-to-end test of resuming deltas and fetches through the relay passed again: its stand-in worker now offers what a job from away needs (broken since 1.78.0, hidden where the Rust programs are not built)

## 1.91.3 - 2026-12-09 - patch
- M27.16: the README's "Away from home" section, the whole path in a few steps (the relay with plan, install and check, the node's gateway, pairing at home, then `away on`, jobs as at home, `away off`) and what a device may do from away, with links to install.md's ten steps and relay.md; relay.md's last step names the next one in install.md; the README's toolchain and init lines name Go, bun and Python with uv, and that jobs find the owner's own tools

## 1.91.2 - 2026-12-09 - patch
- M28.2 done: after the 1.91.0 release, `mulebox setup` put `mulebox-link` and `mulebox-gateway` 1.91.0 in place on the dev machine and the node, each byte for byte the file in the release's signed manifest, the gateway's service running them; the packages its text also named (APT, wheels holding the binary, a shell installer) go to the parking lot

## 1.91.1 - 2026-12-09 - patch
- M16.8 done: released as 1.91.0, on the node a project pinning Python 3.12.8 with uv 0.13.13 and a bun project pinning 1.4.5 each passed their first check, each install said in the job's log, on a node whose own Python is 3.12.3 and which has no bun

## 1.91.0 - 2026-12-09 - minor
- M16.8, bun: `toolchain: {bun: "1.4.5"}` installs bun from its GitHub release, the zip for the machine (musl where the C library is musl, `baseline` on an x64 CPU without AVX2, as bun's own installer picks), checked against the release's SHASUMS256.txt (worker/toolchain_bun.py); `bunx` links to `bun`; workers offer `toolchain-bun`
- common/archive.py `extract_zip`: a zip unpacked with the checks a tar gets (no absolute or `..` names, under its prefix, counted against the unpack budget), plain files and folders only, a link refused, a file keeping only its execute bit; `download.sha256_listed` reads a SHASUMS256.txt for node's and bun's
- `mulebox init` knows bun: `bun.lock` or `bun.lockb`, or `packageManager: bun@x.y.z`, gives `bun install --frozen-lockfile`, `bun run <script>` and a pinned bun

## 1.90.1 - 2026-12-09 - patch
- `mulebox wait` checks whether a result is stale only from a checkout on the job's branch: run from the main checkout for a job sent from a worktree of the same project, it compared the main checkout's files with the job's and called a good result stale (seen twice in real use); troubleshooting.md has the warning's entry

## 1.90.0 - 2026-12-09 - minor
- M16.8, Python: `toolchain: {uv: "0.13.13", python: "3.12.8"}` installs uv from its GitHub release, checked against the SHA-256 beside it (the static build on Linux), then that Python with `uv python install`, which checks it against the SHA-256 built into uv (worker/toolchain_uv.py). The Python lives in one store that never moves; the version's folder links to the whole install, so a venv made from it finds its standard library. A job pinning python runs with `UV_PYTHON` naming it and `UV_PYTHON_DOWNLOADS=never`. A pinned python needs uv pinned too (config error otherwise); uv installs first
- `mulebox init` pins an exact `.python-version` with this computer's uv, and says what to pin when either is missing; workers offer `toolchain-uv` and `toolchain-python`; doctor counts python, pip, uv and uvx as given by them; uv's own words for a lost network (`error sending request`, `operation timed out`) count as one, so the install is tried again
- M16.8's Go part proven on the node (1.89.0): a project pinning Go 1.22.5, which the node lacked, passed its first check with the install in its log, running go1.22.5. `mulebox toolchain install` names every toolchain in its help

## 1.89.0 - 2026-12-09 - minor
- M16.8, Go first: `toolchain: {go: "1.22.5"}` installs that Go on the node with the first job that needs it, the official build from dl.google.com checked against the SHA-256 published beside it (worker/toolchain_go.py), and the job runs with `GOTOOLCHAIN=local`, so the pinned Go is the one that runs; `mulebox toolchain install go <version>` as for node
- `mulebox init` pins go.mod's `toolchain goX.Y.Z`, else an exact `go X.Y.Z`; a `go 1.21` with no patch pins nothing and the node's own Go is used, as it says
- A toolchain added after node and pnpm is announced (common/toolchain_names.py): a worker that installs Go offers `toolchain-go`, and a project pinning Go needs it, so an older worker never claims such a job to fail it with "unknown toolchain"
- doctor's tools check counts `go` and `gofmt` as given by a pinned Go; the skill, agents.md, getting-started.md and design.md (Tools on the node) say Go installs itself

## 1.88.1 - 2026-12-09 - patch
- M16.7 done: released as 1.88.0 and the node upgraded, a Go project that had failed with exit 127 passed with `job_path` unchanged, Go found through `~/.bashrc`; doctor warned of `zig`, which the node lacks, and not of `go`

## 1.88.0 - 2026-12-09 - minor
- M16.7: a job finds what the owner finds in a shell on the node, whatever the language. The worker reads the PATH of its user's interactive login shell (a login shell alone if that fails; 5 s each, no terminal, read after a mark through `env`), at start, every 5 minutes and when `job_path` changes; a job's PATH is `job_path`, that shell's, the service's own, then the usual tool folders that exist, each once and absolute only (worker/tool_path.py). Before, a Go installed in `/usr/local/go/bin`, or anything put on PATH in `~/.bashrc`, was `command not found` in jobs until the owner added its folder by hand
- Each worker reports the tools it finds (`commands` with its claims; store schema 40, `workers.commands`), and `mulebox doctor` warns, before any upload, of a tool a project's commands start with that no node running them on the node itself has, with the user's fix (client/doctor_tools.py, common/job_tools.py)
- M6.7 done: on the real node a fresh agent with the skill and docs alone found why a Go job failed with exit 127, confirmed it and left the fix to the user. troubleshooting.md's entry, the skill and install.md say what a job finds now, and the fix keeps what `job_path` already lists (the agent's note); getting-started.md's table has one row for every installed tool; design.md, Tools on the node; M16.8, more managed toolchains, on the roadmap

## 1.87.1 - 2026-12-09 - patch
- M6.8 done: released as 1.87.0, its page on GitHub has the install line, which file is for which machine and program, how to check one, and every change since 1.85.1
- From M6.7's first real run: the skill says a change on the node is not one of the files `check` compares, so after one, or to see whether a failure is still there, use `--again` (the trial's agent was given back the pass from before the change); troubleshooting.md's `command not found` entry says a job's PATH is `job_path` then the service's own, names Go's `/usr/local/go/bin`, and confirms with the node's `job_path`

## 1.87.0 - 2026-12-09 - minor
- M6.8: a release's page reads for a person: binaries.yml's new notes job writes it with tools/release_notes.py (read-only rights), and the publish job, which runs nothing from the repository, puts it on the release, also on one made before. It says that most people install with `uv tool install mulebox` and let `mulebox setup` fetch the rest, which file is for which machine in plain words (a Mac with Apple silicon or Intel, Linux on Intel or AMD or on 64-bit ARM, static for every distribution) and which program does what, how to check a file (its SHA-256, `gh attestation verify`, the signed manifest with `mulebox-link verify-release`), and what changed: every PROJECT_LOG.md entry since the release before
- docs/building.md: building every program from source (`cargo build --release --locked`, static Linux builds with musl) and where each goes; releasing.md follows

## 1.86.0 - 2026-12-09 - minor
- M6.7: docs/troubleshooting.md rewritten for agents, sorted by task (setting up and connecting, a project, jobs, the node, remote access, feedback): each entry starts with what you see, in the words printed, then why, a command that confirms it, the fix and who does it; it opens with what to do when something fails, before any work-around
- docs/errors.md, generated from the error-code table by `python -m mulebox.common.error_docs`: every code by area, with its exit, meaning, fix and whether the fix is the agent's, the user's, or the agent's first; a test fails when the page is not what the table makes. agents.md links it in place of its own copy of the table
- `mulebox feedback post` with no `feedback_repo` says so and names the setting as its fix, for the user, where it printed `--help` as the fix
- From a fresh agent's trial with the docs alone: `install.failed`'s fix says a network error in the install output is the node's and to search troubleshooting.md; the ETIMEDOUT entry's heading matches what npm prints; install.md lists every node.toml setting that applies with no restart (it said three, `job_path` among those left out)
- The skill sends an agent to troubleshooting.md and errors.md for a failure with no code, before any work-around; AGENTS.md: a bug found in real use updates its troubleshooting entry in the same commit as its fix

## 1.85.1 - 2026-12-09 - patch
- M16.6 done: on the real node a worker restart sent with --when-idle waited for two real jobs (both passed), showed in `mulebox queue` and on the dashboard, then restarted the worker and the line went on
- A restart under way has a 5-minute lease, not an upgrade's 30: a waiter lost mid-way holds the machine minutes at most

## 1.85.0 - 2026-12-09 - minor
- M16.6: `mulebox service restart --when-idle [--detach] <name>...` on a node: the restart goes first in line as a row like a queued upgrade (`job` "restart"), nothing new starts on the node while it waits, a waiter started apart restarts the services in order once the running jobs end and reports each one's state, and the command follows it until done (Ctrl-C leaves it to run). The coordinator's `upgrade` message takes `restart` and a read-only `look`; a coordinator before 1.85 is named as too old
- The dashboard's pauses strip shows a restart ("A restart of build-1 waits for 1 job", then "is restarting its services"), and a waiting upgrade says how many jobs it waits for too; a restart row's source reads Restart, its menu Cancel restart
- install.md, Restarting the services: what a plain restart of the worker, coordinator and dashboard does to running jobs

## 1.84.2 - 2026-12-09 - patch
- M27.18 done: v1.84.1 signed with 48 KB of checksums and attestations fetched and no binary, its gateway binary checked against the manifest afterwards

## 1.84.1 - 2026-12-09 - patch
- serde, serde_core and serde_derive 1.0.229 -> 1.0.230 in Cargo.lock: 1.0.229 was yanked on crates.io, so `cargo deny check` failed CI on 1.84.0

## 1.84.0 - 2026-12-09 - minor
- M27.18: tools/sign_release.py downloads no binary: per target, one archive's `.sha256` file and GitHub's attestation of it (about 12 KB), checked with sigstore-python (`sigstore verify github`, by digest, pinned to the repository, binaries.yml, the tag, its commit and a push; GitHub-hosted runners read from the signed statement), the plain binaries' digests taken from that statement. `gh attestation verify` needs the file itself, so it could not do this (the user chose sigstore-python)
- binaries.yml attests each plain binary as `<program>-<version>-<target>` in its target's statement, beside the archives; the plain files are not uploaded. releasing.md and design.md follow

## 1.83.2 - 2026-12-08 - patch
- The gateway's and link's CLI tests accept a closed pipe when the program refuses before reading its input: `init_runs_only_at_a_terminal` failed once on the node with BrokenPipe, a race the program exiting first could win

## 1.83.1 - 2026-12-08 - patch
- M14.21 done: cargo test progress seen on the real node in the CLI and on the dashboard, after the gate and a build earlier, first against the tests announced so far, then against the count of its last pass

## 1.83.0 - 2026-12-08 - minor
- node.toml `job_path`: folders of tools installed in a home folder (rustup's `~/.cargo/bin`, Go), put after pinned toolchains and before the service's `PATH` for every job run on the machine; `~/` is the service user's home; it applies from the next job with no restart (live_config.py). Found putting Rust on a node: the service reads no shell profile, so such tools were `command not found` and the only way was a link in /usr/local/bin with sudo
- Docs: install.md (the setting, installing Rust for jobs with no sudo), getting-started.md's table of where tools come from, a troubleshooting entry for `command not found`, node.toml.example; the skill tells an agent to name the setting to the user rather than work around it

## 1.82.2 - 2026-12-08 - patch
- M14.22 done: on the real node a CI run after 3 passed runs showed progress timed by its steps' usual lengths, moving through its long check step, on its card and page

## 1.82.1 - 2026-12-08 - patch
- A CI run's step count before 3 passed runs leaves out the runner's own steps (Set up runner, Set up job, Complete runner, Complete job, and actions' Post steps): seen on a real run, its 12th listed step read "step 13 of 13"

## 1.82.0 - 2026-12-08 - minor
- A GitHub CI run in a slot gets progress (M14.22, the owner's pick "steps by usual length"): its steps, read from the runner's diary, kept per run in a new `ci_steps` table (schema 39), apart from job_steps, which six readers take as mulebox's own stages
- With 3 passed runs, steps done and the time in the current one against each step's usual length (a repeated name by its place among its namesakes); before that, the step against the count the job's message lists up front, said as rough; a test counter in the step's output refines it, trailing GitHub's 4 KB blocks
- The CI card has the Progress row; the CI run's page puts the figure and bar atop its Steps panel, each step's usual length in its time tooltip (`ci_usual` on the detail); `status --json` carries it, contract 33 with source `steps`
- A coordinator before 1.82 refuses a runner's steps report; the supervisor then stops sending it for that job

## 1.81.2 - 2026-12-08 - patch
- A job's usual stages come in the order a job runs them (status.STAGES): seen on the real node, a job page's steps read prepare, environment, command, cleanup, setup, as `setup` was first met in a newer run
- design-system.md: a share that is not load (Progress, Down) stays one plain fill in both meter styles, the owner's decision after Fable and Sol were asked

## 1.81.1 - 2026-12-08 - patch
- Docs brought up to date with progress (README, agents.md, troubleshooting.md, interfaces-m1.md, the skill): where the figure comes from, `whole`, quote `text` and never a percentage of one's own, and why a job may show none
- Screenshots retaken with a running job's progress on its card and page (the stand-in data has one); the job page shot is taller so the Progress panel fits

## 1.81.0 - 2026-12-08 - minor
- Dashboard shows a running job's progress (M14.21, the owner's pick from docs/design-system/progress/combined.html, option 3): a Progress row on its card, one plain bar, solid for a runner's own count and soft for an estimate, with where the figure came from
- The job's page has a Progress panel: the whole job's figure, its stages as even steps above one bar (first and last flush with its ends), each step's times on pointing or focus, and a "Stage times" table, which stands in for the steps on a narrow screen
- progress gains `whole`, the whole job's share from the stages done and the current stage's figure at their usual lengths, null without stage history; `pct` and the CLI's lines are unchanged (contract 32, not yet released, notes it)

## 1.80.0 - 2026-12-08 - minor
Roadmap M14.21, how far a running job is (design.md, Progress; the user's ask, 2026-12-07):
- While a job runs, `mulebox status`, the check-ins and a new `progress` event (in `wait`, `check` and `events`, at each tenth) give a percentage named with its source: the test runner's own count (pytest's `[ 45%]`, Playwright's `[120/340]`), else the tests of the runner running now seen against its count in the last passing run of the same job and command, else (cargo with no last pass) the tests its binaries announced so far, else the stages against their usual length over at least 3 passed runs. An estimate never says 100% and says "about"; nothing to go by gives no figure.
- The worker reads the redacted output lines as they reach the log (common/progress_lines.py) and sends the reading in the heartbeat's `activity`, beside `last_line` and `download`; the coordinator turns it into the figure (common/progress.py, coordinator/progress.py). A worker or client before 1.80 sends or reads nothing new; their jobs get the stages alone.
- `status --json`'s `activity.progress`, the dashboard's `doing.progress` and job detail carry it (counted in the queue's fingerprint in steps of 5%); the page does not draw it yet: mockups of three ways to show it are in docs/design-system/progress/, for the user to pick.
- Contract schema 32; the skill says what `progress` and its `source` mean.

## 1.79.5 - 2026-12-08 - patch
- `mulebox away off` from away passes once the relay is off, with a notice that the node's lock was not reached and ends at its time (the user's choice, after the docs audit): with the relay off nothing reaches the node from outside. `--json` names the gateway's state (`off`, `not reached`, `not switched`); with the relay not stopped either, it still fails.

## 1.79.4 - 2026-12-08 - patch
- Roadmap M27.19: `mulebox relay install` ends with what fits the relay as it is: on a relay that kept its homes it names them and says their tokens still work, never "next: `relay home add`", whose new token would cut the coordinator off; off or on as it really is; `mulebox away` named for switching it. relay.md gains "Upgrading the relay", the steps used on the owner's VPS.
- `mulebox remote-gateway --help` no longer says `mulebox away` comes later (found by the docs audit).

## 1.79.3 - 2026-12-08 - patch
- Docs and skill audited against the CLI after remote access (M27): every command, flag and error code named in README, install.md, relay.md, agents.md, troubleshooting.md and the skill exists as written.
- install.md: "Remote access, in order", one table from the relay to `mulebox away off` with who does each step (agent, owner, sudo, 2FA); `away on` and `away status` work at home only, and from away `away off` still stops the relay.
- The skill: `mulebox away` in place of the node's `remote-gateway away` for agents, `away off` (no sudo) in place of `relay off`, and the schema it checks against is 31 (it said 30).
- relay.md: who may run `relay off` and `relay home list` (both need root) and `away status`; a pointer to the whole path; the gateway's `relay set` written out. troubleshooting.md: `remote.away_off` points to `mulebox away on`. README: `mulebox away` in the commands and the away-from-home feature. agents.md: an away mode row, and Mac nodes in its first line. design.md: `away status`, `away ask` marked not built.

## 1.79.2 - 2026-12-08 - patch
- `mulebox relay plan` without root no longer refuses a reinstall whose `--cert` is the one an earlier install kept in /etc/mulebox-relay/tls/, which only root reads ("cannot be read as a PEM certificate", seen upgrading the owner's relay to 1.79.1): it plans a copy root checks at install, as for the key.
- Roadmap: M27.9 done, run on the real node and VPS (away on with one code, a walled job through the relay, away off, no password); M27.8's check through the relay seen.

## 1.79.1 - 2026-12-08 - patch
- The gateway's test of a revoked device waits up to 5 s for its request to close instead of sleeping 300 ms, which failed once on a slow CI runner (1.79.0's CI).

## 1.79.0 - 2026-12-08 - minor
Roadmap M27.9, away mode from the dev machine (design.md, Away mode, two locks):
- `mulebox away on [--for 12h] [--vps NAME]`, `away off` and `away status` (with `--json`) switch both locks at once, at home: the gateway's first, with a code of the owner's authenticator app, so a wrong code changes nothing on the VPS, then the relay with the same end time; a relay that will not start turns the gateway off again. Off needs no code and tries both whatever one answers. The VPS's ssh name is kept after the first `--vps`.
- `mulebox relay install` writes a sudo rule for the user who ran it (or `--owner`), checked by `visudo -c` and removed by uninstall: exactly `systemctl start|stop mulebox-relay.service` and `mulebox-relay ... until`, so no password is typed (the user's ask, 2026-12-07). Only programs root owns are in it; a rule for `mulebox relay on`, as first planned, would have named a program the owner's user can change.
- The relay stops by itself at away mode's end (`mulebox-relay --state <dir> until`, checked every 5 s); started by hand with `relay on` it has no end, as before.
- From Sol's review: `away off` stops the relay also when ssh to the node fails; a settings history that does not open never hides the gateway's answer; an install as root keeps an earlier rule listed, so uninstall still removes it; two `until` at once never touch each other's file.
- Each switch goes into the settings history (on the dashboard: "Away mode: on until ..."), besides the gateway's audit log. New codes `remote.relay_switch` and `remote.vps_unknown`; contract schema 31; the skill, install.md, relay.md and troubleshooting.md say who may run what.

## 1.78.1 - 2026-12-08 - patch
Isolated compose jobs read nothing of the node outside the job (found by Sol's and Fable's reviews of compose from away; design.md, Isolation per job):
- Bind mounts (read-only too), `env_file:`, `secrets:`, `configs:`, and a build's context, Dockerfile and extra contexts must be inside the project or the job's caches, after links are followed; before, a service could mount the node's `~/.ssh` read-only and the job read it. `/etc/localtime` and `/etc/timezone` read-only stay allowed.
- `docker compose config` runs for an isolated job with only what the Docker CLI needs of the worker's environment.
- The door refuses start and restart of a container that mounts a folder below the job's folder or a cache, as the job could swap it for a link Docker follows at the next start (seen on the node).

## 1.78.0 - 2026-12-08 - minor
Roadmap M27.8, jobs sent from away walled off from the home network (design.md, Remote jobs):
- The coordinator gives every job a device sends from away the needs `isolated` and `walled` (a project's `isolation: none` does not hold there), and refuses an Apple job (`remote.apple_refused`) and, for now, a compose job (`remote.compose_refused`) before anything is uploaded; with no node that walls jobs, the refusal says to upgrade one.
- A Linux worker with Docker offers `walled`: the job's network has no route out, and its only way out is mulebox's egress proxy in a confined container of its own, which reaches public IPv4 addresses only, never the node, its LAN, the router or a VPN's private range, checked on the address it connects to. The job gets `HTTPS_PROXY` and the like, and its log ends with what the proxy refused. Seen on the node's Docker: PyPI and git over HTTPS out, the router and the node refused, no direct route.
- The walled network has no address of the node on its bridge (an internal network still had one, and a drill reached the node's ssh through it); `--from-stage` is dropped from away, so a job from away never takes over a kept job made at home.
- Isolated jobs, from home too (found by Sol's review): the project's repository reaches the container read-only, and the worker's git in a branch's folder names its git directory from the repository's records, so a job can no longer give it a config (`core.fsmonitor`) that would run on the node; a job with no compose services gets its values on the node only renamed, so `LD_PRELOAD` and the like no longer act on the bash and `docker` that start its container; the compose door's Python runs isolated (`-I`). A job in the container can no longer commit or fetch into the repository.
- Contract schema 30; the skill, install.md, troubleshooting.md and the README say what a job from away reaches.

## 1.77.6 - 2026-12-07 - patch
- Roadmap M27.19: `relay install` on an installed relay no longer to suggest `home add` (which would cut the coordinator off), and relay.md to say how to upgrade the relay; found upgrading the owner's relay to 1.77.5.

## 1.77.5 - 2026-12-07 - patch
Docs, skill and pictures brought up to date (the user's ask, with the release):
- install.md and relay.md no longer say the route through the relay comes next; install.md, agents.md and the skill say which commands work from away (running, following, cancelling and fetching its own jobs, reading the queue) and which only at home (`remote.not_allowed`), that transfers go on after a drop, and that a device fetches only its own jobs' files.
- troubleshooting.md has a section for remote access, code by code; `remote.entry_down`'s fix names the section that exists and says to restart the coordinator; the skill says which remote codes mean "run it again".
- README: using mulebox from away, relay.md in the docs table, remote access in Security, the day's fresh start, and a picture of the pauses strip; every picture retaken on 1.77.4.
- getting-started.md and install.md say node, and a Mac can be one, where they said build machine.

## 1.77.4 - 2026-12-07 - patch
Fixes from the first run from away (M27.7):
- A long download over a slow link no longer loses its session every minute: the gateway, busy writing to a device at 20 KB/s, read its pings too seldom and took it for silent ("nothing heard for 60 s", why a 20 MB fetch over a phone's hotspot stopped at 3 MiB). A frame written now counts as hearing from the other side, on both ends, and the gateway's writes have the 60 s deadline the device's had.
- A link ended by a signal (killed, or crashed) counts as a dropped connection, so an upload or `mulebox fetch` resumes instead of taking it for the node's answer ("no files").
- A `mulebox fetch` killed (SIGTERM, or SIGHUP as its terminal closes) removes its half-made folder, as Ctrl-C did.
- From away, a device fetches only the files kept by jobs it sent, not those of the owner's other devices (the user's choice, after Sol's review): a device stolen reads only its own.
- install.md: over `ssh <node> '...'`, which runs no login shell, mulebox is `~/.mulebox/bin/mulebox`.

## 1.77.3 - 2026-12-07 - patch
- Roadmap: M27.7's run from away recorded, with what it left open; M16.6, a restart that waits for running jobs; M27.9 gains a sudo rule on the VPS for `relay on|off|status`, so `mulebox away on|off` needs no password and no command to remember (both the user's asks). The commit before this one carried the roadmap without its version and log entry, by a script that stopped halfway.

## 1.77.2 - 2026-12-07 - patch
- Running mulebox's own tests on a node with remote access no longer cuts the coordinator's remote entry (found in the first run from away: every request through the relay then failed with `remote.entry_down` until the coordinator restarted). A test started the coordinator's service at the real entry's path; the tests now get their own, and the entry never takes the place of one that answers, nor removes a socket not its own.
- A dropped download says how far it had got (`at 256.0 KB`), also when it dropped before its first stream ended.

## 1.77.1 - 2026-12-07 - patch
- Roadmap M14.21: a running job shows how far it is, from the test runner's own counter, the tests seen against the last run's count, or the stage it is in (the user's ask: the usual time alone says little).

## 1.77.0 - 2026-12-07 - minor
- Deltas and `mulebox fetch` through the relay resume after a dropped connection (M27.7): `rpc-upload-delta-resume`, on the same partial file and lock as a snapshot's, rebuilt once all of it is there; `rpc-download-resume`, which names the pack's size and sha256 and sends from an offset, the client keeping the file only when both match and ending a stream silent for two minutes. A retry is answered as taken only once the job took a snapshot, and a complete upload not taken in is removed, so no retry makes the node rebuild it for nothing; the pack's sha256 is kept beside it, not hashed on each request (from Sol's review). The gateway allows both and holds a resumed delta to the upload limit as a whole; an older gateway gets the old streams.
- A revoked device now hears why (`remote.revoked`, exit 4) instead of a cut connection: the gateway tells the relay to drop its token a second after its sessions said Bye (it lost that race about one time in three).
- Frames are not compressed inside the encryption, decided against as planned: what is large is gzip already, and compressing job output with the rest of a session lets its size leak (design.md, Compression).

## 1.76.3 - 2026-12-07 - patch
- Roadmap M6.8: release notes that say which file is for which machine in plain words, and a doc on building from source (the user's ask, after reading the release page).

## 1.76.2 - 2026-12-07 - patch
- M27.17 done: on the real node, after the owner's one-time line, `mulebox setup` upgraded the gateway's service from 1.71.1 to 1.76.1 with no password; the same version again did nothing, a swapped binary and an edited manifest were refused with nothing changed.
- Roadmap M27.18: signing a release downloads only attestation bundles, never the binaries (the user's ask, after signing took most of an hour on a network slow to GitHub's files).

## 1.76.1 - 2026-12-07 - patch
- Roadmap M6.7: problems and their fixes written for agents (troubleshooting by task, a generated page of every error code, the skill pointing to both), the user's ask after an agent could not tell why its feedback was refused.

## 1.76.0 - 2026-12-07 - minor
- The gateway's service upgrades with no password (M27.17): `mulebox-gateway-upgrade`, a root program run through one sudoers rule with no argument, installs only a release whose manifest the maintainer signed (Ed25519, two keys compiled in, one kept offline), newer than the one there, each binary checked against the manifest; versioned folders, the service watched for 30 s and the version before put back if it fails; it upgrades itself too.
- `mulebox setup` checks the signed manifest on the dev machine (`mulebox-link verify-release`), stages the release in the node user's `~/.mulebox/upgrade/` and runs `sudo -n` the upgrader; where it is not installed, it prints the one-time line, which checks the upgrader against the signed SHA-256 before installing it.
- tools/sign_release.py signs a release on the maintainer's machine after checking CI's attestations; binaries.yml packs the upgrader too. install.md, releasing.md and design.md follow.

## 1.75.1 - 2026-12-07 - patch
- Roadmap M27.17 and its design note (design.md, Upgrading the gateway with no password): the gateway upgraded on a release with no password and no way for a job to put its own program in its place, through a root upgrader that installs only releases whose manifest the maintainer signed. Shaped with Sol's and Fable's reviews.

## 1.75.0 - 2026-12-07 - minor
- A snapshot sent through the relay resumes after a dropped connection instead of starting again (M27.7): the new stream `rpc-upload-resume`, open from away, makes the node keep what arrived (synced every 4 MB) and say where to go on; the client asks after a drop and sends the rest, waiting a little longer each time, six drops at most. A gateway without it refuses the stream before anything is sent, and the snapshot then goes whole as before. Over ssh at home nothing changes.
- From Sol's review, before it shipped: one partial file per job and one stream of it at a time, so a device cannot fill the node's disk with partial snapshots; a per-job lock for every taker of a job's upload (the old `rpc-upload` too), so two snapshots at once cannot leave a job naming one and holding the other; the gateway holds the whole size a resumed upload names to the device's upload limit; a repeat after the final reply was lost gets the job's status; cancelling or ending a job removes its partial file; the client never makes more than 24 calls, and falls back to the old upload only on its first.
- design.md (Transfers, as built) and phases.md follow.

## 1.74.2 - 2026-12-07 - patch
- serde_json 1.0.154 -> 1.0.157 in the Rust programs, for two advisories published today (RUSTSEC-2026-0649, RUSTSEC-2026-0650: a stack overflow from crafted JSON, and a value read without its validation). The gateway parses JSON from devices away from home, so it needs this before the next release. Found by CI's `cargo deny`.

## 1.74.1 - 2026-12-07 - patch
- Over ssh, a line of the node's own output that looks like `mulebox-link: ... [<code>]` is no longer read as the relay's failure: 1.73.0 meant to read it only through the relay, but checked a variable that was always set.

## 1.74.0 - 2026-12-07 - minor
- Every project can post feedback, a client's too (the user's call): `feedback_off` in `client.toml` no longer refuses a project outright. What kept a client's details safe stays and covers every project: `mulebox feedback post` refuses a draft holding this project's name, folder or branch, the user's names, or any project, branch or machine name the node knows. A `client.toml` that still lists `feedback_off` loads, and the setting is ignored.
- agents.md, design.md, the feedback guide and the config example follow.

## 1.73.2 - 2026-12-07 - patch
- The route no longer sends a command to the relay when the node is at home but slow to answer once: an agent's `mulebox hold` failed with `remote.away_off` while its `run` and `check` went over ssh. The check at home waits 2 s, not 0.6 s (a lost connection packet is sent again after 1 s), and a relay chosen by itself that fails before anything was sent (away mode off, out of reach) gives way to ssh when the node answers within 3 s then, said on stderr.

## 1.73.1 - 2026-12-07 - patch
- A power-cut test no longer fails when git's background maintenance removes its lock file while the test empties the repository's objects (seen once in CI on macOS).

## 1.73.0 - 2026-12-07 - minor
- A held session (M27.7): `mulebox-link call` goes through `mulebox-link hold`, which it starts when none runs, so a command after the first costs no handshakes through the relay. hold keeps a session warm with heartbeats every 20 s, passes a call's frames through unread, gives the session back after the call and drops it on anything unusual; it listens on a socket only this user reaches and stops after 30 minutes unused or when its folder goes. `MULEBOX_LINK_HOLD=0` turns it off.
- From Sol's review: an idle session whose ping goes unanswered for 10 s is dropped; a session of an older pairing is never kept; every write has a deadline; one hold runs per folder (a lock file), and it never stops in the middle of a long watch or upload; a gateway refusal that means "out of reach" (away mode off, a session over) exits 3 as registered, not 4; a link error line is read only through the relay and only as the last line; `mulebox setup` always uses the owner's own login, never the relay.
- The gateway reads its store at every request, not the copy of up to a second before: a request on a held session right after a revoke, or away mode off, is refused (found by the new end-to-end test).
- design.md (One held session, as built) and phases.md follow.

## 1.72.0 - 2026-12-07 - minor
- The client's route (M27.7, part 1): on a dev machine paired through a relay, a command whose node does not answer at home (its ssh port, tried for 0.6 s; a jump host or proxy command is left to ssh) goes through the relay by itself, and says so on stderr. Every job command works that way, `check`, `run`, `wait`, `logs`, `status`, `cancel`, `fetch`: a request runs as `mulebox-link call <stream> ...` in place of the ssh command, with the same stdin, stdout and exit codes (client/route.py). The owner's commands stay at home (`remote.not_allowed`, before anything is sent). `MULEBOX_ROUTE=ssh|relay|auto` forces a way.
- The link's own failure, its last stderr line `mulebox-link: ... [<code>]`, becomes that error code with its fix; an unreachable one reads as a node out of reach, as over ssh (common/relay_call.py).
- agents.md, install.md (Using it from away), design.md (The route as built) and phases.md follow.

## 1.71.4 - 2026-12-07 - patch
- Roadmap: the user's decisions on remote access. M27.14, projects from away picked by the owner once with one 2FA code, a new project added from away with one code, never asked again after; M27.15, `mulebox remote setup` an agent can drive, with the root steps in one script and the relay's domain asked when it exists; M27.16, the README and docs for remote access. design.md, Decided, 3, follows. Docs only.

## 1.71.3 - 2026-12-07 - patch
- M27.6 done: the gateway run on the real node through the owner's relay (docs/phases-done.md). Docs only.

## 1.71.2 - 2026-12-07 - patch
- `mulebox-link call` hung after the gateway ended its session while its stdin stayed open, as a live watch's does: a device revoked mid-watch was cut off by the gateway, but the program waited for tokio's stdin thread and never printed `remote.revoked`. Found in the first real try through the relay on the node. It no longer waits for that thread once the call is over; the end-to-end test now keeps stdin open as it waits, where `communicate()` had closed it and hidden this.
- install.md (The gateway's service): `mulebox service restart` needs the service's name, `coordinator`; and the full path, as a shell over ssh that runs one command may not have `mulebox` on its PATH.

## 1.71.1 - 2026-12-07 - patch
- A gateway test failed now and then in CI (Linux ARM, macOS Intel): a device revoked mid-stream was cut off by the relay, as its token was listed out, before the gateway's bye reached it. Both are the device cut off; the test takes either, and still checks that the node's request was closed and the device cannot come back.

## 1.71.0 - 2026-12-07 - minor
- Security (found in review of M27.6): the sudo rule that lets the node's user run the gateway's `request` as the gateway's user let anything running as that user, a job included, turn away mode on or raise a device's limits. The gateway now takes `away_on`, and a `limits` change that raises any limit, only with the owner's 2FA code in the request (crates/mulebox-gateway exposure.rs); wrong codes count with pairing's, so five lock codes for 15 minutes. Away off, status, lower limits, revoking and `relay_forget` pass without one, as they lower exposure.
- Reviewed by Sol: no request raises exposure without the code now; an away length out of range is refused before the code is taken, so it does not use the code up.
- `mulebox remote-gateway away on` and `limits` take `--code`, and at a terminal ask the code when the gateway needs one. install.md (Away mode), design.md (The gateway as built), the skill and phases.md M27.6 follow.

## 1.70.1 - 2026-12-07 - patch
- docs/phases.md had grown to 160k characters, past what Claude Code loads from CLAUDE.md. It now holds open work only (34k): finished milestones as one line each, finished tasks of open milestones as one line each. Their full text, word for word, is in the new docs/phases-done.md; AGENTS.md rule 8 and the roadmap's rules say to move a task there when it is done. Docs only.
- PROJECT_LOG.md: the 0.x entries moved to docs/project-log-0.md, so the log is smaller to read.

## 1.70.0 - 2026-12-06 - minor
- The coordinator's gateway for remote access (M27.6, built): `mulebox-gateway serve`, a systemd service as the gateway's own user, holds one connection out to the relay while away mode is on (reconnecting with backoff, a ping every 20 s), lists the paired devices' relay token hashes and lists them again on every change, and takes each device's connection as the server of mulebox-tls's mutual handshake. Every request is checked against the devices table; a revoked or expired device, or away mode off, ends its sessions within a second, the coordinator's side included. Per device it counts sessions, uploads at once, watch streams and queued jobs (owner-set limits), and writes an audit log of each request (device, message, project, snapshot digest, outcome), never content or tokens. Its certificate renews itself for the same key.
- crates/mulebox-remote: the frames of `mulebox-remote/1` inside the inner TLS, the dial to the relay (web roots outside, `ws://` to loopback only), and the device's side; `mulebox-link call` sends one request through the relay, to try it until the client's route (M27.7).
- The coordinator's remote entry (coordinator/remote_entry.py): a Unix socket in `/var/lib/mulebox-remote`, held by the coordinator's service, where the gateway passes requests with the device's identity, run by the same handlers as `mulebox rpc`; the gateway needs no shell or SSH key of the node's user. A `device` principal: only its projects (`remote.project_not_allowed`), its name from its certificate, files only for jobs it sent, replies filtered to its projects (remote_views.py); `stats`, `usage` and `storage` stay LAN-only for now.
- Pairing gives a device its relay token once, with the relay's address (`~/.mulebox/remote/relay.json`); the node keeps its hash. Devices paired before 1.70.0 pair again. `mulebox-gateway relay set` takes the home token at the terminal, never on a command line; `mulebox remote-gateway away on|off|status` and `limits` on the node switch away mode's gateway lock (`mulebox away`, M27.9, wraps it).
- Nine error codes (remote.not_allowed, project_not_allowed, limit, away_off, session_ended, session, entry_down; relay.unreachable, refused), contract schema 29 and the skill; install.md (The gateway's service), design.md (The gateway as built), agents.md and phases.md M27.6 `[~]` follow.

## 1.69.2 - 2026-12-06 - patch
- M27.5 run on a real VPS behind Cloudflare: plan, install and `relay check` passed, the other site untouched (docs/phases.md). Docs only.

## 1.69.1 - 2026-12-06 - patch
- `mulebox relay plan` with a given certificate stopped with an internal error when the VPS's user could not read the private key, as with a Cloudflare origin key root alone reads. Found on a real VPS. The key is now a copy step: the plan names its source and never reads it, the digest leaves it out, and root copies it at install only when it differs.
- Roadmap: M27.13, the relay as a Docker image (the user's ask).

## 1.69.0 - 2026-12-06 - minor
- The relay for remote access (M27.5, built): crates/mulebox-relay serves its own small protocol, `mulebox-relay-1`, at one address behind the VPS's web server, on the loopback only. A home's gateway holds one control connection with its token and lists its paired devices' token hashes; a device's connection is announced to the home, which dials an accept connection, and the relay splices the two and moves binary messages of at most 256 KB, unread. It keeps only the homes' token hashes on disk, revokes a device's live pairs when its hash leaves the list, limits connections, bytes and handshakes per token, logs no payload, and answers 404 to everything invalid (429 to a valid token past its limits, 503 when a device's home does not accept). Its tests run mulebox-tls's mutual handshake end to end through it.
- `mulebox relay plan|install|check|uninstall|on|off|status|home|cloudflare-ips|serve` (mulebox/relay/), built for an agent setting it up on a user's VPS: `plan` only reads (no root) and lists what it found (system, nginx and Caddy, the listeners on 80 and 443, another site serving the name, DNS pointing at the VPS or Cloudflare, the certificate) and every change with the full text of every file, or what stops it with a code and fix; `install` does exactly that (`--expect <digest>`), changes only what differs so a second run changes nothing, and puts every change back if a step fails, the web server checked and reloaded as it was; `check` looks from outside (DNS, HTTPS, the 404s, Cloudflare's own errors) and on the VPS over ssh (a request through the public name that the relay must count, with the client's real address). nginx and Caddy sites come from one description; Caddy's in a file of its own imported once. Behind Cloudflare or not, with a Let's Encrypt, Caddy or Cloudflare origin certificate, or under sslip.io with no domain. Every file it writes says so on its first line. The relay is off until switched on.
- docs/relay.md is the procedure in order (what to ask the user, what an agent may do alone, what needs the user's yes, DNS and Cloudflare's settings, undo for nginx and Caddy); install.md points to it. design.md (The relay as built), phases.md (M27.5 `[~]`, and M30, a private network instead of a relay, open), the README, agents.md (relay error codes), contract schema 28 and the skill follow.

- The relay's nginx file is `zz-mulebox-relay.conf`, so it loads after the owner's sites: with no `default_server`, the first block nginx loads for a port answers every name no site claims, and a relay block loaded first would have taken over visits by the VPS's address from the owner's site. Found in review, against a real VPS layout with one site and no default.
## 1.68.2 - 2026-12-06 - patch
- M27.4 done on the real node: programs installed by setup from the release, the sudo step, 2FA set up with a real authenticator app, the dev machine paired, and a throwaway container as a second device for the lock after five wrong codes, a fresh code, a used code refused, and revoking.

## 1.68.1 - 2026-12-06 - patch
- `mulebox setup` no longer waits without end for its first job when every node is paused: it leaves the job out and says which node is paused, by whom and why, and how to resume. Found on the real node, where setup's first job sat behind the drain made for the upgrade for over 10 minutes.
- Roadmap: which projects a paired device may use from away stays open (the user's call); today pairing gives every project in the node's history.

## 1.68.0 - 2026-12-06 - minor
- `mulebox setup <node>` installs mulebox's Rust programs (part of M28.2), so nobody copies a binary by hand: `mulebox-gateway` built for the node's system and chip into its `~/.mulebox/bin/`, and `mulebox-link` for the dev machine's into its own. Each is downloaded over https from the GitHub release of the exact version, checked against the SHA-256 published beside it before anything is written, and one that fails is never used; one already there at that version is kept (common/rust_release.py, client/setup_rust.py). With no release (a checkout ahead of the last tag), cargo builds it from the checkout for a target its Rust has (client/rust_build.py); else setup says what is missing and how to get it, and the rest of setup goes on.
- binaries.yml has a publish job on a tag: it checks every file against its SHA-256 and puts the twelve binaries with their SHA-256 files on the tag's GitHub release, never replacing a file there; it checks out nothing and alone may write the release. The build provenance stays.
- The sudo step in install.md installs the gateway from `~/.mulebox/bin/mulebox-gateway`, and is run again after an upgrade for the copy sudo runs. `remote.not_installed`'s fix names `mulebox setup`. install.md, releasing.md, design.md (Installing the Rust programs) and phases.md M28.2 follow. No test reaches GitHub: a guard in tests/conftest.py refuses any download.

## 1.67.0 - 2026-12-06 - minor
- The 2FA window is closed (the user's decision): until the owner's first pairing, or after `reset-2fa`, anything running as the node's user, a job included, could set up the 2FA secret first. Now `mulebox-gateway --store <dir> init [--label <name>]`, the last line of the one-time sudo step, run as the gateway's user, makes the trust root and the secret, shows it as a QR code and as text, and keeps it only once the app's first code came back (three tries, else nothing kept); it runs only at a terminal, and again with 2FA set up it changes nothing. In the gateway's own store a pairing never makes a secret: it is refused with the new code `remote.two_factor_unset`, whose fix is the init line. The store for trying it out, under the node's own user, keeps today's behaviour: only there does `mulebox remote-gateway` run the gateway with `request --unprotected`, which the sudoers rule cannot be made to pass.
- The QR code drawing moved to mulebox-common (`qr`), shared by `mulebox-link qr` and `init`. `mulebox remote list` says how to set 2FA up when the node's protected store has none. install.md's sudo step, its lost-phone recovery, design.md (Pairing as built, Setting up), agents.md and phases.md M27.4 follow.

## 1.66.0 - 2026-12-06 - minor
- Pairing a dev machine for remote access (M27.4), at home only, over the SSH the dev machine already trusts; the relay takes no part. `mulebox remote pair` makes a device key with `mulebox-link` (its private half never leaves `~/.mulebox/remote/`), sends the public half to the node's gateway (`mulebox remote-gateway`, the user's own login only), shows the fingerprint as made and as received with the gateway's key, the first time a QR code for an authenticator app, and with the app's code gets back the device's certificate and the gateway's pinned key. `mulebox remote list|status|revoke`, all with `--json`; revoking needs no code.
- crates/mulebox-gateway: the trust root and the gateway's key made at the first pairing, the devices table (name, fingerprint, algorithm, projects it ran at home, paired, last used; trust ends 30 days unused or 90 in all), certificates signed for 90 days, one TOTP secret per owner (RFC 6238, 30 s and a step either side, a code works once, 5 wrong codes then 15 minutes locked out, counted for all pairing at home together), revocation, `reset-2fa` for the gateway's user alone, and an audit line for each. Its store is `/var/lib/mulebox-gateway` under a system user of its own, run through sudo for one exact command, else `~/.mulebox/gateway` under the node's user, said as not protected. crates/mulebox-link: the device key and the QR code. Fingerprints get a short form for people (mulebox-tls), and hex moved to mulebox-common. The binaries workflow builds and packs all three Rust binaries.
- Twelve `remote.*` error codes with their fixes; contract schema 27 and the skill: an agent may list, read the status and revoke alone, while pairing and every 2FA code need the user. install.md has the one sudo step for the gateway's user, design.md the details decided (Pairing as built), agents.md and the README the commands.
- Device keys and pairing share client/owner_ssh.py for the owner's own requests to the node.

## 1.65.3 - 2026-12-06 - patch
- A review of the README, the skill and the setup docs against what mulebox does now (the user's ask). Every `mulebox` command and flag they show was checked against the real command line, and all exist. Fixed: the contract and the skill told agents `mulebox hold <node> -- <cmd>`, which 1.64.0 refuses for an agent without `--reason`; the contract (schema 26), the skill and agents.md now give it, with a rule on pausing when asked. The README now has pauses with who and why (steering, the dashboard's strip, `project paused`), mulebox's own key (machines and safety, security, `mulebox device`). The skill: a list item's broken indentation, and its line on `[mulebox.internal]` moved to where things go wrong.

## 1.65.2 - 2026-12-06 - patch
- M14.20 done on the deployed dashboard: an agent's pause in the strip with its session, dev machine, folder, reason and end, jobs naming it, a queued upgrade named with who sent it, and Resume from the page lifting it.

## 1.65.1 - 2026-12-06 - patch
- The strip of pauses did not show on the deployed dashboard: the live stream sent the queue without its pauses and replaced the first load's. The hub now sends them too, and a pause with no job behind it republishes the queue (it changes no job). Found on the real node with an agent's pause of a throwaway project.

## 1.65.0 - 2026-12-06 - minor
- A key of mulebox's own on the dev machine (M27.12): `mulebox setup`, or `mulebox device add` on a setup that exists, makes `~/.mulebox/keys/device` (ed25519, never overwritten) and adds it to the node's authorized_keys with a forced command, `mulebox ssh-gate --device <name>`, `restrict`, and forwarding to the dashboard's port only. From then on mulebox's requests, uploads, kept files and the dashboard's tunnel go over that key, which gives no shell; the owner's requests (node settings, draining or removing a node, answering a space request, upgrades) and setup keep the user's own login. `mulebox device list` and `remove` show and take off device keys; removing a line cuts that dev machine off.
- A `lan-device` role in coordinator/principal.py with every message type decided (design.md, A key of mulebox's own): jobs, reads, the line's and the projects' controls and holds yes; owner and worker messages no. A device's jobs carry its name as `client`, and it uploads and fetches only its own jobs. New error codes `device.key_refused` and `device.key_invalid`.
- The device key's settings live in `device.toml` beside client.toml, so an older mulebox on the same dev machine still reads its config; its ssh calls share a connection of their own, never the user's `ControlMaster` one. Worker and device lines share coordinator/authorized_keys.py.
- M27.12 done on the real node: check, wait, logs and the dashboard's tunnel went over the device key; a shell, another port, `-R` and owner requests were refused; taking its line off cut the dev machine off.
- Found there: with the device's line taken off, ssh offered the `IdentityFile` of the user's ssh config next and logged in with the shell key, so removing a device did not cut it off. Device calls now read no ssh config (`-F none`) and get the node's address, port, user, proxy and known hosts from `ssh -G` (common/device_ssh.py).
- The pauses of 1.64.0 keep working on it: `machine drain` asks who and why and goes over the owner's own login.

## 1.64.0 - 2026-12-06 - minor
- Pauses say who and why (M14.20, the user's ask, put first): an agent's upgrade stopped the whole node and the owner saw nothing. Every pause keeps a note: who (the agent and its session, found from its own environment by client/actor.py, never a token; the dev machine; the project it was run from), why, and when. `--reason` is required for an agent on `pause`, `machine drain`, `project pause` and `hold`. `setup --when-idle` names who and the version it upgrades to, `setup --queued` names who in the upgrade's line entry. coordinator/pauses.py lists every pause in force, whole-node stops first, also with nothing waiting; a waiting job's reason, `project paused` (`--json`) and `machine list` name who and why, and a pause from the dashboard is recorded as the dashboard with the viewer's address. Kept in `meta` beside each pause, no schema change; older clients' pauses read "by someone".
- The dashboard: a strip of pauses above the panels on every page, a pause mark in the Machines box, and a waiting row's full sentence (Fable's pick of design-system/pauses/, the owner's choice), with Resume asked twice for a project (a new route, resume only), a machine, a job and a hold; an upgrade says what it waits for. The skill, agents.md, install.md and design.md say how.
- A test of 1.61.0 named one of its cases by gzip bytes holding the current time, so parallel test workers could collect different names and the suite errored; it uses a fixed time and plain names now.

## 1.63.1 - 2026-12-06 - patch
- M27.3 done: CI's rust job passed on all four machines with mulebox-tls in the workspace, and the binaries workflow still built static Linux binaries with aws-lc-rs. Keeping the coordinator's keys under a user of their own moved to M27.6, the gateway.

## 1.63.0 - 2026-12-06 - minor
- The inner TLS of remote access (M27.3): crates/mulebox-tls, on rustls with the aws-lc-rs provider and rcgen. mulebox's own trust root (its name carries its fingerprint, so another root's certificate reads as an unknown issuer), certificates of 1 to 90 days by role (devices and nodes log in, the gateway serves, kept apart by extended key usage), keys named with their algorithm and written to new 0600 files only. Fixed settings: TLS 1.3, `X25519MLKEM768` the only key exchange, no resumption, tickets or early data, ALPN `mulebox-remote/1`, the gateway's key pinned beside the root. Tests run real handshakes in memory and assert each refusal's reason: a classical key exchange, another or a replaced root, the wrong gateway key, a device certificate serving, the gateway's logging in, an expired one, none at all, no ALPN; keys renewed mid-session.
- `mulebox doctor` says which key exchange ssh agrees on with the node and warns on a classical one, with a `KexAlgorithms` line built from what the local ssh knows; it changes no ssh setting. On a Mac, /etc/ssh/crypto.conf lists `ecdh-sha2-nistp256` first, so the dev machine was not post-quantum to its node although both ends could be.
- Sol's review: no way past the TLS checks; fixed a jump host's exchange read as the node's, a suggested line that OpenSSH 9.0 to 9.8 would refuse, and a certificate valid 5 minutes past its days.

## 1.62.5 - 2026-12-06 - patch
- Roadmap (the user's decisions, after asking Sol and Fable whether the LAN should move off SSH): M27.12, a key of mulebox's own on the dev machine, restricted by a forced command like a worker key, so mulebox's daily commands no longer run on a key that gives a shell, the user's own SSH untouched; M29, the LAN on mulebox's own protocol after M27, TLS over TCP rather than WebSocket, with SSH kept for administration and as the root of trust at home.

## 1.62.4 - 2026-12-06 - patch
- actions/setup-node 7.1.0 to 7.2.0 in ci.yml and release.yml, still pinned to a full commit: the first Dependabot pull request (#15), merged once its CI passed.

## 1.62.3 - 2026-12-06 - patch
- Remote access goes post-quantum where it counts (the user's decision; design.md, Post-quantum): the inner TLS requires the hybrid `X25519MLKEM768` key exchange against traffic recorded now and decrypted later; certificates stay Ed25519 for now with their algorithm named, so moving to ML-DSA is a re-pairing; the trust root can be rotated; `doctor` will warn on a classical SSH key exchange. Part of M27.3.

## 1.62.2 - 2026-12-06 - patch
- Versions (the user's decisions): one version for everything, the Python package and every Rust binary alike, and what parts say to each other versioned apart from it (AGENTS.md; design.md, Remote access through a relay, Versions): the relay's own protocol small and rarely changed, the inner protocol named in TLS's ALPN, features announced rather than assumed.
- Rust dependencies are checked in CI by cargo-deny (deny.toml): no RustSec advisory or yanked version, licenses that keep mulebox MIT, crates.io only. Dependabot opens grouped weekly pull requests for Cargo and the pinned Actions.
- Rust raised from 1.93.0 to 1.100.1, the current stable (rust-toolchain.toml, `rust-version` 1.100): cargo-deny needs 1.95 or newer.

## 1.62.1 - 2026-12-06 - patch
- M28.1 done: CI's rust job passed on Linux and macOS for x86 and ARM, and a run of the binaries workflow by hand gave four binaries that print their version and pass `gh attestation verify`.

## 1.62.0 - 2026-12-06 - minor
- Rust in the repository (M28.1): a Cargo workspace (Cargo.toml, rust-toolchain.toml on Rust 1.93.0) with crates/mulebox-common, which reads the version from VERSION when built so it stays in one place, and crates/mulebox-relay, `--version` only until the relay itself (M27.5). `unsafe` is forbidden and clippy's pedantic warnings fail CI. CI's new `rust` job runs fmt, clippy and the tests on Linux and macOS for x86 and ARM; .github/workflows/binaries.yml builds static Linux (musl) and macOS binaries for both chips with GitHub's build provenance, on a tag or by hand. The line-count check counts `.rs` and skips Cargo's `target/`. AGENTS.md, releasing.md and design.md say how. Not cargo-dist, which wants the version in Cargo.toml.

## 1.61.1 - 2026-12-06 - patch
- M27.2 run on the real node: an old worker key line got its worker's name at the coordinator's restart, and requests speaking for another worker, about a job it does not hold, from a client or for a shell were refused; a real second worker running jobs on 1.61.0 stays open.

## 1.61.0 - 2026-12-06 - minor
- Hardening before remote access (M27.2), LAN included. Every archive or file list from elsewhere is counted as it unpacks, entry by entry before it is read, and refused past 8 GiB, 500,000 entries or a 64 MiB list (common/unpack_limits.py): a small upload could unpack to more than the node's disk, or keep the delta rebuild hashing for hours. Used by the node's manifest and delta rebuild, the worker's extraction of a snapshot or toolchain, and `mulebox fetch`.
- A worker's key acts only as its worker (coordinator/principal.py, one check before any handler): its authorized_keys line now names it (`ssh-gate --worker <name>`), a `worker` field must be that name, and heartbeats, reports, logs, runner slots, upgrades, orders, snapshot downloads and kept files only for a job it holds. Before, a worker named itself in each message, so one key could claim or release as another node. The coordinator's service names old key lines at its start; the device role of M27 is listed in the same module, default-deny.

## 1.60.5 - 2026-12-06 - patch
- Remote access design note: the user took all seven open points as proposed, so it reads as decided and M27.1 is done.

## 1.60.4 - 2026-12-06 - patch
- Design note: Remote access through a relay (M27.1), for the user to read. The pieces (mulebox-relay on the VPS, mulebox-gateway under a user of its own on the coordinator's node, a remote entry checking every request again in Python, mulebox-link on the dev machine), who could attack and what they get, inner TLS 1.3 with a private trust root and pinned keys, pairing over the LAN's SSH, 2FA asked once, the allowlist per role, remote jobs in a container with no home network, away mode's two locks, what agents may do alone, the relay's 404s, speed, revocation, the audit log, the numbers and error codes; seven points left for the user.

## 1.60.3 - 2026-12-06 - patch
- AGENTS.md rule 6 allows a second address, mulebox's Homebrew tap `github.com/typerhack/homebrew-tap`, where docs say how to install it (the user's decision, for M28.2).

## 1.60.2 - 2026-12-06 - patch
- Roadmap: M28, mulebox in Rust piece by piece to 2.0 (the user's decision). The relay and gateway of M27 come first in Rust with rustls, then the client, coordinator, worker and dashboard server, each only once it matches the Python one; installs through Homebrew, an APT repository, PyPI wheels holding the binary and a shell installer, none of which needs Apple signing.

## 1.60.1 - 2026-12-06 - patch
- Roadmap: M27, remote access through a relay (the user's ask). SSH stays on the LAN and never goes through the relay; mulebox's own messages travel end to end between the dev machine and the coordinator under inner TLS 1.3 with mutual certificates, so the relay only moves ciphertext. Pairing and 2FA set up at home, asked once; away mode and the relay off by default; remote jobs always in a container; agents may lower exposure alone and ask the user to raise it. Decided after two reviews by Sol and Fable; the parking lot's SSH-through-the-relay plan is replaced.

## 1.60.0 - 2026-12-06 - minor
- A fresh start each day (the user's ask): the first time the coordinator's node is switched on in a day, the Recent, Passed and Failed tabs and `mulebox queue` start with no finished jobs, as yesterday's belong to History. A second boot the same day keeps the day's jobs, and a node up since before midnight shows the last 20 as before; one rule, "booted today, so only today's jobs" (coordinator/fresh_day.py, the boot time from common/boot.py, which worker/power_cut.py now reads its boot from too). The queue request applies it only with `fresh_day`, so a feedback draft's scrub still reads every name; the dashboard says "Nothing has finished today yet" and `mulebox queue` "Recent today". Jobs, results waiting for an agent and History are unchanged.

## 1.59.3 - 2026-12-03 - patch
- An agent in a sandbox reaches the node: where the user's ssh config shares one connection per host and the socket cannot be made (Codex keeps `~/.ssh` read-only; ssh then exits 255 after connecting, so every command read as an unreachable node), mulebox's ssh uses a connection of its own. Decided once per target and process from `ssh -G` and a throwaway socket in that folder (common/ssh_mux.py); where sharing works, it stays.

## 1.59.2 - 2026-12-03 - patch
- A job's log counts files deleted on the dev machine apart: "0 files changed, 3 deleted", where it said "0 files changed" and read like a node running old files (issue #14, from shop's agent). A job's own leftovers are not counted as deleted.

## 1.59.1 - 2026-12-03 - patch
- README: `fresh:` under Fast, and every picture retaken, as they showed the header before the logo of 1.57.0 (tools/screenshots.py, stand-in data).

## 1.59.0 - 2026-12-03 - minor
- `fresh:` in `.mulebox.yml`: generated paths every job starts without (M24.10, the user's ask). A branch keeps what git ignores between jobs, and a real Next.js 16 project's `.next/types` and `.next/dev/types` kept the types of a gone route, so the type check failed on code that no longer existed. The worker removes the listed paths before the job's files go in (through safepath, never through a link) and the log says so; the rest stays. The list travels in the job's env like the compose files, and needs `fresh-v1`, which workers report by themselves, as an older worker refuses the name. `mulebox init` adds the Next.js paths; contract schema 25 and the skill. From Sol's review: a link on the way to a path is not followed, and a folder a container's root locked is reclaimed rather than read as empty.

## 1.58.0 - 2026-12-02 - minor
- The logo button opens a window over the page in view, not a Logo page in place of the queue (the user's ask): a pick applies at once, Escape or Close goes back to the same page with the focus on the button. The `#/logo` route is gone (an old link shows the queue); the marks sit two to a row in the window.

## 1.57.3 - 2026-12-01 - patch
- The PyPI wheel holds the tab icons: 1.57.2 went out without `app/icons/`, as pyproject.toml's package data lists the dashboard's folders by name (a node set up with `mulebox setup` had them, as that wheel takes every file). A test ties the list to the build's folders, and the release workflow checks the wheel for an icon beside the page.

## 1.57.2 - 2026-12-01 - patch
- The tab icons carry the release in their address (`icons/c.svg?v=1.57.2`): a browser that had tried one of 1.57.0's broken icons kept showing a globe for it after the fix (seen on a node's own browser, where only the one logo never picked before showed), as Chrome remembers an icon that failed. The web build reads VERSION, so a new version builds the pages again before `mulebox setup` sends them.

## 1.57.1 - 2026-12-01 - patch
- The tab icons showed nowhere, a globe in Chrome and nothing in Firefox: each SVG began with a comment holding `--`, which XML forbids, so browsers refused the file. The comments are fixed (also in the mockups' SVGs), and a test parses every tab icon.
- Picking a logo replaces the icon links rather than changing their href, which browsers may ignore.

## 1.57.0 - 2026-12-01 - minor
- A logo, the user's ask: four marks made by Fable (docs/design-system/logo/), and the user picked C, Shoe gauge, a mule's shoe drawn as a gauge with the load in teal. The other three (Ears, Pack m, Pack mule) stay as choices: a Logo page (`#/logo`, from a button beside the theme switch) shows all four like the mockups, and the pick is kept per browser like the theme.
- The mark sits beside the name in the header, and the browser tab and a home screen show it (`web/public/icons/`, an SVG per mark that follows the browser's colour scheme and a 180 px PNG). The sign-in page loads the default's icon, now public on the LAN listener with the fonts.
- `web/node_modules`, a link to itself committed by mistake in 1.54.6, is out of git, and `.gitignore` leaves out a link of that name too.
- docs/design-system.md, Logo; README; docs/phases.md, M14.18.

## 1.56.0 - 2026-12-01 - minor
- `mulebox skill status` speaks in versions, the user's ask: this mulebox's version and how it was installed, the latest release from PyPI (asked only by this command; offline it says so) with the upgrade command when yours is older, and each skill copy's version with `mulebox skill update` (or ask your agent) when it is behind. It printed only "contract schema 24" and "current".
- Each skill copy mulebox writes ends with a line naming the mulebox that wrote it, left out when copies are compared. `--json` adds `version`, `latest_release`, `installed` and each copy's `version`.

## 1.55.2 - 2026-12-01 - patch
- docs/phases.md: M26.2, the agent trials of the new features, done.

## 1.55.1 - 2026-12-01 - patch
From a second agent trial on 1.55.0 (it needed nothing beyond the skill and the contract):
- Kept files are only those the job wrote or changed: a report an earlier run left in the node's branch folder came back as this job's. Such a file is named as left out, "from an earlier run".
- `mulebox fetch` lists the files that arrived (up to 10).
- The skill: start detached when a tool may move a long command to the background or stop it, the end object of a sharded `--json`, and what to do when `mulebox contract` fails on the file.

## 1.55.0 - 2026-12-01 - minor
From a review of today's work by Sol, and two agent trials of the skill (a Claude agent, and Codex
reading SKILL.md), each given a throwaway project and user-style requests:
- Shards: the group's exit code is judged from the shards' results, so a command that exits 5 or 8 itself still counts as its own failure; a shard's notices (place in line, check-in, stuck, lost connection) reach the dev machine as they come, named after it, where they were dropped; a sharded check is never answered from an earlier result, as a reused job stayed in its old group and `wait`, `cancel` and `fetch` of the new one missed it (the coordinator ignores `reuse` on a group's submit); `check --shard <name>` runs in the shard's own folder, so `--from-stage` reads what the kept containers mount; `logs <group> --follow` and `--summary` work; a group listing a path for a shard is refused before `fetch` writes anywhere; against an older coordinator `--detach` prints the jobs' ids, not a group id nothing can use.
- `toolchain:` refuses a name no job installs (such as `python`) when `.mulebox.yml` is read; `doctor` had said a job would install it, and the job exited 5.
- The skill shows the YAML for `shards:` and `keep:`, which both agents had found only in docs/agents.md, says what a sharded check prints and that it always runs, and names the toolchains that install themselves.

## 1.54.6 - 2026-12-01 - patch
- README: screenshots of holds and of a job's kept files, from the stand-in data (tools/screenshots.py `holds-dark`, `files-light`).

## 1.54.5 - 2026-12-01 - patch
- Released 1.54.4 to PyPI with the first signed tag, `v1.54.4`, verified on GitHub; M6.6 done.

## 1.54.4 - 2026-12-01 - patch
- README: shards, holds and kept files on the dashboard, `--shard`.

## 1.54.3 - 2026-12-01 - patch
- docs/releasing.md: tag with `TZ=UTC`, as a signing test showed a local time zone in the tag's date.

## 1.54.2 - 2026-12-01 - patch
- Release tags are signed from the next release on (M6.6): `.github/allowed_signers` with the release key, docs/releasing.md says how to sign, check and set it up.

## 1.54.1 - 2026-12-01 - patch
- `mulebox hold` sends the dev machine's name, so the dashboard's hold card and row say who holds a node; it read "hold". Found in the M14.16 drill.
- docs/phases.md: M14.16 and M14.17 done on the deployed dashboard.

## 1.54.0 - 2026-12-01 - minor
M14.16 and M14.17, the user's picks of the mockups (design-system/holds/, files/):
- Holds on the dashboard: a waiting hold is a row in the line with its moves; a held node shows a card where its jobs run, with holder, how much it takes and the time left, and its held slots hatched in the Machines box; Release in the card's menu asks twice, "Keep hold" first, and goes through `POST /api/jobs/<id>/release`, recorded as `mulebox release` records it. A machine's `free_slots` now leaves out held slots.
- Kept files on the dashboard: a paperclip and count on finished rows (also `files` in `mulebox history --json`), and a Files panel on the job's page with each `keep:` entry, what was left out, the expiry and a download of the pack (`GET /api/jobs/<id>/files.tar.gz`, read-only, no symlink followed).
- Stand-in scene `holds`; interfaces-m2.md, design.md and design-system.md.

## 1.53.2 - 2026-12-01 - patch
- docs/phases.md: M24.5 done on the real node.

## 1.53.1 - 2026-12-01 - patch
- Mockups for M14.16 (docs/design-system/holds/) and M14.17 (docs/design-system/files/), three options each by Fable; the user picked holds A with B's hatched slots, and the Files panel of B with A's row hint.

## 1.53.0 - 2026-12-01 - minor
M24.5, one job across slots (docs/design.md, One job across slots):
- `shards:` on a job in `.mulebox.yml`: 2 to 16 named commands in place of `run` (common/shards.py).
- `mulebox check <job>` sends one job per shard, `<job>:<shard>`, with one upload and a group id, follows them all at once, prints each shard's log in one block as it ends, and gives one result: the first failing shard's exit code, else the worst of mulebox's codes; a line per shard, the summed tests, each failed shard's summary, `shards` in `--json` (client/shards.py, shard_result.py, send_job.py).
- `--detach` prints the group id; `wait`, `status`, `logs`, `cancel` and `fetch` take it (client/shard_commands.py, the `group` request). `mulebox check <job> --shard <name>` runs one shard alone.
- Coordinator: `jobs.group_id` and `jobs.folder` (schema 38); one job per folder, not per branch, so a branch's shards run at once; a shard's own folder only on a worker of 1.53 or later (coordinator/groups.py).
- Node: a shard after the first runs in `trees/<branch>@<shard>`, with its own remembered setup, kept, slimmed, reset and removed with its branch (common/branch_folder.py, worker/project_home.py, storage_rules.py, project_work.py).
- Contract schema 24, the skill, docs/agents.md (1e) and interfaces-m1.md.

## 1.52.4 - 2026-12-01 - patch
- docs/design.md: One job across slots, the design note for M24.5 with the user's decisions (named groups, a folder per extra shard, every shard run to its end).

## 1.52.3 - 2026-12-01 - patch
- docs/phases.md: M6.6 signed release tags, M14.16 holds and M14.17 kept files on the dashboard, the user's asks.

## 1.52.2 - 2026-11-26 - patch
- docs/phases.md: M26.1 done on the real node.

## 1.52.1 - 2026-11-26 - patch
- A notice in a `--json` end object keeps its own `kind` (`finished_away`, `question`, ...); the coordinator's data is under `data`, where a job's `kind` had overwritten it. Found in the M26.1 drill.

## 1.52.0 - 2026-11-26 - minor
M26.1, the rest of the agent review:
- `mulebox history`: finished jobs, newest first, this project's unless `--all`, with the dashboard History page's filters and `--json` (coordinator/history_api.py, history_query.py moved there; the `history` request).
- `--json` on `check`, `run`, `wait`, `cancel`, `ok`, `fetch`, `hold` and `logs`: output on stderr, one end object on stdout with `exit`, `notices` (kind and text) and the job's result, `summary` included (client/json_end.py).
- The `finished` event has `tests`, `keep` and `files` when the job has them.
- Every fix that undoes an owner's choice starts "for the owner:" (a paused job or project, a drained node, dev mode, cleaning storage).
- `mulebox machine list --json`; `doctor` names a node that drains, is in dev mode or rests.
- Contract schema 23, the skill and docs/agents.md.

## 1.51.0 - 2026-11-26 - minor
From a review of how well agents can find and use each feature:
- `mulebox queue --json`: every running and waiting job with its place and why it waits.
- Contract schema 22: the commands the skill names (`ok`, `machine list`, `machine check`, `usage`, `storage ask`, `release`, `init`, `skill update`) and `queue --json`; ways to wait (written, never shown before); per job its `tests`, `size` and `keep`, and the project's `os`, `isolation` and `github_status`; rules that the owner's controls and fixes that undo the owner's choices are for the user, and that `[mulebox.internal]` is mulebox's fault.
- The skill: what `--take` really does, how a hold ends and `mulebox release`, isolation and `github_status`, the owner's controls; docs/agents.md the same, with `storage ask` and dev mode in its table.

## 1.50.3 - 2026-11-26 - patch
- README: errors with a code and a fix, power cuts, upgrades on trial, `--keep`; every picture retaken on 1.50 (tools/screenshots.py).

## 1.50.2 - 2026-11-26 - patch
- A waiting hold of some slots says "once its slots are free" (coordinator/views.py).
- docs/phases.md: M23.10 done on the real node.

## 1.50.1 - 2026-11-26 - patch
- `mulebox hold <node> --slots 1` took the options after the node as its command: only what follows `--` is the command now, and options go anywhere (client/hold.py). Found in the drill on the node, before any held command ran.
- A job waiting behind a hold says so, naming it and when it ends, where it said the machines were busy (coordinator/node_hold.py `in_the_way`, views.py).

## 1.50.0 - 2026-11-26 - minor
- Holding a node (M23.10; design.md, Holding a node, the user's decisions): `mulebox hold <node> [-- <cmd>]` waits in line like a job, then holds the whole node or `--slots N` for the command, or until Ctrl-C or `mulebox release <id>`; `--next` goes first, `--for` caps it (2 h, at most 24 h), and 2 minutes without the dev machine end it (client/hold.py).
- On the coordinator a hold is a row of kind `hold` pinned to its node (coordinator/node_hold.py, schema 37 `jobs.hold_slots`); its slots count as taken for jobs, GitHub runs and upgrades (queue.held_slots), a worker restart leaves it, and `mulebox cancel` lets go of it.
- Contract schema 21 and the skill: agents hold a node only when their user asks. README, agents.md, interfaces-m1.md.

## 1.49.1 - 2026-11-26 - patch
- Going back names the venv as well as the version, as a broken build can carry the same version (machine/venv.sh); found in the drill on the node.
- docs/phases.md: M23.7 done on the real node.

## 1.49.0 - 2026-11-26 - minor
- Upgrades on trial (M23.7; design.md, Upgrades on trial): after an upgrade restarts the services, `mulebox service trial` watches them for 60 s (`MULEBOX_TRIAL_S`); each must stay the same run (systemd's invocation id, launchd's pid: `Manager.instance`), and the worker must reach its coordinator with the new version (services/trial.py).
- The worker writes `<staging>/worker-state/contact` after its first reply that is no error (worker/contact.py).
- From the venv swap on, any failure, a failed trial included, swaps the venv link back to the version before and runs its own `mulebox service install`; the installer exits 1 with the reason (machine/venv.sh roll_back, install.sh undo_on_failure). A first install has no trial.
- docs/install.md, Upgrade: the trial and going back.

## 1.48.2 - 2026-11-26 - patch
- docs/phases.md: M24.3 done: the node's retention code removed a real pack after `files_days`, on a copy of its store.

## 1.48.1 - 2026-11-26 - patch
- `mulebox fetch -o` to a folder that cannot be made says so with a fix, where it gave an internal error (client/fetch.py); found in the drill on the node.
- docs/phases.md: M24.3 run on the real node.

## 1.48.0 - 2026-11-26 - minor
- Files back (M24.3; design.md, Files back): `keep:` in `.mulebox.yml`, for the project or one job, and `--keep <path>` on `check` and `run` name files, folders and `*`/`**` patterns to bring back (common/keep_files.py).
- The worker gathers them once the command ran, on every outcome, without following a link, smallest first up to the node's `keep_files_max` (200MB, a node setting), names what it left out, and sends the pack to the coordinator before the job's result, again after a lost link (worker/files_out.py, agent_files.py).
- The coordinator keeps a pack at `<staging>/files/<job>.tar.gz` for `files_days` (7, in `[retention]`) and hands it out once the job ended (coordinator/files.py, schema 36); a worker key may run `rpc-upload-files` and nothing more.
- `mulebox fetch <job-id>` unpacks them safely into `.mulebox/files/<job-id>/` in the project, made with a `.gitignore` of `*`, or `<dir>/<job-id>/` with `-o`, replacing an earlier fetch of that job only (client/fetch.py). A job's end and its failure summary say what was kept and give the command; `job.no_files` when there is nothing.
- The snapshot unpacker moved to common/archive.py, as the dev machine unpacks with it too.
- Contract schema 20 and the skill; docs/agents.md 1d, README, install.md, interfaces.

## 1.47.1 - 2026-11-26 - patch
- docs/design.md: design note for files back (M24.3), with the user's decisions; its done-when in docs/phases.md.

## 1.47.0 - 2026-11-26 - minor
- Sudden power loss (M23.12; design.md, Sudden power loss): what a node does when the power comes back.
- The coordinator's store commits with `synchronous = FULL`, so a cut never takes back a job or a result it answered, about 6 ms a commit on the node; the test suite runs with NORMAL (coordinator/store.py, tests/conftest.py).
- The worker records the boot it runs in and removes the record on a clean stop; found with another boot at its next start, it forgets every remembered `setup` and `install`, as what they wrote may not have reached the disk (worker/power_cut.py).
- A branch folder git cannot use after a cut is made again, then the whole project folder if needed, said in the job's log (worker/project_repair.py).
- Files written in place sync their folder after the rename (common/safefile.py); `node-offers` writes node.toml through the same writer (worker/node_file.py).
- An upgrade builds a venv of its own under `~/.mulebox/venvs/` and swaps the `~/.mulebox/venv` link with one rename; the one before stays, older ones go (machine/venv.sh, sourced by install.sh, the user's choice).
- docs/install.md: Power cuts (firmware setting, linger, what happens after), and the new venv layout.

## 1.46.1 - 2026-11-26 - patch
- A waiting rerun says it waits for the node that keeps its containers, where it said "sent with --on", which the agent never typed (coordinator/views.py).
- The rerun's log line names only the stages the job has and skips: it named `install` for a project with none (worker/rerun.py).
- docs/phases.md: M24.2 done on the real node: a rerun from `command` in the kept containers, the fallback after a compose change, and the expiry.

## 1.46.0 - 2026-11-26 - minor
- Rerun from the failed stage (M24.2; design.md, Rerun from the failed stage). A compose job that failed or timed out in `install`, `setup` or its command keeps its containers, network, ports and job folder for `keep_failed_min` minutes (15, a node setting, 0 for none), holding no slot (worker/kept.py, agent_kept.py). A node keeps at most one per slot, and removes a kept job when its time is up, when another job of the branch starts, and on a restart (the startup sweep).
- `mulebox check --from-stage install|setup|command` (and `mulebox run --from-stage`) takes over the last kept job of the project, job and branch, on its node: images and services are skipped, and the stages before the one asked (worker/rerun.py). When nothing is kept, the node is offline, or the compose files, a Dockerfile, a lockfile, `setup`, `install`, the toolchain or env changed, or a kept container stopped, it runs from the start and says why.
- The coordinator learns what is kept from each result, claim and heartbeat (`kept`, `workers.kept`), and a rerun's `from_stage` and `reuses` are kept on the job (schema 35; coordinator/kept.py, rerun.py). Kept memory counts as used room for a sized job only, so a job with no size is never held back by it. A rerun does not count towards `usual`, is not given back to a later plain `check`, and posts no GitHub status.
- A kept failure's summary says how long it is kept and gives the rerun command; `status` has `kept_on` and `kept_until`. Contract schema 19 and the skill teach it. Docs: README.md, design.md, agents.md (section 1c), interfaces-m1.md, install.md, phases.md.
- agent.py's `_prepare` moved to agent_skip.py, beside the project folder's other steps, to keep agent.py under 300 lines. docs/agents.md: the exit 8 row points to section 1b.

## 1.45.3 - 2026-11-26 - patch
- docs/design.md: Rerun from the failed stage (M24.2), with the user's decisions: a failed compose job's containers kept `keep_failed_min` (15) minutes with no slot but their memory counted as room, `mulebox check --from-stage <stage>` only on request, and a full run with a note when the skipped stages would not hold. docs/phases.md names its done-when.

## 1.45.2 - 2026-11-26 - patch
- docs/phases.md: M24.9 done on the real node, upgraded to 1.45.1: a missing toolchain exits 5 with `[toolchain.failed]` and its fix in the summary, and a broken node.toml prints `node.config` and its fix.

## 1.45.1 - 2026-11-26 - patch
- docs/phases.md: M24.9 waits for the node, which lost power before its upgrade to 1.45; it runs 1.44.1 until then.

## 1.45.0 - 2026-11-26 - minor
- The node's errors say their code and a fix too (M24.9, the user's ask: what M24.7 left for later). The printer moved to common/error_report.py, and every node command uses it: `rpc` and `coordinator serve`, `worker serve`, `toolchain`, `service`, `runner`, `dashboard serve` and its LAN commands. Node-side error classes name their codes (Docker, toolchains, Xcode, simulators, workspace, executor, downloads, services, runners, GitHub, hooks, safe paths).
- A job that could not start (exit 5) ends its log with `mulebox: the job could not start: [<code>] ...` and `mulebox: fix: ...` (common/start_note.py); the failure summary keeps both lines, and the stage's failing line stays the failure, not the fix.
- The runner hooks and the guard write their failures into the job's log on GitHub the same way (`hook.timeout`, `hook.refused` with the coordinator's own code, `hook.ended`, `runner.refused_run`).
- A node config and a client config mark their errors `node.config` and `config.client` whatever the file is called. 57 codes in all; docs/agents.md's table follows. Docs: design.md, agents.md, phases.md.

## 1.44.1 - 2026-11-26 - patch
- A job id of the wrong shape is `job.not_found`, with `mulebox queue` as its fix: in the drill it read `request.invalid`, whose `--help` fix does not help.
- docs/phases.md: M24.7 done, through the real CLI on the real node (a missing `.mulebox.yml`, an unknown job id, `--on` an unknown node, a node out of reach, and `--json`).

## 1.44.0 - 2026-11-26 - minor
- Every error says its code and a fix (M24.7; design.md, Errors with a code and a fix, the user's decisions): `mulebox: error [node.unreachable]: ...` then `mulebox: fix: ...` on stderr, and with `--json` also `{"error": {"code", "message", "fix", "exit"}}` on stdout. Exit codes are unchanged.
- One table, common/error_codes.py: 26 dotted codes, each with its exit code, meaning and default fix. `MuleboxError` takes `error_code=` and `fix=`, each error class names its code, and closer ones are given where they are raised (not a git worktree, no commit yet, worktree too large, unknown job, unknown node, a size no node can give, a node too old).
- The node's `error` replies keep their wire `code` and add `error_code` and `fix`; a client reads a reply from an older node by its wire code. `client/errors_out.py` prints every command's errors, through `guarded`; an error mulebox did not expect is `mulebox.internal` with a way to report it (its trace with MULEBOX_DEBUG=1), where it printed a trace before.
- `mulebox contract` lists the codes (`errors`, schema 18) and a rule to do the fix first; the skill teaches it; docs/agents.md has the table, tied to the code by a test. Docs: design.md, agents.md, interfaces-m1.md, phases.md.

## 1.43.0 - 2026-11-26 - minor
- The out-of-step strip no longer reads a dev machine as behind after an upgrade with no job sent since: every request a dev machine sends now says its mulebox, skill state and install (`dev_machine`, client/dev_machine.py), not only `submit`. Seen on the real dashboard: the dev machine read as 1.42.2 for a day while it ran 1.42.4, as 1.42.3 and 1.42.4 were docs only and sent no job. The coordinator takes the field off the body before handling, writes it only when it changed or every 10 minutes, and ignores a bad one rather than refusing the request; an older coordinator ignores it.
- The strip's fix names the upgrade for how the dev machine installed mulebox: `git pull` for a checkout, pipx or uv, else both (`clients.install`, schema 34; common/upgrade.py `kind` and `for_kind`). Before, it always said pipx, wrong for a checkout.
- Docs: interfaces-m1.md, interfaces-m2.md.

## 1.42.4 - 2026-11-25 - patch
- docs/releasing.md: the web checks `mulebox check` does not run (`npm run lint` with its class check, types, tests), and why the `macos` job runs on GitHub's machines and what to do when GitHub gives it none.

## 1.42.3 - 2026-11-25 - patch
- README: a node that rests, with two new pictures from the stand-in (resting-dark: the strip, the box and the waiting jobs; health-tab-light: the Health tab), taken by tools/screenshots.py.
- The Health tab's check rows use flex, not an arbitrary grid column: CI's class check (`npm run lint`) refused `grid-cols-[auto_1fr]` from 1.42.0.

## 1.42.2 - 2026-11-25 - patch
- Tests: the worker loop's tests no longer run the machine's own health checks (tests/worker/conftest.py). On GitHub's macOS machines, which have no Docker, the Docker check could finish before the first claim and withhold `docker`, failing a claim test since 1.41.0.

## 1.42.1 - 2026-11-25 - patch
- A node checks itself at once when its `min_free` changes: in the drill on the real node, a floor set from afar waited for the next 5-minute check. And a report's `ran` now shows only once its check is taken, as `checked_at` does (it raced the first claim).
- docs/phases.md: M23.5 done. On the deployed dashboard in the browser, the node rested with `min_free` above its free space: the strip in red with its fix, the box `Resting` with no slot free, a waiting job saying "resting: low disk"; with the floor put back, Check now on the strip let the job run.

## 1.42.0 - 2026-11-25 - minor
- A node that rests, on the dashboard (M23.5, part 2; the user's pick of design-system/resting/, Fable's mix): the strip says each node's problem once, with its fix, since when, Check now and Open Storage for disk, red while a node rests; an amber line for a disk under 10% free (or 10 GB). The Machines box and lanes show `Resting` with a bed, a triangle beside a node that holds back Docker or Xcode; the Machines page a second row under it, its withheld tags struck out; a waiting job says which node holds it and "back in line once". A Health tab in the node's settings window lists every check and sets `min_free`.
- The API behind it: a machine row has `state: resting`, `health` and its disk; a worker's report adds `ran`, `checked_at`, `next_at` and `min_free` (common/node_health.py); a waiting job `held_by` and `retries`; `POST /api/machines/<name>/control` takes `check`; the settings window offers `min_free`. Fixed on the way: the Machines box counted a resting node's slots as free.
- The stand-in's `resting` scene (web/dev/resting.ts); the mockups in docs/design-system/resting/. Docs: design.md, interfaces-m2.md.

## 1.41.1 - 2026-11-25 - patch
- docs/phases.md: M23.5 part 1 seen on the real node: a rest for disk from `min_free` set from afar, a job waiting with the reason and the fix, and `mulebox machine check` letting it run at once after the fix.

## 1.41.0 - 2026-11-25 - minor
- A node that rests (M23.5, part 1; docs/design.md, A node that rests): each worker checks itself at its start, every 5 minutes, every minute while a check fails, and at once after a job could not start (worker/health.py, agent_health.py): free space under `min_free`, writable roots, `git`, systemd's user manager where jobs run as its units, Docker where offered, Xcode where offered. While a whole-node check fails it claims with no free slot and takes nothing, whatever coordinator it has; a failing Docker or Xcode check only withholds those capabilities. Three jobs of two or more projects in a row that could not start within 15 minutes rest it for 10, then it takes one job at a time until one starts its command.
- A job that could not start, judged by the check that follows: when that check fails, its result says `node_fault`, and the coordinator puts it back in line once (`jobs.retries`), with a line in its log, its log going on at `log_offset`, for a worker of 1.41 or later only (coordinator/health.py). A worker cannot ask for that move: the coordinator makes it, for this reason only.
- The coordinator keeps each worker's `health` (schema 33), still counts a withheld capability at submit, leaves a resting node out of node choice, and a waiting job's reason names each node's fault and its fix. `mulebox machine list` shows `resting` or `no docker`, with the fix under the table; `mulebox machine check <name>` has the node check now and shows the answer.
- Disk: agents are warned from under 10% free, or 10 GB on a small disk (common/disk.py); the sweep runs at once just before a rest for disk. `min_free` (5 GB) is a node setting, also from afar (`mulebox machine config --min-free`).
- Moved: a job's project folder preparation from worker/agent.py to agent_skip.py, to keep agent.py under 300 lines. Docs: design.md, install.md, agents.md, troubleshooting.md, interfaces-m1.md, README, the skill.

## 1.40.3 - 2026-11-25 - patch
- docs/design.md: design note for M23.5, A node that rests, with the user's decisions (a job back in line once, Docker or Xcode withheld alone, a 5 GB floor and a warning at 10% free, a streak backstop, a fix for the agent on every rest). docs/phases.md: M23.5 started.

## 1.40.2 - 2026-11-25 - patch
- docs/phases.md: M25.8 done. A keep and two cleanups run from the Storage page of the deployed dashboard reached the node: kept folders held, then removed once the mark was dropped.

## 1.40.1 - 2026-11-25 - patch
- docs/phases.md: M23.11 done. On the node a second CI run waited on no cache in its setup steps, pip installed in 2 to 5 s and npm ci in 29 s from the places' own caches.

## 1.40.0 - 2026-11-25 - minor
- CI on the node installs its packages from the node (roadmap M23.11): an isolated runner place keeps npm's and pip's download caches in its own tool cache volume (`npm_config_cache` and `PIP_CACHE_DIR` under `/opt/hostedtoolcache/_packages`, runners/place_container.py), so they last from job to job with no image change. ci.yml uses GitHub's cache storage (`cache: pip`, `cache: npm`) only on GitHub's own machines, as a restore over the node's slow link stalled for minutes. With tests; docs/install.md.
- docs/phases.md: M25.9 done (the node's projects held about 2 GB today, and its free space stayed at 116 to 121 GB every day since 2026-11-16); M25.8's keep mark and a folder in use were seen held back on the node, with a throwaway project, removed after.

## 1.39.1 - 2026-11-25 - patch
- README: a section on what jobs really use and job sizes, with two new pictures, the Usage page (`usage-dark.png`) and the Room for you panel (`owner-room-light.png`); the Machines and Usage pages and the owner's room in the feature lists. `node-settings-dark.png` taken again. The stand-in data gives build-1, the dashboard's host, 2 cores and 4 GB kept for its owner (web/dev/settings.ts), and tools/screenshots.py takes the two new pictures.

## 1.39.0 - 2026-11-25 - minor
- The node settings window shows and sets the room a node keeps for its owner: a "Room for you" panel on the Jobs tab (option A of design-system/owner-room/, Fable's pick, taken by the user), with "Cores kept" and "Memory kept", each with Suggested (nothing kept), Yours (whole cores, whole GB, and what jobs with a size share) and Runs with, unsaved and pending like every setting (web/src/features/machines/OwnerRoom.tsx). Shown only for a node that reports `keep_cores` (1.38 and later). The window's `choices` give `keep_memory.max_gb`, the node's memory in whole GB. With component tests; the mockups are kept in docs/design-system/owner-room/.

## 1.38.2 - 2026-11-25 - patch
- docs/phases.md: M23.8 done. A busy job's card on the node read at most 5.70 cores, and `mulebox usage` gave its peak as 5.7 cores in the same stage.

## 1.38.1 - 2026-11-25 - patch
- A job that would fit but waits behind a bigger one its node keeps room for said "the machines are busy"; it now says "waiting for room: <node> keeps its room for <job> ahead of it, which needs 5 cores" (coordinator/sizes.py), and one core is "1 core", with a test. Found in the drill that closed M23.2 on the real node (docs/phases.md).

## 1.38.0 - 2026-11-25 - minor
- Job sizes (M23.2, docs/design.md, Job sizes; placement only and room for the owner are the user's decisions): `size: {cores: 4, memory: 6GB}` in `.mulebox.yml`, for all jobs or per job (common/job_size.py, config_jobs.py). A node shares its cores and memory, less `keep_cores` and `keep_memory` kept for its owner, among the jobs it runs; `slots` stays the most at once. A job with no size, and a part left out, counts as one slot's share, so nothing changes until a project declares one. Kept in `jobs.size` (schema 32).
- The claim (coordinator/sizes.py, queue.py): a node takes a job only where its size fits; the first job in line it could take but has no room for keeps that room, so small jobs cannot starve it; a job too big for that node ever is passed over for a bigger one. A size no node can give is refused at submit (exit 4) with each node's budget; a job held back by its size says "waiting for room" with what is free.
- `keep_cores` and `keep_memory` (0 by default) in node.toml, applied live and set from afar: `mulebox machine config <node> --keep-cores 2 --keep-memory 4GB`, `/api/machines/<name>/settings`. The settings window does not show them yet.
- GitHub runs: a runner's size in its `.mulebox-runner.json`, from `runner register|add --cores --memory` or `mulebox runner size <runner>`, sent by the job-started hook with each reservation (runners/runner_size.py); a reservation is granted only where its size fits.
- `mulebox doctor` warns, after 3 measured runs, when a job used more than its size asks or asks for over twice what it used (client/doctor_sizes.py). Docs: agents.md, install.md, README, interfaces, the skill.

## 1.37.3 - 2026-11-25 - patch
- Fix: an isolated runner place asked GitHub's API for the latest runner release, with no token, on every start; a day of deploys and the retries of failed rounds used up GitHub's 60 requests an hour for the node's address, every round then failed with "rate limit exceeded", and this repository's CI sat queued with both places offline (seen after the 1.37.2 push). The version is now kept per node in `<cache>/actions-runner/latest.json`, asked again once a day, and the last known one is used when GitHub does not answer; with none kept, the newest place image built on the node stands in (runners/runner_version.py, place_image.newest_built), with tests. docs/install.md says so.

## 1.37.2 - 2026-11-25 - patch
- The usage of agent jobs measured by 1.36.0 and 1.37.0 is dropped (schema 31), as their meter added a new container's whole past CPU into one reading; a job read 10.9 cores on an 8-core node and its median stayed above the node. GitHub runs' usage is kept: their meter never did this. With a test.
- The header on a phone: the gap between the views is `--space-2` and the Storage count a dot (its number in its label and title), so the six views stay on one line at 390px with a count; before, Usage wrapped onto a second line and the sticky header grew to about 136px. docs/design-system.md says so.

## 1.37.1 - 2026-11-25 - patch
- Fix: a compose container seen for the first time added all the CPU of its life so far into one 10 s reading, so a real job read a peak of 10.9 cores on an 8-core node and its card jumped the same way. Its CPU now counts from its second reading, as a GitHub runner's containers already did; it still counts as activity (worker/job_meter.py, with a test).
- The Usage page on real data: jobs with no measured run (all runs before 1.36.0, and those of a removed node) are folded into one line per node after the measured ones, and nodes with measured jobs come first; before, 12 unmeasured jobs of a removed node came first and the real node's rows were 8000 px down.

## 1.37.0 - 2026-11-25 - minor
- Job usage on the dashboard (M23.8, the user's picks of design-system/usage/: option A's page, option B's lines on a job's page). A Usage page after Storage in the header: a row per project and job by node, heaviest first, cores and memory as bars on the node's own scale (usual peak solid, highest pale, a tick at the size that fits every run); passed or all runs. On a job's page each peak is a line under the stage it came in, the average the panel's last line, and a running job's Cores meter has a tick at its peak so far, read from `/api/usage/<id>` every 10 s (web/src/features/usage/, features/job/UsageLines.tsx).
- Design system: `--meter-fill-soft`, usage bars as a measurement (no warning colour), the ink tick, four icons, and the header wrapping to a second line on a narrow screen.
- `/api/usage/<id>` gives `usage: {}` for a run not measured, as `status` does.
- docs/design.md: Job sizes (M23.2), the design note, with the user's decisions: a size places a job and caps nothing, and a node keeps `keep_cores` and `keep_memory` for its owner.

## 1.36.0 - 2026-11-25 - minor
- Job usage (M23.8, docs/design.md, Job usage; the user's decisions: GitHub runs too, and the dashboard now): every job and GitHub run keeps its peak cores (the busiest 10 s), its peak memory (the working set of its own processes and compose services), the stage or step of each, and its CPU seconds. The worker's and the runner supervisor's meters keep them (common/usage.py, worker/job_meter.py, runners/runner_meter.py, on Linux and macOS) and send them as `usage` with heartbeats and the result; the coordinator keeps them in `jobs.usage` (schema 30).
- `mulebox usage`: per project and job over its last 20 passed runs, the median and highest peaks and the size that would have fitted every run (whole cores, memory in 0.5 GB steps), with the machines' sizes; `mulebox usage <job-id>` for one run, and a usage line in `mulebox status` (coordinator/usage_report.py, usage_api.py, client/usage_commands.py). `/api/usage` and `/api/usage/<job_id>` give the same to the dashboard; its view comes from mockups the user picks.

## 1.35.5 - 2026-11-16 - patch
- docs/phases.md, parking lot: remote access while away (a VPS as a connector, wstunnel or Headscale, the dashboard behind a client certificate) and waking a node (BIOS power restore, an ESP32 with a W5500 on a cable to the node), from the user's research.

## 1.35.4 - 2026-11-16 - patch
- docs/phases.md: M23.12, sudden power loss on a node (the user's ask: power cuts are common there), with what the node must do when the power returns and the drill that closes it.

## 1.35.3 - 2026-11-15 - patch
- docs/phases.md: M24.1 done, with the drill on the real node (a pass, fewer, fewer with a reason, none) and the deployed dashboard showing an exit 8 and an underlined summary line.

## 1.35.2 - 2026-11-15 - patch
- README: a running job that looks stuck, judged on its evidence, with a picture; proof that tests ran (exit 8, `--fewer-tests`, `tests: false`) in the agent features, exit codes and commands, with pictures of the counts in the Jobs box and of a job's page; `run --bare` and `--take` in the commands.
- tools/screenshots.py: three new pictures (`stuck-dark`, `tests-light`, `tests-job-dark`), and every picture taken again on 1.35.2.

## 1.35.1 - 2026-11-15 - patch
- Fix: a project order (`project reset`, `clean`, Run now) went out on a GitHub runner slot's heartbeat, whose reply the runner supervisor never reads, so it was marked taken and never ran; the command waited 5 minutes and said the node did not answer. Seen on the node with a CI run holding a slot. Orders now go only on the worker's claims and its own jobs' heartbeats (coordinator/worker_api.py), with a test that failed before.
- A node that does not answer an order is told plainly: it did not answer in 5 minutes, try again, and where to see its version; before, it blamed a mulebox older than 1.22.0 on a node running 1.34.0.
- The end line of a run allowed with fewer tests reads "allowed with fewer than the last pass on main (40 tests): <why>".

## 1.35.0 - 2026-11-15 - minor
- The tests a job ran, on the dashboard (M24.1, option B of design-system/tests/, the user's pick). A finished row in the Failed, Passed and Recent tabs and in History shows its count as a quiet number ("3675 tests", "+12" when the suite grew); fewer tests, no tests and a drop the agent allowed add a line in words under the job's name, the allowed one with the agent's reason; an ordinary failure keeps its count and adds nothing (`web/src/lib/tests.ts`, `features/jobs/TestsBits.tsx`, `DoneList.tsx`).
- The job's page has a strip under the header saying what happened and what to do, with `mulebox check --fewer-tests "<reason>"` to copy for a fewer failure, "Go to the runner's summary" and "Open the last pass", and a Tests panel under Stages with each runner beside the last pass (`features/job/TestsNote.tsx`, `TestsPanel.tsx`). The runners' own summary lines in a finished job's log are underlined through the CSS Custom Highlight API, so the log stays text (`features/job/logMarks.ts`, `styles/tests.css`). Also worded: `missing` (`tests: required`, no summary), which the mockup did not have.
- `tests.compared` carries the compared pass's `finished_at` (`coordinator/test_proof.py`), for "the last pass on main, today 12:05". Rows, history and the job detail already carried `tests` once counted; a test now holds that.
- Stand-in data: `MULEBOX_MOCK_SCENE=tests` (`web/dev/tests.ts`), a finished job in each situation with its own log. Seen in headless Chrome at 390 and 1440 px in both themes, no sideways scroll.
- Docs: interfaces-m2.md, interfaces-m1.md, design-system.md, design.md, phases.md (M24.1 stays open for the drill on the real node), web/README.md.
- The coordinator keeps each runner's summary lines (`tests.lines`, common/test_counts.py `read`), and the job page finds them in the log by their text, so the dashboard keeps no second set of patterns (AGENTS.md rule 4).

## 1.34.0 - 2026-11-15 - minor
- M24.1 built: a pass must show its tests ran. common/test_counts.py reads the summaries of pytest, vitest, jest, Pest, PHPUnit, cargo, mocha, Playwright, XCTest, Swift Testing and go test -v from the job's log.
- coordinator/test_proof.py judges at the job's end: a runner that ran none, or fewer tests than the last pass on the branch (else the default branch), turns the pass into a failure with exit 8; the counts are kept for every outcome in jobs.tests (schema 29).
- `mulebox check --fewer-tests "<why>"` lets one run pass with fewer and keeps the reason; it always runs again. `tests: false` (project or job) turns it off, `tests: required` also fails a pass with no summary.
- The end line of a job says how many tests ran, and on exit 8 what it was compared with and what to do; status, queue and events carry `tests`.
- Contract schema 17 with a Tests section and exit 8; its rule texts moved to client/contract_rules.py. The skill teaches it, and now also names run --in, --bare, --take, check --on and os:, and Mac nodes.
- Docs: design.md (Proof that tests ran), agents.md 1b and exit 8, interfaces-m1.md, phases.md. Dashboard mockups for the user to pick in docs/design-system/tests/.

## 1.33.3 - 2026-11-15 - patch
- docs/phases.md: M24.8 done, with the drill on the real node (stuck in status, events and wait at about 2 minutes; a busy silent job working; asking on the dashboard in Edge; a slow download slow).

## 1.33.2 - 2026-11-15 - patch
- The slow sentence gives the job's reading and writing as measured, not a halved figure called a rate: in the drill on the real node an 8 KB/s download read 8.1 KiB/s, as a server can send without a count and buffers come in bursts, so 1.33.1's half said 4.1 KB/s. The slow line stays twice 50 KB/s (`common/stuck.py`); design.md says so. Tests in `tests/common/test_stuck.py`.

## 1.33.1 - 2026-11-15 - patch
- A slow download read as `working`, not `slow`, in the drill on the real node: a job's own I/O counts each byte twice, read from the socket and written to the file, so a 15 KB/s download measured over the 50 KB/s line. The slow rule now takes half of `io_kib_s` as the rate (`common/stuck.py` `BOTH_WAYS`). Test in `tests/common/test_stuck.py`.

## 1.33.0 - 2026-11-15 - minor
- A job that looks stuck is said early (M24.8, the user's ask), judged on its evidence rather than a timer: its output, its own CPU, the bytes its own processes read and write (`/proc/<pid>/io`, so a slow download at next to no CPU counts as working; `worker/cgroups.py` `io_bytes`, `job_meter.py`), its services' CPU and traffic, the download its log shows and its last line. One verdict per running job (`common/stuck.py`): `working`, `slow` (only a slow download or a trickle of data moves), `waiting` (its last line says it waits; `stuck` after five times the limit), `asking` (its last line wants input a job never gets) or `stuck`, with a sentence of its evidence. It stops nothing.
- `stuck_after_min` (2) in `[limits]` of node.toml; a project raises it in `.mulebox.yml`, for all jobs or one (`jobs.stuck_after_min`, schema 28). The worker reports `compute_idle_s` and `io_kib_s`, and the coordinator keeps when it heard a report (`at`).
- Agents: `looks` in `mulebox status`, `stuck` and `moving` events in `mulebox events` (`coordinator/stuck_notices.py`), a warning in `wait` and an attached `check` (`client/stuck_lines.py`); contract schema 16, and the skill says what to do: read the log, cancel or keep waiting, never send the same job again while it runs.
- Dashboard, option B of `docs/design-system/stuck/` (the user's pick of three): a line across a running card's foot with the verdict's icon, label and one figure, opening to the sentence, the log and Cancel, and a strip on the job's page (`web/src/features/jobs/LooksLine.tsx`, `features/job/LooksNote.tsx`, `lib/looks.ts`); the stand-in scene `MULEBOX_MOCK_SCENE=looks`. `format_duration` moved to `common/units.py` as `duration`.
- Tests in `tests/common/test_stuck.py`, `tests/coordinator/test_stuck_notices.py`, `tests/client/test_stuck_lines.py`, `tests/worker/test_job_meter.py`, `tests/common/test_config_jobs.py`, `tests/dashboard/test_data.py`, `web/src/features/jobs/LooksLine.test.tsx`.

## 1.32.4 - 2026-11-15 - patch
- Why the node's Docker cleanup left 88 untagged images (M25.8): a project's CI step runs `docker build` with no tag, so each run leaves an untagged image whose provenance names its commit. On the containerd image store `image prune --filter until=` counts from when the node stored an image, not from its `Created` date, which cached steps keep from the first build; the oldest was stored 2026-11-08, so none was a week old yet. Nothing to fix: they go once 7 days old, and the 88 share their layers (131 MB in all). docs/design.md says how the age is counted; docs/phases.md records it.

## 1.32.3 - 2026-11-15 - patch
- An open dashboard reloads itself after an upgrade also when its tab was in the background: the user's page stayed on the old version after 1.32.2. A tab the browser puts to sleep runs no code while the dashboard restarts, so it missed the stream reopening that told the page. The page now also reads the version when it comes back into view and every minute (`web/src/state/live.ts`). Test in `web/src/state/live.test.ts`.

## 1.32.2 - 2026-11-15 - patch
- README: agents asking for more space (a section with four new pictures: requests in the strip, the review window, the Agents window, the settings history), the Storage settings as they are since 1.30 (space for mulebox beside the disk floor, slimming), the new commands, and an open page reloading itself after an upgrade. Every picture retaken from the stand-in data.
- `tools/screenshots.py`: the four new shots; the others are taken with no agent request (`MULEBOX_MOCK_ASKS=none`). `web/dev/asks.ts`: the made-up history tells a story that holds (Allow for a few minutes, a change applied in it, then Ask me first again).

## 1.32.1 - 2026-11-15 - patch
- Review window, from the drill on the real node: after Approve, Undo appeared where Approve was, so a double-click took the yes back at once. Undo takes no click for its first 1.5 s (`web/src/features/asks/UndoButton.tsx`, in the window and the strip), and "Another value" turns into the stepper in its own place, so Decline no longer slides under the pointer. Test in `web/src/features/asks/strip.test.tsx`.
- Settings changed in the dashboard's node settings window are recorded in the history as from that window and address, not as `mulebox machine config` (`dashboard/node_settings.py`).
- docs/phases.md: M25.10 done, with the drill on the real node; the page reloading itself on an upgrade seen there too.

## 1.32.0 - 2026-11-15 - minor
- Agents ask for more space (M25.10, the user's ask): from 80% of a node's `max_size`, an agent asks its user and, with their yes, runs `mulebox storage ask --size 30GB --reason "..."`. The request waits on the coordinator (`setting_asks`, schema 27, `coordinator/setting_asks.py`); the owner answers in the dashboard's strip, option A of the mockups (Approve, another value, Decline with a note), or with `mulebox storage approve|decline`. Several requests for one node get one answer at the largest value asked. The agent hears the answer once in its next command (`space_answers`); while one waits, or for 7 days after a decline, its notice says so.
- The Agents option (the user's call: many trust their agents): "Ask me first", as installed, or "Allow, and record it", which applies a request at once and tells the owner in a grey strip line with Undo; the Agents window in the header, `mulebox agents ask|allow`.
- Settings history (`setting_changes`, `coordinator/setting_changes.py`): every change of a node's setting, by the owner in the settings window or `mulebox machine config`, an answered request, one applied without asking, an undo and a change of the Agents option, with old and new value, who asked and why, who confirmed and when the node took it; on the Storage page and `mulebox storage changes`, with Undo for a node's latest change (`mulebox storage undo`).
- The `asks` request (`coordinator/asks_api.py`), `GET|POST /api/asks` (`dashboard/asks_api.py`), `asks` and `allowed` on the live machines panel; the web part in `web/src/features/asks/`, `lib/asks.ts`, `lib/asksText.ts`, `state/asks.ts`. The skill tells agents to ask only with their user's yes and never to answer a request.
- Tests in `tests/coordinator/test_setting_asks.py`, `tests/client/test_asks_commands.py`, `tests/dashboard/test_asks_api.py`, `web/src/features/asks/strip.test.tsx`, `windows.test.tsx`.

## 1.31.1 - 2026-11-15 - patch
- Mockups of the approval prompt for agents' requests for more space and of the Agents window (`docs/design-system/approvals/`, Fable's): three places for the prompt and the Agents option, with a report. The user picked option A, the strip under the header; marked on the index.

## 1.31.0 - 2026-11-15 - minor
- A dashboard page left open across an upgrade reloads itself (the user's ask: it showed the old page until reloaded by hand). The dashboard restarts with every upgrade, so the page's live stream drops and opens again; on each reopening it reads `/healthz`, and when the version differs from the one it loaded with, it reloads, keeping its address. Not under an open window, such as a node's settings, where it would lose unsaved changes: it waits until no window is open (`web/src/lib/upgraded.ts`, `web/src/state/live.ts`). Test in `web/src/lib/upgraded.test.ts`.

## 1.30.1 - 2026-11-15 - patch
- Space for mulebox: its two parts, the space it may use and the disk floor, set their rows on one shared grid, so their meaning, Suggested, Yours and Runs with lines and dividers sit at the same height side by side (the user saw them out of line). The parts use the subgrid the settings panels side by side already use (`.setting-parts` in `web/src/styles/components.css`).

## 1.30.0 - 2026-11-15 - minor
- Space for mulebox, one panel (the user's call: the free space to keep, a size limit and a warning size were one idea in three panels): `max_size` is the space mulebox may use on a node, 20 GB by default (off before), and agents are told from 80% of it to ask their user for more; `keep_free` sits beside it as the disk floor, which counts only when the disk is nearly full for another reason (`web/src/features/machines/SpaceSettings.tsx`, the setting rules in `common/storage_policy.py`).
- Past the limit the cleanup slims the oldest folders first and removes only when that is not enough (`storage_rules.trim`).
- `warn_size` is no setting any more: a node.toml that has it still reads, `machine config --warn-size` is gone and the coordinator refuses it from afar; a node's report carries 80% of `max_size` under that name, so coordinators older than 1.30 still warn, and a newer coordinator still warns for an older node by its own `warn_size`.
- Tests in `tests/worker/test_slim.py`, `tests/coordinator/test_storage_history.py`, `tests/client/test_storage_commands.py`, `web/src/features/machines/NodeSettings.storage.test.tsx`, `web/src/features/storage/Cleanup.test.tsx`.

## 1.29.1 - 2026-11-15 - patch
- A plan between cleanups lists the branch folders again: one made since the last measurement shows at once, and one a job used since is measured again, alone (`storage_scan.refresh`). Before, a project could read "0 folders, last job never" for up to an hour while its job ran (seen on the real node). Test in `tests/worker/test_storage_sweep.py`.

## 1.29.0 - 2026-11-15 - minor
- Idle branch folders are slimmed (M25.9, the user's pick): a folder with no job for `slim_hours` (12 by default, 0 never; a node setting, `mulebox machine config --slim-hours`, the settings window's "Slim idle folders") loses what git ignores in it, installed packages and build output such as `.next`, and keeps its checkout; never the latest, a kept or a running folder. Its next job runs `setup` and `install` again. On the real node most of a folder is that: 340 of 364 MB in one project, `.next` 27 of 35 GB in another (`worker/slim.py`, the plan in `storage_rules.py`, carried out by `storage_clearing.py`, split from `storage_sweep.py`).
- What slimming frees is said before it runs, counting a file only when every hard link to it goes (`common/tree_size.freed`), so a pnpm `node_modules` does not count its store: the page and `mulebox storage` say "Run now removes N branch folders, X GB and slims M, Y GB", and the history and a slim folder's row say it was slimmed.
- Tests in `tests/worker/test_slim.py`, `tests/client/test_storage_commands.py`, `web/src/lib/storage.test.ts`, `web/src/features/machines/NodeSettings.storage.test.tsx`.

## 1.28.0 - 2026-11-15 - minor
- What goes is said as it is: the Storage page said "14 branch folders go within a day, 6.5 GB" while Run now would have removed about 17 GB of folders whose branches were gone, as the dev machine's branch list came after the node's last measurement (seen on the real node). The worker now makes its plan again on the last measurement when the gone branches or keep marks change, and every 15 minutes, without measuring sizes again (`worker/storage_sweep.py`). The report carries `measured_at` and `next_sweep`; the page and `mulebox storage` say "Run now removes N branch folders, X GB; the next cleanup does in M minutes". Tests in `tests/worker/test_storage_sweep.py`, `tests/client/test_storage_commands.py`, `web/src/lib/storage.test.ts`.
- `warn_size` is 20 GB by default, from 50 GB (the user's call), still a node setting each owner changes (`mulebox machine config <node> --warn-size`, the settings window).

## 1.27.6 - 2026-11-14 - patch
- docs/phases.md: M25.9 moved from the M24 list to M25, where it belongs.

## 1.27.5 - 2026-11-14 - patch
- docs/phases.md: M25.9, the projects' share on a node down to 10 to 15 GB (the user's ask), open.

## 1.27.4 - 2026-11-14 - patch
- docs/phases.md: M24.8, a stuck job said as stuck in `status`, `wait` and `events` (the user's ask), open.

## 1.27.3 - 2026-11-14 - patch
- `mulebox storage clean --no-docker` leaves Docker alone: the node read the order's "no Docker" as "the node's setting" and pruned anyway when `docker_clean` was on (seen on the real node). A sweep order now carries Docker on or off as asked; one with no word on it, from an older sender, follows the setting (`worker/storage_sweep.py`). Test in `tests/worker/test_storage_cleanup.py`.
- README: the node settings pictures retaken for the reworked window (the Jobs tab with dev mode, and the whole Storage tab with all eight disk settings, `tools/screenshots.py` taller for it), their captions and text, a Storage page bullet, and `mulebox storage clean`.
- Seen on the real node with 1.27.2: the worker's first cleanup after the upgrade removed the folders of two branches deleted on the dev machine, each with "its branch is on no dev machine", and every command from a project told the agent mulebox held 56 GB, over the 50 GB warning size.

## 1.27.2 - 2026-11-14 - patch
- docs/design-system/storage/: each mockup option Fable recommends carries a "Fable suggests" tag, on the index and on its page, and Fable's report (`report.html`) is kept beside them (the user's ask: every mockup set marks Fable's pick).

## 1.27.1 - 2026-11-14 - patch
- `mulebox storage --history N --json` gives the JSON reply; before, `--history` printed its lines and `--json` was ignored. Test in `tests/client/test_storage_commands.py`.
- docs/phases.md M25.8: the first cleanup of 1.27.0 on the real node, and what Docker left.

## 1.27.0 - 2026-11-14 - minor
- The dashboard for 1.26's cleanup. Storage page: an automatic cleanup line under the ruler with each rule as the node has it (off said as off), what the last cleanup removed and freed, and Settings and Run now buttons (`web/src/features/storage/CleanupLine.tsx`); the cleanup history of the shown node, each run opening to its folders and why, its Docker images and its errors (`CleanupHistory.tsx`); Docker worded as what mulebox removes and never touches; mulebox's size against `warn_size` and `max_size`; each folder's fate with its reason. README text and pictures retaken (`tools/screenshots.py`).
- Node settings window: panels two to a row on one grid, their rows lined up (`.setting-panels`, `Panel` subgrid); the Jobs tab in the same style; the four new storage settings beside the related ones (`StorageLimits.tsx`), hidden for a node older than 1.26, and "All as suggested" sends only what the node reports. Stand-in scenes `cleanupoff` and the settings scene with a 1.25 node.
- Component tests for both; docs/interfaces-m2.md, docs/design-system.md and web/README.md updated.

## 1.26.0 - 2026-11-14 - minor
- Cleanup that follows the branches (the user's ask): every job carries the dev machine's own branch list (`client/gitinfo.py`), the coordinator keeps the newest per project and dev machine (`coordinator/branch_lists.py`, table `project_branches`, schema 26) and sends each node the branches no dev machine has any more (`storage_gone`); the sweep removes their folders at once, latest or not, and the latest mark moves to the newest live branch (`worker/storage_rules.py`). A dev machine on an older mulebox sends no list, so its branches are never judged.
- Docker cleanup on its own, `docker_clean` (on): build cache unused for `unused_days`, dangling images, and images mulebox's own jobs pulled and no job used since, when no container uses them (`worker/docker_prune.py`, `worker/image_use.py`). An image mulebox never used, volumes, networks and containers are never touched; `image prune --all` and `system prune` stay refused (`worker/docker.py`).
- New node settings: `auto_clean` (on; off, the sweep only says what would go), `docker_clean`, `max_size` (off; past it the oldest folders that may go are removed, never a running, kept or latest one) and `warn_size` (50GB: past it every command from a project tells the agent to tell its user, `client/attention.py`). `mulebox machine config --auto-clean --docker-clean --max-size --warn-size`.
- Cleanup history: each sweep's record (trigger, folders removed and why, Docker freed, free space before and after, errors) is kept per node (`coordinator/storage_history.py`, table `storage_sweeps`), in `mulebox storage --history` and `/api/storage`. Run now: `mulebox storage clean [--node N] [--no-docker]` and `POST /api/storage/sweep`, a `sweep` order (`coordinator/project_orders.py`, `worker/orders.py`).
- Tests in `tests/worker/test_storage_cleanup.py`, `tests/coordinator/test_branch_lists.py`, `tests/coordinator/test_storage_history.py` and the existing suites.

## 1.25.0 - 2026-11-14 - minor
- The Storage view on the dashboard (M25.8, the user's picks of the mockups in docs/design-system/storage/). A Storage page, after Machines in the header: for the node the top row shows, its disk as one ruler with the reserve hatched at its end, what the last sweep removed and what goes next, each project opening to its branch folders (branch name, size, last job, what happens to it), package caches, toolchains, runners, and Docker's totals, said as all of Docker and never cleaned. Each row copies its path; with the controls on a project or branch can be kept (`/api/storage/keep`) and cleaned (`/api/storage/remove`, after a list of what goes and what stays). Clean on a project's row removes only the branch folders that would go by themselves anyway, one request each, so its latest and kept folders stay; the whole project, latest folder and repository too, goes only from an idle project's "Clean it". The numbers are the node's last report, with its age (`web/src/features/storage/`, `lib/storage.ts`, `state/storage.ts`).
- The Disk panel has one new line, "Storage: mulebox holds ...", to that page. An idle project asks on its own row and is counted on the header's Storage entry. A node under its reserve with nothing left for the rules gets a line in the strip on every page; its button opens a review window with what the node says could go next, enough ticked to be back above the reserve (`features/header/OutOfStep.tsx`, `features/storage/ReviewWindow.tsx`).
- The node settings window has two tabs, Jobs and Storage: free space to keep, days before an unused branch folder goes, the latest folder, days before an idle project is suggested, each as Suggested, Yours and Runs with, and one line that says what the values on screen would do at the next sweep (`features/machines/StorageSettings.tsx`, `lib/nodeSettings.ts`).
- A worker's storage report now says where its folders are (`paths`, `worker/storage_scan.py` `where`), for the copy buttons; a report from a worker before 1.25 has none and the page leaves the button out.
- README: the Storage page and settings described, four new pictures, and every picture with the header taken again (`tools/screenshots.py`; a `lowspace` scene and storage data in `web/dev/storage.ts`). The mockups are kept under docs/design-system/storage/. Tests: `web/src/lib/storage.test.ts`, `features/storage/StoragePage.test.tsx`, `features/machines/NodeSettings.storage.test.tsx`, `features/header/Header.test.tsx`, `features/top/LoadPanels.test.tsx`, `tests/worker/test_storage_sweep.py`; docs/interfaces-m2.md (Storage page), interfaces-m1.md, design.md, design-system.md, phases.md.

## 1.24.2 - 2026-11-14 - patch
- CI on macOS failed two tests of `mulebox storage`: their claim carried the time the test file was imported, and on a slower machine the node then read as offline by the real clock. The claim now takes the time it is made (`tests/client/test_storage_commands.py`). Tests only.

## 1.24.1 - 2026-11-14 - patch
- The storage report had no Docker totals on the real node: the worker's Docker wrapper refuses every `docker system` call, as a guard against `system prune`, so `docker system df` was refused too. `system df`, which only reads, is now the one `system` call allowed; prune stays refused everywhere (`worker/docker.py`). Test in `tests/worker/test_docker_cleanup.py`.

## 1.24.0 - 2026-11-14 - minor
- Each node keeps its own disk in check (M25.8, the user's ask: 63 GB in 144 branch folders on the node after 10 days). Four node settings, top-level in node.toml and set from afar like `slots` (`common/storage_policy.py`): `keep_free` ("10%" or "50GB"), `unused_days` (7), `keep_latest` (true) and `idle_days` (14). A branch folder's last use is its last job on that node, from git's log of its branch.
- The worker sweeps a minute after it starts, then hourly, and soon when free space falls under `keep_free` (`worker/storage_sweep.py`, the rules in `worker/storage_rules.py`): it measures mulebox's folders once, counting a hard-linked file once (`worker/storage_scan.py`, `common/tree_size.py`), and removes unused branch folders through the `project clean` removal, never a folder in use, a project's latest or one the user keeps; it claims no job while it removes. When that is not enough, or a project is idle, it says what could go and the user decides. Docker's totals are shown, not cleaned.
- The report goes once with the next claim or heartbeat (`storage`) and the coordinator keeps it (`workers.storage`); keep marks live on the coordinator (`storage_keeps`, schema 25) and reach every node with each reply (`coordinator/storage.py`). New: `mulebox storage`, `mulebox project keep` (`client/storage_commands.py`), `mulebox machine config --keep-free --unused-days --keep-latest --idle-days`, and `/api/storage`, `/api/storage/keep`, `/api/storage/remove` for the coming Storage view (`dashboard/storage_api.py`). The branch folder name moved to `common/branch_folder.py`.
- Tests in `tests/worker/test_storage_rules.py`, `test_storage_sweep.py`, `tests/coordinator/test_storage.py`, `tests/client/test_storage_commands.py`, `tests/dashboard/test_storage_api.py` and the existing suites; design.md, install.md, interfaces-m1.md, interfaces-m2.md, README.

## 1.23.3 - 2026-11-14 - patch
- Dashboard: a chart's caption ("Last 5 min, 0 to 100%", "Last 5 min, 0 to total") no longer lies over the chart, where its box covered the line's top-left corner (the user's ask). It is in the panel's title line: after "Dashboard host" in the CPU box, and in the Memory box on the line of its reading. `Panel` takes a `caption`, `Graph` no longer a `scale`; a panel with no chart (offline, no samples) shows none. Tests in `web/src/features/top/LoadPanels.test.tsx`.

## 1.23.2 - 2026-11-14 - patch
- The Machines box marks the machine CPU, Memory and Disk show with its line, the dashboard's own machine too while it is the default, so with several machines it is always clear which one the panels are about (the user's report: the line showed only for a picked node). One machine alone stays unmarked. Test in `web/src/features/top/MachinesBox.test.tsx`.

## 1.23.1 - 2026-11-14 - patch
- Roadmap: M25.6 (a job only on a node of its project's system) and M25.7 (dev mode) done on the real Mac node beside the Linux node: a Linux project's jobs waited for the Linux node with the Mac free, an `os: any` job ran on the Mac, and in dev mode the Mac took only a job sent `--on` it. The Mac node was removed and cleaned up after. Docs only.

## 1.23.0 - 2026-11-14 - minor
- A job runs only on a node of its project's system (M25.6): a Mac node had taken a Linux project's job, which failed on x86-64 packages in arm64 Docker. Each worker offers `linux` or `macos` (`common/systems.py`, `compose.worker_capabilities`); the coordinator adds the system to every job's needs at submit (`needs.required`): `macos` for `xcode` or `simulator`, else `linux`, or `os:` in `.mulebox.yml` (`any` adds none). The client sends `os:` as written and adds nothing, so clients of any version get the rule; an older coordinator ignores the field. Workers older than 1.23 are read as `macos` if they offer Xcode or a simulator, else `linux`. `doctor` and the contract show the same need.
- Dev mode (M25.7, the user's ask): a node being set up or tried out takes only jobs sent to it with `--on`, and its own runners' slots and upgrades. `dev = true` in node.toml, `mulebox setup --dev` (with `--worker-of`), `mulebox machine config <node> --dev on|off`, and a Dev mode panel in the dashboard's settings window; the machine shows as Dev with no slot free. Asking for it from afar counts at once (`workers.dev_asked`); no other node waits for a dev node; a job only dev nodes could run says why it waits and how to end it. The coordinator's own node can never be in dev mode: node.toml refuses it, and so does a change from afar (meta `coordinator_host`).
- `config.py` split: the project's `isolation` and `os` fields read in `common/config_project.py`. Tests in `tests/coordinator/test_dev_mode.py`, `tests/common/test_systems.py` and the existing suites; web tests for the panel and a dev node's slots. design.md, install.md, agents.md, interfaces-m2.md, README.

## 1.22.3 - 2026-11-14 - patch
- Roadmap: M25.1 (`--on`), M25.2 (the branch's node, then the roomier one) and M25.5 (the CocoaPods spec index in the cache) done on a real Mac node beside the Linux node. Found there and opened as M25.6: a Linux project's job taken by the Mac node fails, and `fallback` does not keep a node to some projects only. Docs only.

## 1.22.2 - 2026-11-14 - patch
- README brought up to 1.22: Mac nodes run for real beside a Linux node, which free node takes a job and `--on <node>`, isolated jobs and a node's floor, a CI workflow on one node by its runner's label, jobs in a process group on a Mac. The dashboard has not changed since the screenshots of 1.17.15, so they stay. Docs only.

## 1.22.1 - 2026-11-14 - patch
- `cache-cocoapods` keeps CocoaPods' spec index too (M25.5): a job's `pod install` wrote the trunk index into the node user's `~/.cocoapods`, outside mulebox's roots, as only `CP_CACHE_DIR` was set. `CP_HOME_DIR` now names the same folder; downloads go to its `Pods/`, the index to its `repos/` (`worker/caches.py`). Roadmap: M25.4 done on the real node. Test in `tests/worker/test_caches.py`; docs/agents.md, docs/install.md.

## 1.22.0 - 2026-11-14 - minor
- `mulebox project reset` and `clean` reach every online node, not only the coordinator's machine (M25.4, found on the first Mac node). The coordinator keeps one order per online node (`coordinator/project_orders.py`, table `project_orders`, schema 24), handed out with each worker's claim or heartbeat reply; the worker runs it in a thread (`worker/orders.py`), claims no job meanwhile, and answers `order_done` with what it printed. The dev machine prints each node's answer under its name, names offline nodes, and exits 1 for a node that failed or gave no answer in 5 minutes (`client/project_commands.py`).
- `reset --yes` holds the project on every node until each answered, and with the last answer the coordinator's upload base goes; `clean` skips the branches a node runs a job in now. The removal itself moved to `worker/project_work.py`, shared by `mulebox project-home` and the orders. A coordinator older than 1.22.0 gets the old path, its own machine only.
- Tests in `tests/coordinator/test_project_orders.py`, `tests/worker/test_orders.py`, `tests/client/test_project_orders.py`, `tests/common/test_protocol.py`, `tests/coordinator/test_migration.py`; design.md (Project folders), docs/install.md, README.

## 1.21.0 - 2026-11-14 - minor
- `--on <node>` for `check`, `run` and `warm` (the user's ask): the job goes to that node alone, kept in `jobs.pinned_worker` as a runner slot is. Refused at submit for a node no one knows (the message lists the nodes) or one without the job's needs; only a result from that node counts as already tested; `status` and `queue` say it waits for that node; the coordinator echoes `on`, and a client whose coordinator does not cancels the job (`client/submit.py`, `coordinator/api.py`, `needs.py`, `reuse.py`, `views.py`).
- Which free node takes a job (`coordinator/node_choice.py`, design.md, Which node runs a job): after priority, the node that ran the branch's last job goes first, as it holds the branch's folder and set-up dependencies, then the node with more free slots; each waits 10 s at most. Every wait, priority's 30 s too, now counts from the first time a node left the job (`jobs.deferred_at`, schema 23), not from its arrival, so a job that waited behind a busy line still gets its preferred node. The priority code moved here from `node_settings.py`.
- GitHub runs on one node: a runner label of its own in `runs-on:` (docs/install.md). `mulebox logs` moved to `client/log_commands.py`, as `client/commands.py` was past 300 lines.
- Tests in `tests/coordinator/test_node_choice.py`, `tests/client/test_commands.py`, `tests/coordinator/test_node_settings.py`, `tests/coordinator/test_migration.py`; docs/agents.md, the contract (`on_one_node`).

## 1.20.4 - 2026-11-14 - patch
- Roadmap: done M21.4 (a runner on the Mac node took a real CI run through a mulebox slot), M22.3 (`cache-cocoapods` filled and reused) and M22.4 (`mulebox init` on an Xcode project, run unedited in the job's own simulator). Docs only.

## 1.20.3 - 2026-11-14 - patch
- A runner's `config.sh` that hung left its `Runner.Listener` running after mulebox gave up and removed its folder: on a timeout only the script was killed. It now runs in a group of its own, the whole group is stopped, and the error ends with what it printed last, redacted (`runners/manage.py`, `run_config`). Seen adding the first runner on a Mac node, where an outgoing firewall (LuLu) held the new program's connection; docs/install.md says so. Tests in `tests/runners/test_config_run.py` (the first fails on 1.20.2).

## 1.20.2 - 2026-11-14 - patch
- A changed `Podfile` kept the old `pod install`: the files a `setup` depends on (`SETUP_INPUTS` in `worker/project_home.py`) had no Apple manifests, so on the first CocoaPods job on a Mac node the setup was skipped and the build could not find the new pod. `Podfile`, `Podfile.lock`, `Package.swift` and `Package.resolved` count now. Test in `tests/worker/test_project_home.py`; docs/agents.md.

## 1.20.1 - 2026-11-14 - patch
- Roadmap: M23.1 done. On the node, with the floor set in node.toml while the worker ran, a project that said nothing ran isolated and one with `isolation: none` was refused at submit with its fix. Docs only.

## 1.20.0 - 2026-11-14 - minor
- Isolated jobs, part 3 of M23.1: a node's floor. `isolation = "container"` in node.toml runs every job on that node in a confined container, also one whose `.mulebox.yml` says nothing: the worker adds the need `isolated` to each claim (`worker/job.py`, `floored`). It applies from the next claim, like `slots` (`worker/live_config.py`). Only a Linux node with `docker` in its capabilities may set it; anything else is a config error.
- A project cannot go below its node's floor: an explicit `isolation: none` travels as the need `unisolated`, which every worker offers by itself unless its floor is `container` (`common/isolation.py`), so such a job never lands on an isolated node, and with none left the coordinator refuses it at submit and says how to fix it (`coordinator/needs.py`). A project that leaves the field out takes its node's floor.
- Tests in `tests/common/test_isolation_floor.py`, `tests/common/test_compose_names.py`, `tests/worker/test_agent.py`; docs/install.md, docs/agents.md, docs/design.md, the node.toml template.

## 1.19.2 - 2026-11-14 - patch
- Roadmap: M23.1 parts 1 and 2 run on the node (an isolated job and an isolated compose job with real Postgres and Redis, refusals, cancels, nothing left behind). Part 3, the node's floor, is open. Docs only.

## 1.19.1 - 2026-11-14 - patch
- In the first real isolated compose job on the node, its first connection to `localhost:$MULEBOX_PORT_DB_5432` was refused: the port forwarder had not yet bound its ports. It now writes a ready file once it listens (`--ready`), and the job's script waits for it before its first line (`worker/isolated.py`, `worker/port_forward.py`). Test in `tests/worker/test_port_forward.py`.

## 1.19.0 - 2026-11-14 - minor
- Isolated jobs, part 2 of M23.1: a compose project's jobs can be isolated. The job's unit brings the services up on the node as before, then makes the job's container, joins it to every network of the job's Compose project and starts it attached, so the services answer by name and the container's exit code is the job's (`worker/isolated.py`, which now writes the unit's whole script).
- The door (`worker/docker_door.py`, its rules in `worker/door_rules.py`): a small proxy to the node's engine, run in the job's unit on a socket under the jobs root and mounted as the container's `DOCKER_HOST`, with the node's `docker` and Compose plugin read-only. One request per connection; it lets by `_ping`, `version`, `info`, the container list narrowed to the job's label, and for a container carrying that label inspect, logs, top, wait, start, stop, restart, kill and a non-privileged exec, and the execs it made; everything else is refused with a message in the job's log. The cleaner removes its socket.
- `localhost:$MULEBOX_PORT_...` forwarded inside the container to each service's own port (`worker/port_forward.py`, run by the image's Python, TCP only). `compose_job.ComposeJob` names its project and TCP ports for it.
- Tests in `tests/worker/test_isolated.py` (the unit's script run against a stand-in `docker`), `tests/worker/test_docker_door.py` (the rules, and the door against a stand-in engine: narrowed list, refusals the engine never hears, an exec's raw stream, another job's container), `tests/worker/test_port_forward.py`; docs/design.md and docs/agents.md.
- The isolated job's container is named `mulebox-job-<id>` once, not twice.

## 1.18.0 - 2026-11-14 - minor
- Isolated jobs, part 1 of M23.1 (docs/design.md, Isolation per job): `isolation: container` in `.mulebox.yml` runs each job in a fresh confined container on a Linux node with Docker, which sees the job's branch tree and the project's git repository, its package caches, and the node's toolchains and browsers read-only, and nothing else of the node. `image:` names a project's own image; otherwise mulebox builds its own once per node from the node's system (`worker/job_image.py`), inside the first job's unit. It travels as the need `isolated`, offered by a Linux worker with Docker by itself, and the image in the job's env, so no wire or store change. The container runs as the node's user with no capability, `no-new-privileges`, a read-only root, `/tmp` in memory as `HOME`, limits, and a network of its own; values reach it by name only, never on a command line. Its job labels let the existing teardown, restart cleanup, pause and boost reach it. A compose job asking for it is refused until part 2.
- `common/confined.py`: the confinement flags a runner's place had (`runners/place_container.py`), now shared with isolated jobs.
- A setup's key counts isolation, so a branch moved to or from a container sets up again. Tests in `tests/worker/test_isolated.py`, `tests/common/test_config.py`, `tests/common/test_compose_names.py`, `tests/client/test_job_body.py`; docs/agents.md.

## 1.17.26 - 2026-11-14 - patch
- M23.1: the user's decisions in the design note (docs/design.md, Isolation per job): default floor `none`; compose jobs through the worker and a narrow proxy; mulebox's job image, or a project's own `image:`; a project cannot go below its node's floor. Docs only.

## 1.17.25 - 2026-11-14 - patch
- Design note for M23.1, isolation per job (docs/design.md, Isolation per job): the levels `none`, `container` and later `vm` with what each keeps out and costs; a floor set by the node that a project can only raise; the job's container confined like an isolated runner's place; three ways for compose jobs weighed (the Docker socket refused, the worker running Compose with a narrow proxy proposed, an engine per job left for projects that build images); Mac nodes; the decisions left to the user. Safety points to it. Docs only.

## 1.17.24 - 2026-11-14 - patch
- Roadmap: done M7.2 (the skill used by agents in another real project), M7.3 (issues #1 to #11 posted through `feedback post`), M8.7 (a fresh agent saw an out-of-date skill copy and ran `mulebox skill update` itself), M21.1 (the Linux node upgraded through `mulebox service install`), M23.3 (a project level on the node, its `place:` in `mulebox queue` and its job claimed first) and M24.4 (after the fix of 1.17.23, a single job took the next free slot beside a burst). The Mac faults fixed in 1.17.20 to 1.17.22 marked. Docs only.

## 1.17.23 - 2026-11-14 - patch
- Fair turns (M24.4) let a burst keep a slot from another project's single job. In the drill on the node, with one slot coming free at a time, each time a burst's job ended its project ran nothing for a moment, so its next job tied the single job at turn 1 and won on arrival, again and again. Of rows on the same turn, the project that last started a job longer ago now goes first, one that never started any first of all (`coordinator/line.py`, `_served`: one more query, still a fixed number per read). Test in `tests/coordinator/test_line.py` (fails on 1.17.22); docs/design.md, Order of the line.

## 1.17.22 - 2026-11-14 - patch
- `mulebox projects` took over 3 minutes on a node with 6.6 million files in its project folders, and gave 101 GB where `du` gave 48 GB: each branch tree was walked twice (for itself and for its project), and a file hard-linked into several `node_modules` (pnpm) counted once per link. `common/tree_size.py` now sizes a project and its trees in one walk and counts a hard-linked file once, as `du` does; `worker/caches.py` and `worker/project_commands.py` use it too. On the real node under load: 192 s down to 114 s (`du -s` took 84 s), 48.5 GB. Tests in `tests/common/test_tree_size.py`; docs/design.md, Project folders.

## 1.17.21 - 2026-11-14 - patch
- `mulebox service install`, which setup runs on a node, read a launchd agent as `stopped` right after starting it, as launchd spawns an agent a moment after it loads it (seen on the first real Mac node, M21). It now reads a just-started service again for up to 5 s until it runs (`services/base.py`, `settled_state`), and gives what it then reads, so one that really fails to start still shows `stopped`. Tests in `tests/services/test_commands.py`.

## 1.17.20 - 2026-11-14 - patch
- A Mac worker that found one simulator left by earlier jobs logged "removed 1 simulators" (seen on the first real Mac node, M21). It now says "removed 1 simulator", and the plural from two on (`worker/simulator.py`). Test in `tests/worker/test_simulator.py`.

## 1.17.19 - 2026-11-13 - patch
- Roadmap: the first real Mac node, this dev machine set up as a worker of the Linux node. Done: M5.3 (a second worker's readings live on the dashboard), M21.2 (jobs, cancel, a hard kill of the worker), M21.3 (readings), M22.1 (Xcode pinned), M22.2 (a simulator per job, removed after a cancel and a hard kill), M23.4 (a `fallback` node took a job only while the Linux node was full). Run, still open: M21.1 (a Linux upgrade), M22.3 (`cache-spm` reused; CocoaPods open), M22.4 (init for a Swift package; an Xcode project open). Three faults found there are listed under M21. Docs only.

## 1.17.18 - 2026-11-13 - patch
- A job on a Mac node inherited the worker's `MULEBOX_SERVICE=launchd` (1.17.17), so a `mulebox` or ssh started by the job would have been disclaimed too. Seen when mulebox's own gate ran on the first real Mac node: 3192 tests passed and the 3 of `tests/common/test_ssh.py` failed on the prefix. The executor (`worker/executor.py`, both on Linux and the Mac) now leaves the marker out of a job's environment, and the suite clears it for every test (`tests/conftest.py`), so it passes wherever it runs. Test in `tests/worker/test_executor.py`.

## 1.17.17 - 2026-11-13 - patch
- A Mac node's worker could not reach its coordinator on the local network: `ssh: connect to host ... port 22: No route to host`, while the same ssh from Terminal worked. macOS asks a person before a program reaches the local network, and for a launchd agent it asks about the agent's program, Homebrew's Python, without ever showing the question; turning on the "Python" entry in Privacy & Security, Local Network did not help. Seen on the first real Mac node (M21), with every Homebrew Python (3.13 to 3.15) refused from launchd and Apple's `nc` let through.
- `common/disclaim.py`: in a mulebox launchd service on a Mac (the plist now sets `MULEBOX_SERVICE=launchd`), `ssh` is started through `python -m mulebox.common.disclaim`, which spawns it with `responsibility_spawnattrs_setdisclaim`, as Terminal starts a shell, so Apple's `ssh` answers for itself and needs no permission. It keeps stdin, stdout and stderr, passes on SIGTERM, SIGINT and SIGHUP, and gives back the exit code (255 if it cannot start). Nothing changes on Linux or for a dev machine's own commands. On the real Mac the worker then came online through it. Tests in `tests/common/test_disclaim.py` (real spawns on macOS) and `tests/services/test_launchd.py`; docs/install.md and docs/interfaces.md.

## 1.17.16 - 2026-11-13 - patch
- A Mac node with Docker Desktop was set up as offering "plain jobs" and "no Docker": `mulebox node-offers` ran `docker` with the ssh login's `PATH`, which on a Mac lacks `/usr/local/bin`, where Docker Desktop puts it. It now runs with the `PATH` the services get (`services/manager.py`, `service_path()`, the launchd agents' search path on a Mac, the inherited one on Linux), so it finds what a job finds. Seen on the first real Mac node (M21): after the fix setup said "it offers: docker". Test in `tests/worker/test_offers.py`; docs/install.md, A Mac as a node.

## 1.17.15 - 2026-11-13 - patch
- README brought up to date with what came since 1.6.0 (the user's ask): a node's settings window and priority, live reload of node.toml, rules for the order of the line (Order panel, `mulebox queue rules`, `mulebox project priority`), fair turns, download meters, `github_status` commit statuses, isolated runners for public repositories (the Security section said private only), macOS nodes and Apple builds (marked as new and not yet run on a real Mac node), `mulebox service` and `mulebox machine config` in the command tables.
- New pictures from the stand-in data: `node-settings-dark.png`, `order-light.png`, `downloads-dark.png`; every other picture taken again on 1.17.14. `tools/screenshots.py` gains the three shots (a script click opens the window and the panel; the downloads shot scrolls to the Jobs box). No product code changed.

## 1.17.14 - 2026-11-13 - patch
- Roadmap M24.6 done: a real pull request (a throwaway draft of this repository) showed the commit statuses from real `mulebox check` runs with `github_status: true`, `mulebox/check` passed and `mulebox/broken` (a job `false`) failed (exit 1), both on the pushed commit, posted by the dev machine's `gh`. The PR was closed and its branch, CI run, worktree and node project tree removed. Docs only.

## 1.17.13 - 2026-11-13 - patch
- Order panel: every project under "Other projects" is always shown; the "Show N more" and "Show the latest 3" button is gone, with `OTHER_SHOWN`. The user, asked whether the rest should always be open: "yes". No project and no set level is out of sight, and the panel needs no state for it any more.
- `OrderLevels.tsx` loses the open and chosen state and the chevrons; the two toggle tests in `order.projects.test.tsx` become one: 18 other projects all listed, a level set among them shown, no button. The list's id went with the button's `aria-controls` (Sol's review). docs/design.md, Order of the line, says so.

## 1.17.12 - 2026-11-13 - patch
- The segmented choice is radio marks, everywhere it is used: a node's Priority in the settings window, the project, branch, workflow and GitHub levels of the Order panel, and the period of the Statistics table. The user of the deployed dashboard on 2026-11-13: "the pattern [of the choice] in the machine settings is looking pretty bad. I don't like it at all. Especially the underline border, it's pretty bad." Of the three options of 1.17.11 ([docs/design-system/segmented-options.html](docs/design-system/segmented-options.html)) the user picked C, radio marks.
- `web/src/ui/Segmented.tsx` and `.seg` in `web/src/styles/components.css`: no box and no line; a ring before each word, the chosen ring filled in `--accent` with a heavier word, so never colour alone. A part keeps its width when chosen (each word holds a hidden heavier copy of itself), which it did not before. Still a radio group with one tab stop, arrow keys, Home and End; keyboard focus is the page's own ring around the part, a different mark from the chosen one; hover shades the part and darkens its ring; off or read only, nothing is in the accent and the chosen ring is filled in `--text-3`; 44 px parts on touch or under 520 px; no transition under reduced motion.
- The token `--chosen-line` is retired (tokens.css, and `--shadow-chosen` in theme.css): nothing else used it, tabs have their own line. The mockup keeps a copy for its "before the pick" comparison.
- Order panel rows (`OrderLevels.tsx`, two class changes): a row's choice keeps to the right edge also when it wraps under a long name, so the rings of stacked rows stay in columns and none passes the edge at 390 px. Before, a wrapped choice went to the left and the list read ragged.
- Tests: `web/src/ui/Segmented.test.tsx` (the chosen ring is marked and no other, a part's word and classes are the same chosen or not, keys, off). No existing selector changed. docs/design-system.md, Components, has the control.
- Seen in headless Edge on `npm run dev` with the scenes `settings` (also with the controls off) and `order`, and on the Statistics page, at 1440 and 390 px in both themes: nothing sideways, no part past its panel, parts 44 px high at 390, each part exactly as wide after a change of the choice as before, no console errors but the dev server's missing favicon.

## 1.17.11 - 2026-11-13 - patch
- Mockup only, no product code: [docs/design-system/segmented-options.html](docs/design-system/segmented-options.html), three ways to show the chosen part of the segmented choice (`web/src/ui/Segmented.tsx`), for the user to pick from. The user of the deployed dashboard on 2026-11-13: "the pattern [of the choice] in the machine settings is looking pretty bad. I don't like it at all. Especially the underline border, it's pretty bad." The window around it stays ("the new modal for each machine setting is pretty good, I like that").
- A, a tile in a track: a grey track with the chosen part as a tile edged in ink. B, ink fill: the outlined group with the chosen part filled in the text colour, its word reversed. C, radio marks: no box, a ring before each word, the chosen one filled in teal. None has an underline, none needs a new token; any of them retires `--chosen-line` from the segmented choice.
- Each is drawn in the control's three places (the Priority panel of the node settings window, three project rows of the Order panel, the Statistics period switch) at desktop size and in a 390 px frame with 44 px targets, with its rest, hover and keyboard focus states, a light and dark switch, and the control as it is today for comparison.
- Seen in headless Chrome at 1440 and 390 px in both themes: nothing past the edge, every part 44 px high and at least 44 px wide at 390, no console errors.

## 1.17.10 - 2026-11-13 - patch
- One rule everywhere, as the user confirmed ("one rule everywhere"): memory is shown in decimal GB too, RAM, swap and job memory alike, so a 16 GiB machine reads 17.2 GB. Nothing shown is 1024-based any more; what is left of 1024 converts inputs (`/proc`, `ps`, the `*_kib_s` fields) into bytes.
- The slot suggestion counted 6 x 2^30 bytes a job beside a decimal total; its budget is now 6 decimal GB (`node_settings.GB`), with the same text, "at about 4 cores and 6 GB a job". 8 cores and 16 GiB still give 2, 16 and 32 GiB still give 4 (tests). docs/design.md and the dashboard's test data say so.
- From Sol's review of 1.17.9: `format.test.ts` expected `bytes(999_600)` to read "1.0 MB"; it is 999.6 KB, and that test had been failing in 1.17.9. It now expects "999.6 KB", with 999_960 -> "1.0 MB" as the boundary case beside it.

## 1.17.9 - 2026-11-13 - patch
- Sizes and rates in decimal SI units everywhere a person reads them, the user's call of 2026-11-13: "Make everything consistent. Megabytes make more sense to me; MiB I don't have any sense of. Percent is perfect too." And: always one decimal, "906.4 MB", not "906 MB" ("that's two characters, why not show it").
- One rule each side: `mulebox/common/units.py` (`size`, `rate`, `rate_kib`) for the terminal and the logs, `bytes` and `rate` in `web/src/lib/format.ts` for the dashboard. B, KB, MB, GB, TB, 1000-based, whole bytes under 1 KB and one decimal above. The dashboard divided by 1024 but said MB, so pip's 906.4 MB wheel showed as 864 MB; it now reads 906.4 MB.
- Moved to it: `mulebox status` and check-in downloads and network (were KiB/MiB), `mulebox machine list` network (KiB/s), the snapshot and sending lines, the upload limit message (now "1.1 GB"), files taken back, the protocol line limit, the disk warning, cache and project sizes, the queue view's project sizes, the image-pull line in job logs, and the suggested slots' memory (a 32 GiB machine now reads 34.4 GB). `client/report.format_size` is gone.
- Kept as they are: API fields and their units (bytes, `*_kib_s`), node.toml settings, limits in code, and protocol errors that give an exact byte count. Percentages unchanged.
- docs/design-system.md, Type, states the rule; example output in docs/agents.md, interfaces-m2.md, interfaces-m4.md and troubleshooting.md follows it. Seen at 390 px in headless Chrome on the `downloads` scene and the machines page of `npm run dev`: the longer figures fit, nothing past the edge.

## 1.17.8 - 2026-11-13 - patch
- The Order panel's project levels, three faults Sol found in 1.17.7, each first shown by a failing component test (`order.projects.test.tsx`, `lib/order.test.ts`).
- A project that crossed the seven-day line on a reread, or whose job began or stopped waiting, moved between two separate lists, so its row was made anew and a focused choice lost the focus to the page. The two groups are now one list ("Project levels") with "Active in the last 7 days" and "Other projects" as headings inside it, and a row's key is its project alone: the row moves, stays the same row, and the focus stays on the same project and choice. The "Show N more" button now names that one list in `aria-controls`.
- A project called `constructor`, `toString` or `valueOf` met the properties every object has: its waiting count was a function, so it stayed among the others with the function's text as its note, and its level read as a function, a fourth choice with none chosen. Waiting counts are a Map, and every level is read through `levelOf` (`Object.hasOwn`), also for branches and workflows, in `changeOf`, `levelChoices` and `nameProblem` (which had called `constructor` "already in the list").
- A project whose first job waited after the rules were read had no row until the next read. The live line's project names are now among the rows, and the waiting job puts the project among the active.
- Docs: design.md (Order of the line).
- Not seen in a browser: the tests run in jsdom. Known and left: a focused row that moves into the closed part of a long rest goes with it.

## 1.17.7 - 2026-11-13 - patch
- The Order panel's project levels listed every project the node had ever seen in one flat list, about twenty of them old drills on the user's node. The user (2026-11-13): "I'd rather have all the projects here. Maybe a user wants to work on a project 2 years from now; he needs to have a record. But we say: these are used in the past 7 days, these are active. You still can use the others." So nothing is hidden or dropped: the list is split into "Active in the last 7 days" (a job or a GitHub run in that time, or one waiting now; by name, each with its fact, such as "12 runs, last 2 h ago" or "1 waiting, 6 runs") and "Other projects" (the latest run first, "last run 3 Oct", with the year once it is another one; a project with a level that never sent a job says "no run yet"). Every row is as settable as before, and a level shows wherever its project's use puts it.
- A rest of more than four shows its latest three and a button, "Show 15 more", that opens the others in place (`aria-expanded`, `aria-controls`, like the waiting list's); it starts open when a level is set among the hidden ones, and then stays as the viewer left it.
- API, backwards compatible: `queue_rules_ok` and `GET|POST /api/queue/rules` keep `projects` as the list of names and gain `project_activity: [{name, last_run, runs_7d}]` and `now` (`line_rules.project_activity`). One pass over the job history in place of the pass that listed the names, measured on a store of 20000 jobs of 25 projects: 7 ms against 5. No schema change. A page given no `project_activity` shows the one list it showed before.
- Tests: the query (a project last used 40 days ago, runs 8 and 6 days and 2 hours old, a job sent 9 days ago and started 3 days ago, a GitHub run, a project with a level and no job), the dashboard's API, and the panel (`order.projects.test.tsx`: the split and its order, a level given to an old project, the long rest closed and open, a waiting project as active, the answer without activity). The `order` scene of `npm run dev` has six active projects and eighteen others.
- Seen in headless Chrome on the `order` scene at 1440 and 390 px in both themes: the rest closed and, opened with Enter on its button, all eighteen rows; nothing past the edge, every control 44 px at 390, no console errors but the stand-in server's missing favicon.
- Docs: design.md (Order of the line), interfaces-m1.md and interfaces-m2.md.

## 1.17.6 - 2026-11-13 - patch
- A floating panel keeps the focus when its focused control turns disabled (`ui/Float.tsx`): after Save in the Order panel the focus dropped to the page, so Escape no longer closed it (seen on the deployed dashboard). Roadmap: M14.15 done, a project level set in the panel reordered a real line on the node with each row saying why.

## 1.17.5 - 2026-11-13 - patch
- Dashboard, two things the user said of the deployed page on 2026-11-13.
- The All machines table: "small tweak needed: the table row, everything too stuck at the sides". The first and the last cell of a row, header included, now keep 12 px (`--space-3`) from the row's edges, so the shaded row of the shown machine no longer has its name and its buttons on its border. In `.data-table`, so the Statistics breakdown has the same; History uses no table. Stacked cards under 1100 px are as before.
- The node settings window: "this UI kind of hurts my eyes", "maybe use the same panel style we have in this part of the UI" (the top row's Memory, Disk and Machines). The four-column table with its heavy header rules is gone. The window's body is the page's colour and holds the top row's own panels (`Panel`, `Fact`, `Offers`): Slots and Priority, each with its icon and name, one line on what it means, then Suggested, Yours and Runs with as rows with the name left and the value right, a hairline between rows and the reason under its row; beside them "Reported by the node" with version, state, cores and the offers as chips, as the Disk panel lists its facts. One column under 760 px of the window's own width. Every fact, control and state is kept: the stepper with "use the suggested" (now left of it, so the stepper does not move), the priority choice with its line, now, unsaved and pending with "Drop it" (44 px wide too under 520 px, it was 39), the strips, read only, an older node, All as suggested, Close or Cancel, Save changes, Escape and focus back.
- `Window` takes `ground` for a body that holds panels; the `.ledger` styles are replaced by one small grid, `.settings-grid`. Tests: the window's helpers find a setting by its panel (a region named Slots or Priority) where they looked for a table row; what they expect to read is unchanged. docs/design-system.md, Components, says both.
- Seen in headless Chrome on the `settings` scene of `npm run dev` at 1440 and 390 px in both themes, with two machines and with three and the controls off (as suggested, unsaved, pending with its error, an older node, read only), the window beside the top panels in one picture: nothing past the edge, every control 44 px at 390, Escape closes and the focus is back on the settings button, no console errors.
## 1.17.4 - 2026-11-13 - patch
- The Order panel, from Sol's review of 1.17.2, each with a component test (`order.live.test.tsx`, with answers given in a chosen order): an edit made while a save was on its way was lost, as only the footer was disabled and the answer replaced the whole copy; now nothing takes an edit until the save is back, and a save forgets only what it sent (`unsent`, now `web/src/lib/edits.ts`, shared with the node settings window).
- Reading the rules again over unsaved edits sent other viewers' changes back: edit, close, someone turns fair turns on, reopen, Save sent fair turns off. The edits are now a change to the rules they were made on, laid over every fresh read, so Save sends only what this viewer changed.
- Answers in any order: a read asked before a save and answered after it brought the old rules back and cleared "Saving". Every request takes a turn (`web/src/lib/turns.ts`, shared with the node settings window), a save takes one, an older answer is dropped, and the rules are read again after a save.
- The rules were read only on opening; an open panel now reads them every 5 s while the page is visible, keeping the viewer's edits.
- When the last waiting job of a lane started, the lane and the panel open under it went, with its focus and what was typed. One panel is now mounted where the lanes are (`OrderPanel`), hanging under the button it was opened from by CSS anchor positioning (`.pop-opener`), at the top right of the lanes where that button has gone or the browser cannot anchor; closing gives the focus to that button, else another Order button, else the lanes.
- Design system: the panel's sizes are tokens (`--pop-width`, `--pop-height` in tokens.css, within the user's agreement of 2026-11-13 on panels and windows), and the order rules' chosen parts use `--chosen-line`. One segmented choice and one stepper for the window, the panel and the Statistics page (`ui/Segmented.tsx` with `small`, `ui/Stepper.tsx` with `step`); the switch in `ui/Switch.tsx`; `ui/Controls.tsx` and `--shadow-mark` are gone.
- Seen with the `order` scene of `npm run dev` in Chrome at 1440 px (the panel 4 px under its button, right edges equal) and 390 px (in a 390 px frame, nothing past the edge), no console errors.

## 1.17.3 - 2026-11-13 - patch
- The line, fixes from Sol's review of 1.17.1, each first shown by a failing test: a move cleared the `priority` a row had from a move before pins existed, so a row others were pinned to lost its place (A, B, C, D at 4, 3, 2, 1, A down, then C first gave C, B, D, A, not C, B, A, D); a move now leaves `priority` alone, as the pin already sets the moved row's place.
- Moving two rows of one place back and forth halved the room between their `pin_order`s each time, and on the 52nd move the middle was one of the ends, so the line came out wrong. When there is no middle left, the rows of that place are numbered 0, 1, 2 again in the same write (`line_moves.OTHERS`, `line_moves.write`); a test moves two rows 200 times.
- `usual.lengths` read every passed run of the projects in line (1000 runs for one queued job) inside the claim's `BEGIN IMMEDIATE`. It now looks up each project, job, command and place in time once, in one query per kind passed as JSON, and each lookup stops at the 20 runs it counts; ten times the history now takes about the same work (a test counts SQLite's steps), and the query-count tests still hold.

## 1.17.2 - 2026-11-13 - patch
- Dashboard: the queue order settings (M14.15), option A of the mockup the user picked. An Order button on every waiting line's heading (and under the lanes when nothing waits) opens a panel anchored to it (`web/src/features/order/`, `ui/Float.tsx`): the rules as a ladder, strongest first, so which rule wins is on the page (by hand, levels added up, fair turns, shortest first, arrival; Sol's point), with the switches for fair turns and shortest first at their rank and aging with its minutes inside Levels; then a level per project, branch pattern and GitHub workflow and one for GitHub runs, High, Normal or Low, a level the CLI stored outside those shown as its number. Changes are a copy until Save ("Unsaved changes"), which posts only what differs; "Reset to defaults" asks twice; with the dashboard's controls off the panel opens read-only.
- Each waiting row says why it stands where it does, as a second line with the rule's icon ("ahead: project high; fair turn 1; usually 4m"), from `order`; the coordinator's full `place_reason` is its tooltip and on the job's page.
- Design system in code: a switch, the segmented choice as a radio group with arrow keys (the Statistics page's period choice uses it too) and a number stepper (`web/src/ui/Controls.tsx`).
- The stand-in API for `npm run dev` answers `/api/queue/rules` and has an `order` scene; `MULEBOX_MOCK_CONTROLS=off` (from the node settings window) also makes the rules read only.

## 1.17.1 - 2026-11-13 - patch
- The order of the line, as the user decided (design.md, Order of the line): a move by hand pins only the moved job (`front`, or just ahead of or behind another job's place, in new columns `pin_side`, `pin_job`, `pin_order`, coordinator/line_moves.py), so a later rule change still orders the rest; 1.17.0 wrote the whole visible order into every waiting job. A pinned job whose neighbour left the line keeps that place. GitHub slots, upgrades and `boost` move the same way.
- Shortest first counts a job with no past runs as the median of the known lengths in line (none known: arrival), not after every known job.
- A workflow level: the runner's job-started hook sends GITHUB_WORKFLOW with `reserve`, kept as `jobs.workflow` (schema 22, migration 21 -> 22), `workflows` in the rules, `mulebox queue rules --workflow NAME=LEVEL`, `/api/queue/rules`, and `place_reason`.
- A long line is read in a fixed number of queries: the usual lengths of every row at once (`usual.lengths`), one read of the line per request, shared with the waiting reasons, `upgrades.ahead_of` and a GitHub slot's grant. Found by Sol: 6000 waiting jobs with shortest first took 4.4 s inside the claim's transaction; now 0.2 s. A test bounds the queries.
- Aging is said in whole steps (`waited 30m or more +1`), and the dashboard redraws on a changed `place_reason` or `moved`, so it redraws when aging changes the order, not every minute.

## 1.17.0 - 2026-11-13 - minor
- Order rules for the line (M23.3, M24.4; design.md, Order of the line): a level per project (`mulebox project priority <project> low|normal|high|-3..3`) and per branch or pattern, a level for GitHub runs, aging (default every 30 min adds a level, so nothing waits for ever), fair turns between projects (counting what each already runs) and shortest first from `usual`, set with `mulebox queue rules` or `GET|POST /api/queue/rules` and kept in the coordinator's `meta`, never in `.mulebox.yml`, so a project cannot raise itself. Moves by hand still come first, arrival last. One order (`coordinator/line.py`) for claims, GitHub grants, upgrades, positions and moves, read in the claiming transaction. With the defaults the line is exactly the old one; while a rule is on, `status`, `queue` and the dashboard give each waiting job's `place_reason` and `order`. The dashboard's settings page is M14.15.

## 1.16.5 - 2026-11-13 - patch
- AGENTS.md hard rule 11 (the user's): every model loads the frontend-design skill before any UI step, the lead agent too when it merges or checks UI work, and every subagent prompt that touches UI says so.

## 1.16.4 - 2026-11-13 - patch
- Roadmap: M14.14 (node settings window) and M23.9 (config reload) done on the real node from the dashboard in real Edge: slots 2 to 3 reached node.toml with no restart, three jobs ran at once, and back to 2 showed pending until the node's next check-in. M23.4 (node priority) still needs a second node.

## 1.16.3 - 2026-11-13 - patch
- Node settings window, from Sol's review, each fault first shown by a component test (`NodeSettings.live.test.tsx`, with answers given in a chosen order):
- An edit made while a save was on its way was lost: the controls stayed usable, and the save's end emptied all edits. Now the stepper, the priority choice and "use the suggested" take nothing until the save is back, and a save forgets only the edits it sent (`unsent` in `web/src/lib/nodeSettings.ts`).
- Answers could overwrite each other out of order: a read asked before a save and answered after it brought the old values back, and a save's late answer brought "pending" back after a read had shown the change taken. Every request now takes a turn and an answer older than the newest turn is dropped; reads wait while a save is on its way, and after every save or drop the node is read once more.
- An open window went stale: it read again only when slots, priority or the pending mark of its row changed. It now also follows the row's state (offline, paused), jobs and version, and asks every 5 s while open and visible, as a failed write leaves the row's pending mark as it was and only the settings answer carries the error. A slow answer gets no second request on top; a failed read says so and the words go once one works; the viewer's edits are kept through every read.
- Design system: `--scrim`, `--window-width` and `--chosen-line` are tokens in `docs/design-system/tokens.css` (the user's agreement of 2026-11-13 to windows and panels in the system); theme.css only names them, where it had typed the 72%, the width and the line itself. Noted in design-system.md, Components.
- Seen in headless Edge on the `settings` scene of `npm run dev` at 390 and 1440 px, both themes: nothing past the edge, the window 800 px wide at most, the scrim and the accent line as before, no console errors; a save read "3 pending", then "3 now" by itself.

## 1.16.2 - 2026-11-13 - patch
- Dashboard: the node settings window (M14.14), the user's pick "Suggested and yours": a settings button on every machine's row (Machines box and Machines page) opens a centred window that is one table, each setting with what mulebox suggests and why, the viewer's value (slots as a stepper from 1 to 64, priority as Preferred, Normal or Fallback with one line on what the chosen level means) and what the node runs with, then what the node reports, locked (version, state, cores, what it offers). An edit reads "unsaved" until Save and "pending" only after Save, until the node took it; a pending setting can be dropped; a change the node could not write shows its reason; a taken suggestion is said to be a fixed value. A node on an older mulebox says "upgrade it first" and a dashboard with its controls off says so, both with nothing to change. A machine's row carries a small clock while a change waits. One card per setting when narrow, 44 px controls on touch and under 520 px.
- Design system parts in code: `web/src/ui/Window.tsx` (dialog semantics, Escape and a close button, focus in on open, kept inside and given back to the opener, the page under it inert), `Stepper.tsx` (typed values, out of range refused with the range said) and `Segmented.tsx` (a radio group moved by arrow keys); a scrim, a window width and the chosen part's accent line named once in theme.css from tokens.
- `npm run dev`: node settings in the stand-in API (`web/dev/settings.ts`) and a scene for them (`MULEBOX_MOCK_SCENE=settings`, `MULEBOX_MOCK_CONTROLS=off`). A scene no longer stops the dev server: the stand-in history could not be made from a scene's empty list of finished jobs.
- Not in the window, as no route gives them: a node's toolchains and roots. The mockup's "New jobs" switch is left to the Pause button beside the settings button.

## 1.16.1 - 2026-11-13 - patch
- node.toml written from afar (`worker/node_file.py`), from Sol's review: a file over 1 MiB is refused with the reason rather than read in part, as the write would have replaced it with its first MiB; a setting's trailing comment is kept (`slots = 2 # leave room` becomes `slots = 3 # leave room`); a quoted key (`"slots" = 2`, `'slots' = 2`) is taken for its setting, where before a second `slots` line was added and the change stayed pending with an error.
- design.md, Node settings: the slot suggestion, the level names with the 30 s wait, and slots and priority alone from afar marked as the user's decisions of 2026-11-13.

## 1.16.0 - 2026-11-13 - minor
- Node settings from afar (M23.9, M23.4; the user's ask for a settings window per node, M14.14): `mulebox machine config <name> [--slots N] [--priority preferred|normal|fallback] [--cancel] [--wait]`, the `node_settings` request and `GET|POST /api/machines/<name>/settings` show a node's slots and priority, what waits, and a suggestion from its cores and memory (about 4 cores and 6 GB a job), and change them. The truth stays in each node's node.toml: the coordinator holds the change (`workers.wanted`, schema 21), the worker gets it with its next claim or heartbeat reply, writes it into its own node.toml through safefile (a symlink refused, comments kept, checked with the service's own reader) and reports what it has (`settings` in claims and heartbeats), which clears it. Only slots and priority: capabilities and `[job_env]` stay hand edits, as a wrong one fails jobs and `[job_env]` reaches every job's processes. A worker older than this one is refused with "upgrade it first".
- Config reload (M23.9): the worker reads node.toml again within 2 s of a hand edit and takes `slots`, `priority` and `capabilities` from the next claim, with no restart; a lower count stops no running job, a file that does not read keeps the old values, other changed fields are logged as needing a restart.
- Node priority (M23.4): `priority` in node.toml (`normal` if left out); a node leaves a job to a free, online, unpaused node ranked above it that offers what the job needs, for 30 s at most. Shown in `mulebox machine list` and the dashboard's machine rows (`priority`, `settings_pending`).
- `common/config_node.py`: node.toml's `[dashboard]`, `slots` and `priority` reading, out of config.py to keep it under 300 lines; `node_config_from` reads a node config from parsed TOML.

## 1.15.4 - 2026-11-13 - patch
- Roadmap: the Down meter seen on the deployed dashboard in real Edge with a drill job's large pip download (M23.11); a real CI cache restore stays open.

## 1.15.3 - 2026-11-13 - patch
- The Down meter, fixes from Sol's review of 1.15.1: a GitHub run's figures now read "at least 12.0 of 41.0 MB" (and "at least 18.0 MB so far") on the card itself, not only in a hover title that touch screens never show. A size with nothing counted yet (pip's `Downloading torch (906 MB)`) drew a definite 0% meter and read "906 MB in all", as if finished; a share now needs both figures, so it is the open, dashed track with "906 MB to download". On a narrow card (390 px, a frozen and boosted GitHub run with its marks and menu) the amount squeezed the track away and spilled; the row now wraps, putting the amount on its own right-aligned line under the track (`.meter-wrap`, components.css). Seen in headless Chrome at 390 and 1440 px in both themes with the `downloads` scene, which gains a frozen, boosted run and a size-only download.

## 1.15.2 - 2026-11-13 - patch
- Download readings, fixes from Sol's review of 1.15.0: junk that looked like progress (`| | 10% of ... MiB`, a size of 400 nines) raised out of log processing; numbers are now bounded, a size must be finite, and `download_lines.parse` never raises. An isolated runner at 2 KiB/s read as stalled, as traffic under 4 KiB/s counted as none: any byte, in its traffic or its printed figures, now counts. Playwright's tenths (one line in 102 s for 1 GiB at 1 MiB/s) read as stalled between them: its lines alone now judge against twice the longest gap seen, and say nothing before the first. A named end (`..., done`, uv's `Downloaded torch`) cleared another package's reading; it now ends only its own. Image readings never ended: they end at their total, and when pullnoise.py sees every layer with its data, before a long extraction.
- Docs: design.md, Downloads.

## 1.15.1 - 2026-11-13 - patch
- The download meter on a running job's card (M23.11), option A of the three mockups, the user's pick: a "Down" meter under Cores on agent jobs and GitHub runs, shown only while `doing.download` is there. It fills when the total is known and is an open, dashed track when not, with "Downloading <what>" and the speed as two facts on a line below, which wrap at 390 px. Once the worker counts the download as stopped, the fill and a warning icon take the warning colour and the line reads "No bytes for 75 s", from `quiet_s`. The speed is the job's own measured traffic first, then what its tool printed; the node's traffic only when there is nothing else, and then named "whole node". A GitHub run's figures are announced as "at least", as its runner writes output in blocks. Not load, so it keeps one solid fill in the Rainbow style too. `web/src/lib/download.ts`, `web/src/features/jobs/DownloadMeter.tsx`, with tests; seen in headless Chrome at 390 and 1440 px in both themes and both meter styles against the stand-in API (`MULEBOX_MOCK_SCENE=downloads`).
- Fixed: `npm run dev` with any `MULEBOX_MOCK_SCENE` did not start, as a scene has no finished jobs for the stand-in history.

## 1.15.0 - 2026-11-13 - minor
- Download readings (the user's ask, M23.11): a running job says what it is downloading, how much of how much, how fast, and whether it waits on the network or stalled, so a cache restore at 0.6 MB/s over the node's VPN, at no CPU, does not look hung. `download` in a heartbeat's `activity` (`common/download_watch.py`), in `mulebox status`, check-ins and a card's `doing` on the dashboard, sent with the heartbeats that already go. Read from the lines tools print (`common/download_lines.py`): GitHub's cache restore, setup-python and setup-node tool downloads, pnpm, pip, uv, Playwright and image layers; a CI run's at the times its runner stamped them. An isolated runner's own traffic is measured (its container's network); elsewhere the node's is shown and never judged. A card's fingerprint follows it in 5% steps. The card's look is for later.

## 1.14.5 - 2026-11-13 - patch
- Mockups (docs/design-system/mockups-2026-11-13.html): node settings, download progress on a job card and queue order, three options each, drawn by a Fable subagent and reviewed by Sol. The user picked node settings C (suggested and yours), download progress A (a second meter) and queue order A (an Order button on the line).

## 1.14.4 - 2026-11-13 - patch
- Design system: a switch, a segmented choice, a number stepper, an anchored panel and a window, with `--shadow-2` now under every floating surface, not menus alone (the user's agreement), for the node settings and queue order screens.

## 1.14.3 - 2026-11-13 - patch
- CI: `SEGMENT_DOWNLOAD_TIMEOUT_MINS: 1` for the whole workflow (M23.11, first step): over the node's slow VPN link a GitHub cache restore in setup-python or setup-node stalled for actions/cache's default 10 minutes at 0% CPU; now it gives up on the cache in a minute and installs without it. A test keeps it. The node's traffic keeps the VPN (the user's call).

## 1.14.2 - 2026-11-13 - patch
- ssh calls send a keepalive every 10 s and give up after 3 unanswered (`common/ssh.py`): when the node went down mid-check, `mulebox check` sat silent for over 10 minutes waiting for the operating system to drop the connection; now the call fails in about 30 s and the client's "connection lost, reconnecting" shows. A quiet job is not affected, as the node's ssh answers the keepalive.

## 1.14.1 - 2026-11-12 - patch
- Roadmap: M23.11, CI package caches without the slow download: GitHub's cache restore over the node's VPN tunnel stalls and holds a setup step for actions/cache's 10-minute timeout; first a 1-minute timeout, then caches kept on the node per isolated place.

## 1.14.0 - 2026-11-12 - minor
- A pass on GitHub (M24.6, `client/github_status.py`): with `github_status: true` in `.mulebox.yml`, `mulebox check` posts its result to the commit it ran on as the status `mulebox/<job>` (success, failure, or error when the job gave no result), so a pull request shows it and it can be a required check. Only when the files are exactly a pushed commit (clean worktree, HEAD on a remote-tracking branch), settled before the job is sent; posted by the dev machine's own `gh`, so nothing reaches in to the node. Not with `--detach`. A commit status, as a check run needs a GitHub App.

## 1.13.10 - 2026-11-12 - patch
- Roadmap: M24 (Answers an agent can trust), from similar tools read with the user (macserve, gatehaul, remote-dev, crabbox, local-ci): proof that tests ran, rerun from the failed stage, files back, fair turns between projects, one job across slots, a pass on GitHub, a fix on every error. M23.5 gains a health check before jobs. Signed results, fixed Apple recipes, per-machine rules and patches back parked; a Stop hook dropped (the user's call).

## 1.13.9 - 2026-11-12 - patch
- Roadmap: M21.5 (CI on macOS) done: the `macos` job passed on GitHub's macOS machine on every run since 1.13.5.
- Roadmap: M23.6's open point closed: a worker restart on 1.13.8 during a real CI run took under a second, and both jobs in isolated runners were taken over and passed.

## 1.13.8 - 2026-11-12 - patch
- A worker restart with a CI job in an isolated runner took systemd's full 90 s and ended in a timeout (seen in the drill of 1.13.7 on the node): with `--sig-proxy=false` the `docker run` client ignores SIGTERM, so it held the worker's stop. The worker now kills its own client when it leaves a container to the next worker; that ends only the client, the container runs on (checked on the node) and Docker still removes it when it ends.

## 1.13.7 - 2026-11-12 - patch
- An isolated runner's container outlives a worker restart (M23.6, `runners/place_handover.py`): a deploy removed every place's container, also one whose one-job runner GitHub had just given a job, which then hung for about 10 minutes. On stop a container is now kept if its job has asked or GitHub refuses to delete its runner (it has given it a job); only one whose runner GitHub deleted is removed, so no job slips in between. It runs with `--sig-proxy=false`, so the worker's stop signal does not reach it, and the next worker follows it, answers its job if nothing has (same reservation key), and ends its round. Upgrades that wait for busy places were weighed and left out: GitHub can hand a runner a job between the check and the restart (design.md, Worker restarts).

## 1.13.6 - 2026-11-12 - patch
- docs/design-system.md names the copy button of 1.13.3 and 1.13.4: its icons (`copy`, then `check`), and the long line it sits beside, cut with an ellipsis, whole in its tooltip.

## 1.13.5 - 2026-11-12 - patch
- The macOS test fix of 1.13.3 covered one test of a stopped process group; a second, stopping a group with a child, failed the same way on GitHub's macOS machine. Every test that checks a stopped group is gone now gives its last process a few seconds to be reaped.
- Roadmap: M23.6 names an open issue seen while deploying 1.13.3 with CI starting: a worker restart removes isolated places' containers even when GitHub has just given their runner a job, which then hangs for about 10 minutes.

## 1.13.4 - 2026-11-12 - patch
- The copy button of 1.13.3 did nothing on the dashboard's LAN address: over plain HTTP the page is not a secure context and browsers give it no clipboard API (seen in Edge on the node). It now falls back to copying through a hidden text field.

## 1.13.3 - 2026-11-12 - patch
- Dashboard: a running job's card cut a long GitHub step name (such as `Run actions/setup-python@` and a 40-character commit) only past the card's edge, which also pushed its Cores meter out. The step now ends in an ellipsis inside the card, its whole name in the tooltip, with a small button beside it that copies the whole name (`web/src/ui/Copy.tsx`, reusable for any long line).
- A macOS test of stopping a group left by an earlier worker read the group as alive while its last process, reparented, was still a zombie waiting for launchd (seen once on GitHub's macOS machine). It now gives the group a few seconds to go.

## 1.13.2 - 2026-11-12 - patch
- The macOS node work (built in its own branch as 1.3.0 to 1.10.1) and the isolated runners (1.3.0 to 1.5.0) were merged into one line: the Mac commits were replayed after 1.5.0 as 1.6.0 to 1.13.1, each keeping its kind of bump, with the versions in their log entries, roadmap lines and docs renumbered to match. The conflicts were in runner management, where both sides changed the same code: the Mac side moved runner services behind `mulebox/services/`, the isolated side added runners with no service; both kept.
- A Mac test checked that a job runs at niceness 5, which holds only when the test process itself is not niced; under a parallel run another test had raised it, and the job read 10. It now checks five above its own.

## 1.13.1 - 2026-11-12 - patch
- From Sol's review of 1.13.0 (M22.4): with a Podfile and no workspace yet (a fresh checkout), init tests the workspace `pod install` makes, not the bare project; a workspace's listed projects (`contents.xcworkspacedata`) give their schemes and platforms; a project with no shared scheme beside a `Package.swift` falls back to `swift test`.
- A watchOS, tvOS or visionOS app is told to pin its simulator runtime, as a job without a pin gets an iOS one; the note on the scheme says the destination is worked out from every target. A React Native app's `ios/` or `macos/` beside a gate already found is named, not left out silently.
- docs/install.md: each Xcode's license, first launch and runtimes with its own `DEVELOPER_DIR`, as the commands otherwise use the selected one, which can be the Command Line Tools.
- Not changed: choosing the destination from the chosen scheme's own targets would need reading the scheme's build references; the note asks to check it instead.

## 1.13.0 - 2026-11-12 - minor
- `mulebox init` for Apple platforms (M22.4, `client/init_apple.py`): for an `.xcworkspace` or `.xcodeproj`, `xcodebuild test` of its shared scheme (the one named after it, else the first), in the job's own simulator when a target builds for iOS, watchOS, tvOS or visionOS (`SDKROOT`, or `SUPPORTED_PLATFORMS` of an `auto` target), else on the Mac, with the job's DerivedData, the Swift package cache and no signing; `pod install` and `cache-cocoapods` for a Podfile; `swift test` for a `Package.swift` alone. It pins the Xcode the dev machine selects. `Pods/` and `DerivedData/` are not parts of a project.
- docs/install.md: Apple builds on a Mac node, what a person prepares once (Xcode in `/Applications`, its license and first launch, simulator runtimes, CocoaPods).
- From Sol's review of 1.12.0 (M22.3): the CocoaPods cache is shared by a project's branches, and CocoaPods empties one another version wrote, so agents' docs say to keep one CocoaPods version per project. SwiftPM locks its own cache, so a shared one is safe.

## 1.12.0 - 2026-11-12 - minor
- DerivedData of its own per job on a macOS node (M22.3): every Mac job gets `$MULEBOX_DERIVED_DATA`, a folder in its job folder, for `xcodebuild -derivedDataPath`, so jobs never share build products and the cleanup removes it with the job (`xcode.derived_data_env`).
- Package caches `cache-spm` (Swift packages) and `cache-cocoapods`, per project like the others: CocoaPods reads `CP_CACHE_DIR`; SwiftPM reads no setting, so the job's log says to pass `$MULEBOX_CACHE_SPM` as `-packageCachePath` or `--cache-path`. Agents' docs, the contract and the skill say how.

## 1.11.1 - 2026-11-12 - patch
- From Sol's review of 1.11.0 (M22.2): the scan asks each Xcode for its runtimes, and a job's simulator is of a runtime its own Xcode can use (the pinned one, else the newest), so a job pinning an older Xcode no longer gets a newer runtime it cannot run.
- The device is the highest model number of the runtime's iPhones (or of its devices), not simctl's first: simctl can list an iPhone XS before an iPhone 16.
- A device list from `simctl` that cannot be read is an error, so the cleanup is tried again, rather than an empty list that counted as removed and left the simulator behind.

## 1.11.0 - 2026-11-12 - minor
- A simulator of its own per job on a macOS node (M22.2): a job with `needs: [simulator]`, or a pinned runtime (`toolchain: {simulator: "iOS 18.2"}`), gets one, made by its script's first lines (`xcrun simctl create mulebox-<job id>`), its id in `$MULEBOX_SIMULATOR`; without a pin, the newest iOS runtime's newest iPhone. A runtime the node lacks exits 5, naming the ones it has (`worker/simulator.py`).
- The cleanup removes it by name on every outcome, before the job's containers and folder, and is tried again if `simctl` fails; a worker that starts removes every `mulebox-job-...` simulator an earlier one left, and no other. With no Xcode nothing is asked.
- The Xcode scan keeps the runtimes it found (with their device types) for the jobs, so choosing one runs nothing in the worker's loop. A Mac with a runtime offers the capability `simulator`; `mulebox doctor` fails a pinned runtime no online Mac has. `xcode.parse_runtimes` is gone: one parser, in simulator.py.

## 1.10.1 - 2026-11-12 - patch
- From Sol's review of 1.10.0 (M22.1): a job that pins an Xcode takes it from the worker's last scan, so a claim no longer runs `xcode-select` (twice, up to 10 s each, in the worker's loop); a bundle removed since the scan counts as missing. Before the first scan has finished, the node is looked at once, as before.
- A pin and an Xcode's own version are one release with trailing zeros aside (`16.2` is `16.2.0`), in the job and in `mulebox doctor` (`versions.same_release`).

## 1.10.0 - 2026-11-12 - minor
- Xcode as a toolchain on a macOS node (M22.1): a project pins one, `toolchain: {xcode: "16.2"}`, and its job gets that Xcode's `DEVELOPER_DIR`; mulebox does not install Xcode, so a version the node lacks exits 5 before anything runs, naming the versions it has (`worker/xcode.py`).
- A Mac worker reports its Xcodes (every `/Applications/Xcode*.app` and the one `xcode-select` points into), their SDKs and the available simulator runtimes beside its toolchains, from a scan beside its loop every 5 minutes (one `xcodebuild` per Xcode can take seconds, so a claim never waits on it; a runtime added or a failed probe shows up by the next scan), and offers the capability `xcode`, which a project pinning one needs. `mulebox doctor` lists each Mac's Xcodes, SDKs and simulators, fails a pinned version no online Mac has, and says a job does not install it. The scan beside the loop and the list in doctor came from Sol's review.
- `tests/conftest.py` keeps the tests from reading the dev machine's own Xcode; `command.run` takes an environment.

## 1.9.2 - 2026-11-12 - patch
- CI runs the Python suite on GitHub's macOS machine too (M21.5): a `macos` job on `macos-15` with Python 3.13, beside the Linux matrix, as a Mac can now be a node. A pinned version rather than `macos-latest`, so the machine changes only when we say; tests/test_ci_workflow.py checks the job is there.

## 1.9.1 - 2026-11-12 - patch
- From Sol's review of 1.9.0 (M21.4): the dashboard's metrics imported the service manager's `for_platform` over the machine readings' own, so a dashboard started with no `/proc` given would have failed to sample; the two are now kept apart, with a test.
- A runner's agent group on a Mac is signalled only when launchd's pid leads a group and runs the agent's own `run.sh`, so a reused pid is never paused; a resume that cannot reach a running agent is an error and is tried again, not taken as done.
- Whether a run is alive on a Mac: the line must start with the runner's own `bin/Runner.Worker`, so a folder with a space in it still matches and a `tail -f` of that file does not. The agent's group is asked of launchd once and kept while it lives, rather than every round.

## 1.9.0 - 2026-11-12 - minor
- GitHub runners on a macOS node (M21.4): each is a launchd agent, `mulebox-runner-<name>`, which runs the runner's `run.sh` as the systemd template does (`RUNNER_MANUALLY_TRAP_SIG`, kept alive, 5 min to stop, `nice 5`), written by `services/launchd_runners.py`. `runner add` downloads the `osx-arm64` or `osx-x64` runner and checks it against its own checksum in the release notes.
- A runner's service goes through `mulebox/services/` on both systems (`runner_check|start|stop|restart|state|freeze|boost|group`), so `runner add|list|remove|caches`, pause and boost, and the worker's supervision no longer call `systemctl` themselves; `runner list` says `running` or `stopped`. On Linux the same commands run as before.
- On a Mac, whether a run is alive is read from `ps` (no /proc), its CPU from the agent's process group and the engine's numbers for its containers, its memory in the dashboard's jobs' memory too; pause stops the agent's group (SIGSTOP), and a stop or restart continues it first. A first process that leads no group of its own is never signalled as a group. Boost raises only the run's containers there.

## 1.8.2 - 2026-11-12 - patch
- From Sol's review of 1.8.0 (M21.3): a job's CPU on a Mac counts its exited children (`ps -S` adds a reaped child's time to its parent), so a build of many short compiler runs no longer reads as idle; one `ps` listing serves every job of a round, with a 3 s limit, so a slow `ps` holds the worker loop up once rather than once a job.
- The kernel's host port is taken once rather than at every sample, which added a reference to it each time; the 32-bit tick counters of each core are unwrapped, so a wrapping one no longer reads as an idle machine.
- The engine's socket follows the `docker context` in use (`DOCKER_CONTEXT` included) before the usual socket, so with Colima chosen beside Docker Desktop the readings come from the engine that runs the containers. A container whose memory the engine does not give makes the dashboard's jobs' memory unknown, not smaller.

## 1.8.1 - 2026-11-12 - patch
- From Sol's review of 1.7.0 (M21.2): a worker that restarts on a Mac stops a job's process group only while its first process is still the recorded one; a group whose first process is gone, or that `ps` cannot read, is left alone (a group id is reused, so it could be another program's), and the record kept when `ps` failed.
- A job's command waits behind a gate until its record is on disk, so a worker killed in between leaves a shell that exits 75 and runs nothing; a record that cannot be written refuses the job.
- `common/safefile.py`: small files written and read relative to a folder descriptor from safepath (`open_dir`), never through a symlink. The job records use it, and so do the runner folder's files and reservation, which had their own copies.
- One `signal_group` for both executors: EPERM (a group of unreaped exited processes on macOS) counts as gone for running jobs too, not only for orphans. A stop sends SIGCONT after SIGTERM, so a frozen job can take it. A stop blocks for the grace time as `systemctl stop` does on Linux; that stays.

## 1.8.0 - 2026-11-12 - minor
- Readings on a macOS node (M21.3): `common/host.py` gives the machine's cores, memory, swap and network the same way on both systems, from `/proc` on Linux and from macOS itself (`common/darwin_host.py`: the kernel's core counters through ctypes, `vm_stat`, `vm.swapusage`, the `en*` interfaces of `netstat`). The load a worker reports, its activity meter and the dashboard's graphs read through it; on Linux nothing changes.
- A job's own readings on a Mac: its process group's CPU and memory from one `ps` listing, each process keyed on its own so a new one counts from nothing (`worker/darwin_jobs.py`), and its containers' CPU, memory and traffic from the Docker engine's API (`worker/docker_stats.py`), asked beside the loop. Anything unknown stays unknown, never idle. The dashboard's jobs' memory sums the recorded groups and the containers.
- `common/docker_socket.py`: one place that finds the engine's socket, `DOCKER_HOST`, `/var/run/docker.sock`, else the docker context (Colima), for the dashboard and the readings.

## 1.7.0 - 2026-11-12 - minor
- Jobs on a macOS node (M21.2): `worker/darwin_exec.py` builds on the process-group executor. Each job leaves a record of its group in `<staging>/job-groups/` (through safepath), so a worker that restarts finds and stops the groups an earlier one left, and a record whose group id now belongs to another process is only removed. Jobs run under `nice -n 5`, the Mac's counterpart of a unit's lower CPU weight; boost reaches only a job's containers there, as only root can raise a priority again. A group of exited, unreaped processes (EPERM on macOS) counts as stopped.
- Pinned Node.js installs the build for the node's own system (`node_build`: `linux-x64`, `darwin-arm64`); `download.linux_arch` is now `cpu_arch`, beside `system_name`.

## 1.6.1 - 2026-11-12 - patch
- From Sol's review of 1.6.0: a launchd agent is looked for in both the screen session (`gui/<uid>`) and the background one (`user/<uid>`), so one loaded over ssh with nobody at the screen is still restarted, stopped and moved after someone logs in, never left running beside a second copy.
- install.sh, with no `MULEBOX_PYTHON`, takes `python3` only if it is 3.12 or newer, else the newest `python3.14`, `python3.13` or `python3.12` on PATH: Homebrew's `python@3.13` installs `python3.13` alone, and a Mac's own `python3` is older.

## 1.6.0 - 2026-11-12 - minor
- A Mac can hold mulebox's services (M21.1, the user's ask): `mulebox service install|restart|stop|status|logs` drives systemd user units on Linux and launchd agents on macOS (`mulebox/services/`). install.sh accepts macOS (Homebrew's folders on PATH, `xcode-select` and `brew` hints, bash 3.2) and hands the services to `mulebox service install`, so the bundle no longer carries `systemd/`. Every message and doc names `mulebox service ...` rather than `systemctl` or `journalctl`; the upgrade waiter starts through the same module. `common/command.py` runs short system commands for both.

## 1.5.0 - 2026-11-12 - minor
- An isolated runner can run several jobs at once (the user's ask): `--count N` on `runner register --isolated` and `runner add --isolated` makes a group of places, `<name>`, `<name>-2`, ..., each with its own container, slot and tool cache. Registering again with a larger count adds only the missing places, so the existing one keeps its warm cache; removing the runner removes the whole group. mulebox's own CI ran its three jobs one after another, 4m 28s warm against about 1 min on GitHub's machines.

## 1.4.4 - 2026-11-12 - patch
- Roadmap: M23.6 done. mulebox's own CI passed on its isolated runner, 4m 28s warm with its three jobs one after another; the first run took 20 min, most of it downloading Python 3.13 and Node 22 into the new runner's tool cache over the node's link.

## 1.4.3 - 2026-11-12 - patch
- A CI card on an isolated runner said "Cores: measuring" for its whole run (the user's report): the meter read the runner's systemd service, which a runner in a container does not have. It now reads the job's container, found from the runner's marker, its id asked of Docker once per container.

## 1.4.2 - 2026-11-12 - patch
- Found by mulebox's first CI run on its isolated runner: the two matrix jobs of one run share their run, attempt, job name and runner name, so the second found the first's finished reservation and was failed ("ended (passed) before it got a slot"). An isolated runner now sends a reservation key of each job's own, from its one-job runner's name. A host runner running two matrix jobs one after the other has the same key; not changed here.
- The test of the container's hook ran the real script with a refusal, and under a real runner it found the `Runner.Worker` running the tests among its parents and killed it ("mulebox: refused"). The test's copy now looks for a name no process has.

## 1.4.1 - 2026-11-12 - patch
- mulebox's own CI runs on the node (the user's ask, M23.6): the owner's own runs of `ci.yml` go to an isolated runner, `mulebox-ci`, and a fork's pull request or any run another account started stays on GitHub's machines, so a contributor's CI still runs. The release stays on GitHub's machines. The repository variable `CI_RUNS_ON` moves the owner's runs back with no code change. The rules test and docs/releasing.md now allow exactly that route and nothing else self-hosted.
- Drilled on a throwaway private repository first: a job with checkout and setup-python passed in its container with no Docker socket, no capabilities, `sudo` refused, only its three folders mounted and the dashboard out of reach; the second run took 31 s, setup-python 0 s from the tool volume. With the runner's accounts set to another name, the run failed in 13 s with no step run, `if: always()` included, GitHub showing mulebox's reason, and the next run passed. `runner unregister` left no container, folder, volume or runner on GitHub.

## 1.4.0 - 2026-11-12 - minor
- Isolated runners, the second layer for public repositories (the user's ask, M23.6): `mulebox runner register --isolated` (or `runner add --isolated` on the node) runs every GitHub job in a fresh container, removed when the job ends: no folder of the node, no Docker socket, no capabilities, `no-new-privileges`, limits on memory and processes, half the CPU weight and a network of its own. No token: the node's `gh`, signed in as the repository's admin (the user's call over a token file), makes a one-job runner per job (`generate-jitconfig`), whose configuration goes in on stdin. The image is GitHub's runner image with git, curl and shellcheck, built once per runner release, so a job starts in about 10 s; a tool cache volume per runner keeps setup-python and setup-node downloads. The container's hook hands the job's GitHub values and event to the node, which runs the guard and reserves the slot outside the job's reach; a refusal kills the job in its container. Pause and boost act on the container. A slot still awaited when its container ends is given up, so the next, idle container never holds it. `runner list` shows `isolated`, `runner remove` takes no token. A plain runner still refuses a public repository.
- Fixed from Sol's review before release: each round gets its own `io` folder and waits out a decision still in flight, so a late "allowed" for one job can never reach the next (a guard bypass otherwise); the runner's `_diag` files are opened one folder at a time, never through a symlink and only as regular files, with bounded reads (`runners/diag_files.py`, for host runners too), so a job cannot make the node copy its own files, such as its `gh` sign-in, into a log, or block it on a FIFO; a round cleans up whatever fails (container, unused one-job runner, slot, marker), and removes its container even when only the `docker` client died; files the container's user wrote are given back to the node's user before they are deleted (worker/reclaim.py); `runner remove` stops the runner's rounds first and waits for the current one to end; a runner's one-job runners on GitHub are found by exact name, so removing `build` never touches `build-fast`'s.
- Docs: install.md, README, agents.md, design.md and interfaces-m3.md say what an isolated runner needs (Docker, the node's `gh` as admin), what a job gets, and what it does not cover (a shared kernel, the network beyond the firewall, no Docker in jobs).

## 1.3.0 - 2026-11-12 - minor
- The guard, the first layer for running public repositories on mulebox's runners (the user's ask, M23.6): every runner's job-started hook now refuses a fork's pull request, a follow-on run of one, a run started by a comment on a pull request and a job with no readable event file or metadata, before it holds a slot and before any step, container or Docker build of the job runs. A failed hook alone lets later `if: always()` steps run (Sol's review, read in StepsRunner.cs), so a refusal also kills the runner's `Runner.Worker`. It fails closed (Sol's second review): it runs before the node's config is read and finds its runner from the hook's own path, a missing or unreadable `.mulebox-runner.json` refuses every job, a job whose process it cannot find is held in the hook, and the hook script kills the job when mulebox fails in any other way, reading its parent from /proc or ps and waiting it out when it cannot tell (Sol's third review); a held hook ends with the job's process, leaving nothing behind. The reason is written to the job process's stderr before the kill, so GitHub shows it as the failed job's annotation (its own log is never uploaded). Proven on a real runner of a throwaway private repository: an `if: always()` step never ran on a refused job. `runner add` on the node now needs `--actors`. `runner register` records the account `gh` is signed in as (`--actors` to name others), and the hook refuses a run any other account started or re-ran. Read in GitHub's runner source first: the hook runs before anything of the job, and its environment cannot be set by the workflow. Fork rules after runner-up's fork guard. Public repositories stay refused until the second layer, a fresh container per job (design.md).
- Docs: what a runner needs on GitHub (admin rights, `gh auth login` as that account), in install.md and the README.

## 1.2.4 - 2026-11-12 - patch
- The release workflow skips files PyPI already has (`skip-existing`). Re-pushing the tags v1.1.1 and v1.2.0 in UTC this morning ran it again, PyPI refused the files it had ("400 File already exists"), and the repository showed its pypi deployment as failed, though both releases were on PyPI. A new version still uploads; a test holds the setting.

## 1.2.3 - 2026-11-12 - patch
- The docs test reads a repeated heading's anchor as GitHub writes it (`-1`, `-2`, ...): README's link to its second "The dashboard" (`#the-dashboard-1`, from 1.2.1) works on GitHub but failed the test. CI had skipped the docs-only commit and caught it on the next full run.

## 1.2.2 - 2026-11-12 - patch
- Roadmap: M23, safer and fairer jobs (the user's ask), ten tasks to start after the macOS phases: isolation per project, job sizes in place of fixed slots, order rules, node priority levels, a failing node rests, fresh CI runners, upgrades on trial, usage against size, config reload, and a slot reserved for yourself.

## 1.2.1 - 2026-11-12 - patch
- Docs: a "Why mulebox" section near the top of the README (the user's ask): what sets mulebox apart in seven points (made for agents, the working copy sent as it is, Compose projects, tools an agent uses alone, one line for agents and CI, the dashboard and controls, upgrades in line), each linking to its part of Features.

## 1.2.0 - 2026-11-11 - minor
- One pair of names everywhere, the user's call: the **dev machine** (where you and your agents edit code: a laptop, a desktop or another Linux PC) and the **node** (a Linux machine that runs jobs), in place of "laptop" and "build machine". In the docs, CLI help and messages, the contract, the skill, the dashboard and the architecture images. Not renamed: protocol and database fields, example hostnames such as `laptop.local`, the laptop icon on a job's card, and past entries here and in phases.md. Anchors to install.md's section 2 are now `#2-install-on-the-dev-machine`.

## 1.1.5 - 2026-11-11 - patch
- A change to docs alone runs no tests, the user's call: CI skips it (`paths-ignore` in ci.yml: the root docs, LICENSE, VERSION, `docs/**/*.md` and `.html`), and `mulebox check` gives back the last passed result (`ignore_changes:` in `.mulebox.yml`, the same list). `tokens.css` and the packaged SKILL.md stay code. A test keeps the two lists equal and code out of them; AGENTS.md and releasing.md say so.

## 1.1.4 - 2026-11-11 - patch
- Docs: a README section, "Give every machine a fixed address": mulebox keeps each machine's address (the laptop's config, a worker's coordinator, the LAN dashboard), so an address the router changes after a reboot or reconnect makes the machine unreachable. It names a DHCP reservation, a static address or a stable name, and how to recover; install.md, getting-started.md and troubleshooting.md point to it (the user's ask).

## 1.1.3 - 2026-11-11 - patch
- Docs: releasing.md names 1.1.1 as the first release on PyPI, and the roadmap's M17.4 records how the release went and what is still open. 1.1.2 changed nothing in the package and is not released (the user's call).

## 1.1.2 - 2026-11-11 - patch
- release.yml: a comment read "No token or password: PyPI trusts ...", which GitGuardian took for a password with the value "PyPI" (a false alarm on 1.1.0; nothing secret was ever in it). Reworded so it no longer reads as a setting.
- Released: 1.1.1 is the first mulebox on PyPI, published by the release workflow; installed from PyPI with `uv tool install` (uv's own Python 3.12) and with pipx on the Mac, each holding the dashboard. The unpublished 1.0.0 draft release was deleted (the user's call); its tag stays.

## 1.1.1 - 2026-11-11 - patch
- A test of UDP port probing failed once in GitHub's CI (on 1.0.1): the random UDP port's TCP side was held by something else on the shared machine. The test now picks a port whose TCP side is free.

## 1.1.0 - 2026-11-11 - minor
- mulebox goes to PyPI, the user's choice: `uv tool install mulebox` (uv brings its own Python) or `pipx install mulebox` with Python 3.12 or newer. The release workflow checks the tag against VERSION, builds the dashboard and the wheel, installs and runs it, and publishes it by trusted publishing (environment `pypi`); `tools/pypi_readme.py` points the README's links at the tag for PyPI's page. The binaries are dropped (`tools/build_binary.py`, the `binary` extra): macOS kills an unsigned binary a browser downloaded, and there is no Apple Developer ID.
- Upgrade messages name the command: `mulebox/common/upgrade.py` says `uv tool upgrade mulebox`, `pipx upgrade mulebox` or `git pull` from how mulebox was installed, used by `doctor`, `skill update`, the dashboard's version notice and the protocol error; a machine is upgraded with `mulebox setup <host>`.
- docs/releasing.md: a release is made when the user says so, at the version `main` is on; 1.1.0 is the first on PyPI. Install, getting-started and the README follow; the README's status says 1.x and stable. Reviewed by a second model (gpt-6.1-sol), whose points were fixed.

## 1.0.1 - 2026-11-11 - patch
- The 1.0.0 release: CI and the release workflow passed on `v1.0.0`; both binaries were downloaded from the draft and run (macOS with no Python on the path, listing the real build machine; Linux on the build machine), and the wheel was added. The release is published by the user.
- install.md: the macOS binary has an ad-hoc signature, not an Apple Developer ID, so macOS kills it when a browser downloaded it; `xattr -dr com.apple.quarantine` fixes that, checked on a copy given the browser's mark.

## 1.0.0 - 2026-11-11 - major
- mulebox 1.0.0, declared by the user: the first public release. Commands, `.mulebox.yml` and the
  config files are now stable; a change that breaks them needs 2.0. In daily use on a real build
  machine with real projects and their CI; the repository went public the same day, after the
  history scan, rewrite and cleanup (roadmap M6.4). Binaries for macOS on Apple silicon and Linux
  on x86-64 come from the release workflow on the `v1.0.0` tag; the macOS one was built and run
  against the real build machine first.

Entries before 1.0.0 (0.1.0 to 0.107.0, 2026-11-03 to 2026-11-11): [docs/project-log-0.md](docs/project-log-0.md).
