# Design system: Gauge

The rules every mulebox screen follows, so the dashboard reads as one product. Chosen by the user
on 2026-11-10 from three proposals (the other two were Stable and Signal). Any UI work starts
here.

- Token values: [design-system/tokens.css](design-system/tokens.css), the one source. Code
  imports this file and never copies its values; this page names the tokens, it does not
  repeat them.
- Picture: [design-system/specimen.html](design-system/specimen.html), every component in both
  themes. Open it in a browser. Where it and tokens.css differ, tokens.css wins.
- The dashboard in this system: [design-system/dashboard-mockup.html](design-system/dashboard-mockup.html),
  the layout the user picked ("Monitor on top", 2026-11-10), with its Queue, job and CI job pages,
  a 390 px view and both meter styles. It is the picture M14.1 and M14.10 build.

## The idea

A bench instrument: hairlines, small corners, thin meters and tight type, with the teal mulebox
already uses for what you can act on. A live monitor earns trust by being exact. Gauge fits more
on a screen and stays readable by ordering things, not by decorating them. Its risk is density:
it is only as calm as the discipline about what a row shows (see Rules).

Home theme: dark. The dashboard still offers system, light and dark, with system as the default.

## Color

Every color is a role. A role is used only for what its name says.

| Role | Tokens | Used for |
|---|---|---|
| Surfaces | `--surface-0` to `--surface-3` | page, panel, inset or card, hover and pressed |
| Text | `--text-1`, `--text-2`, `--text-3` | main text, secondary text, muted text |
| Lines | `--border`, `--border-strong` | hairlines (decoration); outlines of anything you can press |
| Accent | `--accent`, `--accent-hover`, `--accent-ink`, `--focus` | the primary action, the selected tab, focus, meters |
| Status | `--status-running`, `-queued`, `-passed`, `-failed`, `-cancelled`, `-warning`, `-danger`, `--on-danger` | job results and alerts, on the icon only |
| Strip tints | `--status-warning-soft`, `--status-failed-soft` | the background of the warning and danger strips, nothing else |
| Meters and graph | `--meter-track`, `--meter-fill`, `--meter-fill-soft`, `--graph-line` | resource meters and the CPU line; the soft fill only for the second part of a usage bar (Components) |
| Chart series | `--chart-1` to `--chart-6` | the marks and legend swatches of charts with more than one series, in this fixed order: teal, ochre, indigo, rose, slate, light blue |
| Load ramp | `--ramp-lo`, `--ramp-mid`, `--ramp-hi` | the Rainbow meter style only (below) |

- Status color sits on the icon only. The word beside it stays in `--text-1`.
- Frozen, paused and boosted are marks on a job, not results: they are drawn in ink
  (`--text-1`), never in a status color.
- A meter turns `--status-warning` from 80% and `--status-danger` from 92%, and gets the
  warning or alert icon beside its number.
- Chart series take `--chart-1` onwards in order, never cycled; a seventh series folds into
  Other. The palette is muted to the level of the rest of the page (the user's pick on
  2026-11-10, over the brighter reference palette): series 1 is the teal of meters and of every
  single bar, so mulebox jobs are the same teal in a split bar and in a breakdown; series 2, on
  the Statistics page GitHub Actions, is a dull ochre.
- A series color is for chart marks and legend swatches only, never for an icon or text: the
  ochre is close to the warning amber, and a label in it would read as a warning. Labels,
  values and legends stay in the text colors.
- In the light theme series 4 and 6 are under 3:1 on a white panel, and the ochre is under 3:1
  on a grey card (`--surface-2`), so every series also has a label or a legend with its number.
  Series 1 and 2 are told apart by all three kinds of color vision in both themes. The single
  CPU line uses the accent.
- Teal and the passed green are close for some color vision. A state is therefore always an
  icon with its own shape, never a colored dot.

Contrast: every text and control pair passes WCAG AA in both themes (64 of 64 pairs, checked
from the token values; the table is in the specimen). Panel hairlines sit near 1.4:1 on purpose,
as decoration; anything you can press uses `--border-strong`.

## More than one machine

Decided by the user on 2026-11-10 from three variants ("B, click a row"; a dropdown and a strip of
machine names were the others, the strip rejected):

- Machines are named by their worker name (`node.toml`), the same for everyone; the dashboard's
  own machine carries a house mark and "Dashboard host".
- CPU, Memory and Disk show the host by default. Clicking a machine in the Machines box shows that
  machine in all three, its name in each panel's header and a ring around its row; "Back to
  host" in the CPU header returns. An offline machine keeps the panels' shape and says when it
  was last seen.
- The top row never changes size with the number of machines or the pick (M33.17, the owner's pick
  2026-12-24, option A of [design-system/m33/machines-box.html](design-system/m33/machines-box.html)):
  CPU, Memory and Disk give it its height, the Machines box fills it and its list scrolls inside
  (`web/src/styles/machines.css`); alone in its row on a phone it grows to 500px, then scrolls. One
  or two machines have a full row each; from three on each has three short lines, with every reading
  and button kept: name and marks, CPU and memory side by side, slots and network. Past five, "All
  12 machines" at the foot leads to the Machines page.
- What a machine offers is one line to press, "What it offers, 23 labels", or a `tags` button in a
  short row; the box itself lists nothing, as the labels matter only to someone writing a
  `.mulebox.yml` (the owner, 2026-12-24: a list beside the button said it twice). It opens a panel
  beside the box, under it on a narrow page, with the labels as typed, under plain headings (Runs,
  Package caches, Toolchains, Keeping jobs apart, mulebox's own; a label the page does not know,
  under Also; `web/src/lib/offers.ts`).
- The Jobs box gives a lane only to a machine that runs or waits for something; the rest are one
  line ("Nothing running on 14 machines").
- A lane that has both running and waiting jobs is two halves: the running cards on the left
  under "Running", the line on the right under "Waiting in line", a hairline between them. Two
  cards sit side by side in the running half when each can be 280px wide (4 slots on a wide
  screen), else they stack. A lane with only one of the two has no headings and takes the whole
  width, as do the shared "Next free machine" list and the stuck jobs. Under 760px of Jobs box
  the halves stack, headings kept.
- A waiting row carries how long its job usually runs beside how long it has waited (M33.1, the
  user's pick 2026-12-10, option A of [design-system/m33/usual-time.html](design-system/m33/usual-time.html)):
  `timer` "usually **3m 10s**", the figure in `--text-1`, from the same past runs as the card's
  "of usually"; a job with none says `circle-dashed` "no usual yet", never a guess. A list 760px
  wide or more (a lane with no running half, "Next free machine") is one grid for all its rows
  (`subgrid`, `.wait-list`), so the two figures stand in columns of their own under the small
  headings "Usually runs" and "Waited", then the arrows and the three dots; under a heading the
  figure stands alone, left-aligned under its heading (the owner's ask, 2026-12-13), the row's
  marks after it, with no icon and no word that repeats the heading ("3m 10s",
  "none yet", "9m 14s"), the words kept for a screen reader (M33.8). A narrower list
  (half a lane, a phone) folds each row: both figures under the name, usual first, the arrows
  and three dots at the right, or on a line of their own when there is no room. The lane's note
  sums the line: "5 waiting for it, usually about 14m in all; 1 not known".
- Slots and places (the owner's picks of [design-system/m16/light-place.html](design-system/m16/light-place.html),
  2026-12-22; M16.11, M16.18): one set of 18px boxes, each with its icon: `cpu` for a slot, `rabbit`
  for the quick place, `feather` for the light place. Outlined when free, filled in ink when busy,
  hatched while held; a place's box is there only while the place is on. The words beside say
  "quick place busy", "light place busy" or "both places busy" only while so; the boxes' name and
  tooltip always say each (`web/src/features/machines/parts.tsx`, `web/src/styles/light.css`).
- What runs beside a machine's slots is on one dashed shelf under its cards, "Beside the slots,
  These take no slot.": the quick job as a slim row (`rabbit`, its time, the three dots), as it is
  gone in seconds; the light job as a short card with its Output row, then `feather` "Light", its
  cores and the most memory it held. The lane's note counts them apart ("2 running, 2 beside the
  slots"). A light job that waits says in one line led
  by the `feather` when it starts, and one that turned heavy why it holds a slot, what matters in
  bold; a job that is not light says nothing (`Shelf.tsx`, `LightLine.tsx`).
- A waiting job's download is one line under its name (M16.22, `AheadLine.tsx`): `download` "Downloading images,
  moves to a slot when ready", then a small flat meter when the total is known and how much, how fast;
  `package-check` "Downloaded, ready for a slot"; `download` "Waits for its turn to download"; a warning triangle when it
  failed twice. Its start reads "when ready" until the download is done.
- The Light jobs category of the Settings window, `feather` (changed by the owner, 2026-12-24:
  mulebox finds the jobs, nobody names them): each node's switch on top, then "Beside the slots", on
  unless a person switched one to always take a slot, each with how long it stayed out of or held
  the slots; then "Still measured" and "Need a slot", with why and no switch; then the changes with
  their makers. "Light job settings" in a light job's three dots opens it at that job. Every
  switch waits for Save (`web/src/features/light/`).
- A line of more than 6 shows its first 5 and "Show all waiting (N)", which opens the rest in
  place ("Show the first 5" closes it). Rows keep their real positions either way, and the
  lane's note counts them all.
- On the Machines page what a machine offers is one short line; pressed, its labels open in a row under
  the machine, by heading (the owner, 2026-12-24).
- A Machines page beside Queue lists every machine with its state, readings, slots, offers,
  version and last seen, sortable, with its pause button.
- Usually 4 or 5 machines; the layout holds at 20.

## Meter styles

Two styles for load: resource meters (CPU per core, memory, disk, a machine's CPU and memory, a
card's cores) and the CPU graph. Each viewer picks Auto, Gauge or Rainbow; the choice is
remembered per browser, like the theme, with a switch beside the theme switch. Auto is the
default: Rainbow in the light theme, Gauge in the dark one, following the theme as it changes
(the system's too). Decided by the user on 2026-11-10 after seeing both: Rainbow looked best to
them in light, Gauge in dark, and they want the viewer to choose.

- **Gauge**: one solid fill, `--meter-fill`, on a `--meter-track`; the graph in `--graph-line`
  with a faint fill. A meter turns warning and danger at the thresholds above.
- **Rainbow**: the load ramp of the dashboard before Gauge. Meters are segmented (5px blocks,
  2px gaps) and coloured by position from `--ramp-lo` through `--ramp-mid` (at 62%) to
  `--ramp-hi`, so how full a meter is shows in its colour; the graph's line and area take the
  same ramp from bottom to top, the area at about 40% opacity.
- Only load uses the ramp. Job states, strips, buttons and everything else follow the rest of
  this page in both styles; the ramp is the one allowed exception to "status colour only for
  status", and only for load.
- A share that is not load (a running job's Progress, a download's Down) is one plain fill in
  both styles, soft with an outline when it is an estimate. On a ramp, a job near its end would
  read as a machine near its limit; two shapes on a card, segments for load and a plain fill for
  how far, are information (asked of Fable and Sol, and decided by the owner, 2026-12-08).

## Type

- Geist for text, Geist Mono for what is typed or machine-made: logs, branch names, commands,
  positions in line. Both are open (OFL) and bundled with the app, never loaded from the web.
- Three weights only: 400, 500, 600.
- Scale: `--text-xs` (branches, counts) up to `--text-display`. Base is `--text-base`. Nothing
  smaller than `--text-xs`.
- Numbers line up: tabular figures, aligned right, never wrapped.
- Sizes and rates in decimal SI units, as package managers and download tools print them: B, KB,
  MB, GB, TB, 1000-based, and KB/s, MB/s, never KiB or MiB. Whole bytes under 1 KB, one decimal in
  every unit above (`906.4 MB`, `41.0 MB`, `614.0 KB/s`). One formatter each side: `bytes` and
  `rate` in web/src/lib/format.ts, `mulebox/common/units.py` for the terminal and the logs.
  Percentages stay as they are.

## Space and layout

- A 4px base, `--space-1` to `--space-8`. 12px inside panels and between them (`--app-gap`).
- Page sides: `--gutter`.
- Layouts work from 390 px (no sideways scroll) to 1440x900.
- A row never squeezes text into a column narrower than its words. If it does not fit, the row
  wraps or the fact moves to the job's page.
- The header's views (six since Usage, 2026-11-25) stay on one line while they fit. Under 760px
  they are a row of their own under the name, and wrap to a second line there when they do not
  fit: no entry shrinks, loses its word or scrolls sideways, and each keeps its 44px. On a phone (520px or less)
  their icons go, the gap between them is `--space-2`, and the Storage count is a dot (its
  number in its label and title), so the six fit on one line at 390px; wrapping stays the fallback
  for a narrower screen.
- Under 760px the header is two lines (option A of design-system/phone-header-mockup.html, the
  user's pick, 2026-12-09). The name's line holds what is read and acted on: the live mark (the
  icon alone; not connected, an amber box, so the change is a shape as well as a colour), the
  out-of-step mark when there is one, Queue actions as a bare icon, and three dots. The views
  keep their own line and span it edge to edge. The three dots open a menu with what is set
  once: Settings first, opening the Settings window below; Meters and Theme, each a boxed row of its three
  choices with their icons, the chosen one filled (`--surface-3`) and heavier, a pick applied
  at once with the menu left open; Sign out where the dashboard asks for a sign-in; the version
  at its foot. From 761px the header is as before, every switch in the bar: Meters, Theme and
  the Settings gear (`settings`), which took the place of the Agents and Logo buttons (M33.11)
  (web/src/features/header/Header.tsx, More.tsx).

## Corners

One radius per level, stepped by size:

| Token | Used on |
|---|---|
| `--radius-s` | menu items, counts, tooltips (meters use 3px, half their height) |
| `--radius-m` | buttons, icon buttons, cards, strips |
| `--radius-l` | panels and menus |
| `--radius-full` | nothing round is planned yet; kept for a pill if one is ever needed |

## Lines and elevation

- Hairlines separate: 1px `--border` around panels and between rows, 1px `--border-strong`
  around anything you can press. Cards are one tone off the panel (`--surface-2`) with a hairline.
- No shadows, except `--shadow-2` under what floats above the page: a menu, a panel opened from a
  button, and a window (the user's agreement, 2026-11-13).

## Motion

- `--dur-fast` for hover and press, `--dur-base` for a meter moving to a new value and a menu
  opening.
- Only five things move by themselves: the running icon turns, meters glide, the cursor after a
  fresh output line blinks (`--dur-base` times 6, M33.9), a job's end on its card, once (the
  owner's agreement, 2026-12-16; M33.15, below), and beads on a line of the route picture while
  bytes move on it, in their direction (the owner's pick, 2026-12-22; M27.11, `web/src/styles/board.css`). With
  reduced motion the icon stands still, the cursor does not blink, the beads become a thicker line
  with its arrow, a job's end swaps its icon at once and values change at once. Nothing
  fades in on load.
- A job's end, once (`web/src/styles/ended.css`): the turning ring closes into a whole circle
  while it takes the result's colour (`--dur-base` times 2, 360ms), then the check, cross or ban
  line draws itself (`--dur-base` times 1.5, 270ms; a cross's second stroke starts 0.6 of that
  later). The card leaves by fading and giving its height and its gap back together (`--dur-base`
  times 2), so the cards under it glide up; cards that are due together leave one after another.

## Icons

- Lucide, outline only, never filled. Stroke 1.5 at 16px; 1.75 on status icons, so a state
  outweighs a decoration. Sizes 14, 16, 18 and 20.
- An icon alone always has a tooltip and an accessible name.
- Job states: running `loader-circle`, queued `clock`, passed `circle-check`, failed `circle-x`,
  cancelled `ban`. Marks: frozen `snowflake`, paused `pause`, boosted `zap`, a
  related run `list-filter`, a full gate `shield-check`. A related run's ends: passed
  `list-checks` and no test reached `list-minus`, both in ink, never the pass's green. Alerts: warning
  `triangle-alert`, danger `octagon-alert`. Menus: `ellipsis` (three dots). Move in line:
  `chevrons-up`, `chevron-up`, `chevron-down`, `chevrons-down`. Copy: `copy`, then `check` for a
  moment once copied. Usage: cores `cpu`, memory `memory-stick`, a gap in the measurements
  `circle-dashed`, a list sorted heaviest first `arrow-down-wide-narrow`.
- On cards the icon stands alone and the word is its tooltip. In tables and on a job's page the
  icon comes with its word.

## Logo

- Five marks, drawn on a 32 unit grid in two colours: ink (`--text-1`) for the drawing and the
  accent (`--accent`) for the load, nothing else; E in the accent alone. Mockups and the
  reasoning: [design-system/logo/](design-system/logo/index.html). The user picked C on 2026-12-01
  and kept the other three as choices: A Ears, B Pack m, C Shoe gauge, D Pack mule. On 2026-12-13
  the owner made E, Mule head (the mule of the website, docs/design-system/logo/option-e.svg),
  the default; C stays a choice.
- The drawings live once, in web/src/lib/logos.ts; the header draws them inline so the theme
  colours them. The tab icons are files of the same drawings, `web/public/icons/<letter>.svg`,
  light or dark by the browser's colour scheme, with a 180 px PNG each for a home screen.
- In a desktop's bar the logo is one plain shape in the desktop's own colour, whichever of the five is picked,
  and says the queue's state in one way: idle faint (half), running solid, needs you with a dot at the upper
  right, unreachable faint and struck through. No fill, ring or bar shows progress there: how many jobs run
  is a number beside it, off by default (design.md, mulebox in the desktop's bar). `tools/tray_icons.py` makes them from
  logos.ts; run it when a logo changes (a test asks for it).
- The Mac's menu under it is see-through, so its colours are its own, one set for a dark and one for a
  light menu (`INKS` in client/tray_mac/menu.js): the light one's are the tokens, the dark one's are the tokens made
  lighter, each at least 3:1 on the greys a wallpaper makes of the menu (a test). What is left of a ring is
  grey, so a job just started still shows its ring. One middle colour for both faded on a dark menu (the
  owner, 2026-12-25).
- One logo for everyone (the owner, 2026-12-25; per browser before): picked in the Settings window's
  Logo, kept on the node, shown at once in every open browser and on the sign-in page, with no other
  logo at the first paint (the server writes it on `<html>`, `public/theme.js` reads it). Until the first pick each
  browser goes on with the one it had. In code: `web/src/state/logo.ts`.

## Components

Drawn in the specimen, in both themes:

- Buttons: primary (accent, at most one per view), secondary, ghost, danger (outlined, filled on
  hover), icon button. Heights 32px, icon buttons 28 to 30px with a pointer, 44px on touch
  screens or under 520px (the user's choice, 2026-11-11, from 36px).
- Tabs with counts: a 2px accent line under the selected tab.
- Job state icons and the frozen, paused and boosted marks.
- Meter (6px high), live line graph, machine row with slot boxes.
- Running job card with its three-dots menu. Menu items have an icon, a bold name and one plain
  hint.
- An action answers the click at once: until the node has answered, the chosen menu item turns and says what
  it is doing ("Pausing"), the others are greyed, and a second click does nothing; then a toast says what was
  done. While machines are paused, Queue actions reads "Paused" or "1 of 2 paused", in amber.
- A card whose job just ended (the owner's pick, 2026-12-16, option A of
  [design-system/m33/job-ends.html](design-system/m33/job-ends.html); M33.15): it keeps today's
  content, as last heard (cores go to 0.0, the Output row stays, its cursor gone; a bar, a
  download, a question and a quiet verdict go), its icon closes to the result (Motion) and its
  stage word becomes the result in `--text-1` semibold, with "in 3m 06s, usually 6m" ("after
  1m 12s" for a cancel). It holds 5 s after a pass, 8 s after a failure, 4 s after a cancel (an
  end with no drawn mark, such as timed out, swaps to its own icon and holds as the nearest of
  the three), counted only while the page is visible and stopped while the pointer or the focus
  is on the card or its menu is open, with at least 1.5 s left when they go. The Failed or Passed
  tab (Recent for a cancel) shows the end's icon beside its count until that tab is opened. The
  hold is the page's own, never the node's queue: a card that was not on the page when its job
  ended (a reload, another tab of the Jobs box) is not shown. In a lane whose cards sit side by
  side, the cards after a leaving one move into its place when it is gone.
- Waiting row: position, name, branch, time waited, the four move arrows as one group, three dots.
- Why a CI step was skipped (the owner's pick, 2026-12-16, option C, card variant 1 and History's
  row of [design-system/m34/skipped-why.html](design-system/m34/skipped-why.html); M34.8): under the
  step that asked the node, a whole box (`--surface-2`, a `--border-strong` outline, `--radius-m`)
  holding "Asked", "The node said" and "So" as a two-column list, the answer's word and the time
  saved in `--text-1` semibold, the rest `--text-2`; it folds to one column in a list under the
  `@md` container. A step the answer skipped keeps the grey skipped icon, hidden from readers as
  its words say it, and says "Skipped: passed on the node, usually 41s" at its right, no link
  (under it when the list is narrow). A yes and a no take the same place and shape; each answer
  of a job that asked twice under its own step; one whose step is not known above the list. "So"
  only where the node proved a skip (design.md, Why a CI step was skipped); a step skipped for
  another reason, and a run with no answer, stay as before. A run's card whose answer skipped
  steps says "Tests skipped: passed on the node in job 7F3K2A" as a line of its facts, a yes
  with no proven skip "The node said these files passed in job 7F3K2A"; History's Took cell adds
  "saved about 6m" under the time, only with a proven skip
  (`web/src/features/job/AnswerBlock.tsx`, `web/src/lib/skipWhy.ts`, `styles/skipped.css`).
- The GitHub CI category of the Settings window (the user's pick, 2026-12-15, option A of
  [design-system/m34/smart-ci.html](design-system/m34/smart-ci.html); M34.7): a "GitHub CI" button
  (`workflow`) beside Order at the Jobs box's tab row's end opens it. It says the node default
  once (Smart, Standard, and who set it or "as suggested", with how many projects follow it),
  then a row per project whose CI asked the node or that has a setting of its own: its mode and
  where it comes from ("the project's own", with its maker, or "from the node default"), what its
  workflow does (a `circle-check` in `--status-passed` when it asks, the week's skips; a
  `circle-dashed` and "Its CI does not ask yet, so smart does nothing here", with the command to
  copy, when it has not asked in 30 days), and Default, Smart, Standard. Never "on" and "off";
  Standard is plain ink, as it checks more. A switch waits for the window's Save. Under the list
  the recent switches, each with its maker's icon (`bot`, `monitor`, `square-terminal`). Below
  40rem a row folds to one column (`web/src/features/gate/GatePane.tsx`).
- The Docker mirrors category of the Settings window (the owner's pick, 2026-12-20, option B of
  [design-system/m16/mirrors.html](design-system/m16/mirrors.html); M16.17), `layers`: its lists
  stand under it as nodes under Nodes ("Every node", each project with its own, a `plus` line "A
  project's own list"). The pane is one list in a box, a line between rows, and that list is the
  order a job uses: the list's own sources with a `grip-vertical` handle, a number in mono and the
  address in mono (`docker.io` with "Docker Hub" in `--text-2`), and the three dots (Move to the
  top, Move up, Move down, Remove from this list); for a project a divider on `--surface-2` ("Then
  every node's list, what is not named above") and the rest of every node's list under a `lock`,
  its address in `--text-2`. A held row floats where it lands with `--shadow-2` and a full
  `--accent` ring, as in the waiting list; by keyboard Space picks it up and the arrows move it.
  The Add field is mono, its reason under it in `--status-danger` with the field's ring in that
  colour, Add off until the address can be used. Removing `docker.io` from every node's list asks
  in the menu first. Nothing set: a dashed box, `layers`, "Every node pulls from Docker Hub alone."
  Under the list the changes, each with its maker's icon. Every edit waits for Save
  (`web/src/features/mirrors/`, `web/src/styles/mirrors.css`).
- The Fresh data category of the Settings window (the owner's pick, 2026-12-26, option A of
  [design-system/m16/data-fresh.html](design-system/m16/data-fresh.html); M16.23), `refresh-cw`: a line of counts by state on
  `--surface-2`, the worst first, then per project (`folder`) a box per entry: its name in mono, how often and how old at most,
  the switch for every node; under it a line per node with the state's icon (`circle-alert` too old, `triangle-alert` failed,
  `circle-dashed` no copy, `loader-circle` fetching, `clock` due, `circle-check` fresh, `circle-pause` off, `wifi-off` offline), the
  age bar, the age, a sentence that begins with the fact in bold, and Fetch now (`download`). The age bar is a meter
  (`--meter-track`) from just fetched to the oldest its project allows, with a mark where the node fetches again; its fill is
  `--status-warning` after a failure, `--status-danger` when too old. An arrow opens the project's command and times, only read
  here. The switch waits for Save, Fetch now acts at once. Nothing kept: a dashed box with the sentence to give an agent
  (`web/src/features/fresh/`, `web/src/styles/fresh.css`).
- Where jobs go, the first part of Nodes in the Settings window (the owner's pick, 2026-12-22, option A
  of [design-system/m27/placement.html](design-system/m27/placement.html); M27.11): a list per system
  (`terminal` Linux, `apple` macOS) in the Docker mirrors list's shape, each row a node: its name in
  mono, `house` "Home" or `globe` "In another place", its slot boxes, and for one in another place its
  projects as mono chips on `--surface-3`. Between two rows, on `--surface-2`, the wait as a sentence
  with a select in it ("If home cannot start it within 5 min, it leaves home, through the relay").
  Under the lists what agents may pick, three radio marks and a tick per node. A change that sends
  more source away from home asks the code in a box under its list, `shield-check`, naming the
  projects; the answer to a wrong code stands in that box. With one node: a dashed box, one
  sentence, on the node's own settings (`web/src/features/placement/`, `styles/placement.css`).
- On a job, where it goes and why (part 3 of the same mockup; `features/placement/WhereLine.tsx`): one
  line in `--text-2`, the node in mono `--text-1`, led by `route` for the order, `bot` for an agent's
  choice, `user-round` for a person's, `lock` when no other node can run it. A pick that waits for the
  owner ends in "Answer it", which opens the notices.
- An agent's suggested order (part 2 of the same mockup, Fable's; `features/placement/OrderAskRow.tsx`):
  who and what in bold, the reason quoted, then Now and Suggested as two chains of mono chips with
  the waits between, the changed one in bold. The same row under To answer and, boxed with `bot`, at
  the top of its list in Where jobs go; the code is asked inside it.
- Drag to reorder (the user's pick, 2026-12-15, option A of
  [design-system/m33/drag-order.html](design-system/m33/drag-order.html); M33.5): a `grip-vertical`
  handle at a waiting row's left, the only part grabbed, with no touch scrolling on it. Held, the
  row floats (`--surface-3`, `--shadow-2`, a dashed `--accent` outline) where it would land, the
  others already in their new places, and the start column shows what would change: a changed
  start in `--accent` with the old one struck beside it in `--text-3`. A row that is not boosted
  goes no higher than the boosted rows; a rule under them says "Boosted jobs go first", and "it
  goes no higher" when pulled above. Keyboard: the handle is a button; Space picks up, Up and
  Down move, Space drops, Escape puts back, each step read out. Dropped, it sends the arrows' own
  moves and a toast says the new place and start (`web/src/features/jobs/DragOrder.tsx`).
- A waiting row's start (the user's pick, 2026-12-15, option A of
  [design-system/m16/start-estimate.html](design-system/m16/start-estimate.html); M16.13): "Starts
  in about" is the first of the row's three figure columns, a bare figure ("now" under a minute,
  else to the minute; the heading says "about" once), its end as the cell's tip. Not known is
  `circle-dashed` and "not known", never a figure, and the reason's line names who ahead has no
  known end (too few runs, a hold, an offline node); a paused job starts "when resumed". A GitHub run likely to be cancelled is the one
  row with words and a button: `triangle-alert` in `--status-warning` beside its start, "Likely
  to be cancelled: done about 32m into GitHub's 30m limit" and Boost with what it would change.
  The node's choices lead the three dots (Boost with its start, another node free now, GitHub's
  own runners); the job's page has "When it starts" and "Start sooner", each choice with its
  button (`web/src/features/jobs/StartBits.tsx`, `web/src/features/job/StartPanel.tsx`).
- Download meter on a running card (the user's pick of three, 2026-11-13;
  [design-system/download-progress-mockup.html](design-system/download-progress-mockup.html),
  option A): a "Down" row under Cores, only while the job downloads. A meter that fills when the
  total is known, a dashed open track in `--border-strong` when not, and below it "Downloading"
  with what, and the speed as a fact of its own. When no byte has moved for a while the fill
  and a warning icon take `--status-warning` and the line says "No bytes for 75 s"; the open
  track stays as it is. It is not load: one solid fill in both meter styles, and no warning at
  80% (`web/src/features/jobs/DownloadMeter.tsx`).
- A figure that is only part of the truth (the user's pick, 2026-12-22, part 5 of
  [design-system/m16/light-place.html](design-system/m16/light-place.html); M16.18): the Cores
  meter's empty track is hatched, its number says "or more", and a line under it, led by `eye-off`,
  says "Not fully measured", what was seen (a `docker build`, a `docker run`) and why mulebox
  cannot count it. The job's page says the same under its figures
  (`web/src/features/jobs/UnseenLine.tsx`, `.meter-part`).
- Output row on a running card with no progress bar (the user's pick, 2026-12-15, option A of
  [design-system/m33/live-card.html](design-system/m33/live-card.html); M33.9): under Cores, in the
  meters' three columns, "Output", the last line the job printed (redacted, in code, cut with an
  ellipsis) and how long ago, counting up each second. A line under 10 s old has a cursor
  blinking after it: a thin line in `--accent` (teal, thin and the owner's choice, 2026-12-16); from 30 s on the line takes `--text-3` and the age
  `--text-2`. On a card under 27.5rem wide the line takes a row of its own and wraps. A count with
  no total keeps its line and has the Output row too. While a calm verdict holds ("Quiet, as
  usual", "Quiet, still working", below) the line keeps its ink: dimming says fading, the
  opposite of what the foot says. A line made only of a test runner's progress characters
  (PHPUnit's, Pest's or pytest's dots, perhaps with a count) is never the Output line: the
  worker counts the dots, and while only dots come it sends no line, so the row is hidden and
  an older line never takes their age; the count line above says what they mean, "About 120 tests passed so far, counted from the
  runner's dots" (M33.13). A boosted job that is not short of CPU (its tasks waited for a
  core under 10% of the last 10 s, the kernel's CPU pressure, M16.14) says above it, with the
  zap: "Boosted, using what it asks", its cores of the node's, and "never waited for a core in
  the last 10 s" or "waited for a core 3% of the last 10 s"; from a worker that does not read
  the pressure, "with cores free beside it" when its node has a core free. Said only with the
  node's cores known and a reading of the job's own CPU (`web/src/features/jobs/OutputRow.tsx`).
- Warning strip (amber) and danger strip (red), each with its fix.
- A question from away (M36.5, the owner's pick, 2026-12-29, A of [design-system/m36/permission.html](design-system/m36/permission.html);
  web/src/features/permission/, permission.css): the link an agent gives opens a page of its own with one card (`--pop-width` times
  1.4): who asked, the question as the heading, what a yes means, the code's field, Allow as the one primary button and Not now as a ghost, then what
  it is limited to. A note in a full box says what is particular: no job waits, a name new to the node, allowed, declined.
  Under 520px the card has no box and its buttons share the width. The same form, its heading at `--text-base`, stands under To answer in the
  notices; with more than one question each is a row with Answer. What was allowed from away stands under To know, `route` in ink, a
  row for each dev machine with Take back for each permission, and Seen.
- Notices in one place (the user's picks, 2026-12-11, of
  [design-system/m33/notices.html](design-system/m33/notices.html): a panel from a mark, two marks
  in the header, Storage's questions in both places). The notices mark stands in the header on
  every page: the worst level's icon and the count of what waits, `octagon-alert` in
  `--status-danger`, `triangle-alert` in `--status-warning`, `bell` in ink with the count when
  only someone's own choices wait (a pause, a hold), and a quiet `bell` with no box when nothing
  does. It opens a panel (`--pop-width` times 1.2, the screen's width under 760px) listing every
  notice under "Stops work", "To answer", "To know" and "Done lately", the last not counted. A
  notice is its icon, what is the case in bold, what to do in `--text-2`, who asked where it
  matters, and its buttons under the words; `x` hides one that may be hidden until the next
  day, and it comes back at once if its level rises. What to do in several steps is a numbered list under
  the words (a relay's decoy used: `siren` in `--status-danger`; one that watches no more is a plain warning under To know). Nothing is drawn above the top row, not
  even for what stops work (the owner's decision, 2026-12-13: a notice never moves the page
  down); the mark carries its level and count, and the panel says it with its action. What just happened is a toast at the
  bottom right (`--surface-1`, a hairline, `--shadow-2`, `circle-check` in `--status-passed`),
  with Undo where there is one; it goes by itself after 8 s, not under the pointer or the focus.
  Left of the notices mark, the route mark of remote access (M27.10), drawn with the relay's own
  icon as on a job card sent through it: `route` and "Away until 21:30" or "Always connected" in ink once connected,
  `route` and "Connecting" in `--text-2`, `unplug` and "Relay unreachable" in the warning
  strip's colours; the whole
  sentence from 1361px, one word under it, the icon alone on a phone. Remote access off, `route-off`
  alone in `--text-2` with no box and no word, as quiet as the cloud, the door to the page's
  settings and logs (the owner, 2026-12-21); absent with no gateway on the node
  (`web/src/features/notices/`, `web/src/features/header/RouteMark.tsx`).
  A relay (M36.2, the owner's pick: B of [design-system/m36/relay-on.html](design-system/m36/relay-on.html)) is a row with a
  switch at its end; turning it on, and what is wrong, open under the row in place
  (`web/src/features/remote/RelayPanel.tsx`; on a dev machine's page `web/src/features/away/RelaySwitch.tsx`).
  Between the two, the internet mark (M33.16; the owner's pick, 2026-12-20, of
  [design-system/m33/internet.html](design-system/m33/internet.html): A, a mark of its own):
  whether the nodes reach the internet. Connected, one outline `cloud` in `--text-2` with no box
  and no word, as quiet as the bell when nothing waits. No internet, `cloud-off` in
  `--status-danger` in a box of `--status-danger` on `--status-failed-soft`, with "No internet",
  "No internet since 10:42" from 1361px; partly, `cloud-alert` in the warning strip's colours,
  "Partly" or, of several nodes, the node's name, the sentence ("Docker Hub out of reach",
  "build-2 has no internet") from 1361px, red only when every online node is known to have
  none; not known (a report older than 90 s, or every node
  offline), `circle-dashed` with no box, never the cloud. Beside a route mark it is one step
  shorter: the short words from 1361px, the icon alone in its box under it; on a phone the icon
  alone. Its tooltip and name are the whole sentence with what was tried. It opens a panel
  (`--pop-width`, the screen's width under 760px): for one node each host in `code`, what it is
  for in `--text-2`, how it answered (`circle-check` and the milliseconds, `circle-x` and why,
  `circle-dashed` and the time it last answered when the report is old), where the fault can be,
  and in the foot when it was checked and Check now; for several nodes one line per node that
  opens to its hosts, those that do not reach it all open. No internet on every online node is a
  notice under "Stops work", a node that reaches only some hosts, or not while others do, one
  under "To know", each with Check now and "What was checked", and with Docker Hub out "Docker
  mirrors", which opens Settings there, as the panel's line about mirrors does; when it is back, a toast and a
  line under "Done lately" with how long it was out (`web/src/features/internet/`).
- **Away from home** (M27.22) the page is served by the dev machine, and in the route mark's place stands
  "Through the relay" (`route`, a line-strong box), or "No answer" (`unplug`, warning) with why in its name; on a
  phone the icon alone. Pressed, never hovered, it opens a panel "Opened from away": what this page shows, Left out here, Where they are with the
  command, and a button to Remote access (M36, [design-system/m36/permission.html](design-system/m36/permission.html)). What opens only at home is not drawn, never drawn and greyed: no Settings, no
  Storage, no control but Cancel on a job this machine sent and those of its Remote access page,
  which draws a control only for what the gateway's `may` names and says in one line under it what is only at home. An address kept from home says "opens only at home".
- **Devices** (M36, the owner's pick: C of [design-system/m36/permission.html](design-system/m36/permission.html)), on the Remote access page at home
  and from away: the devices in a list (`.dv-list`, the chosen one `--surface-2` with a line-strong border all round; on a phone a row that
  scrolls sideways), beside it the chosen one: name, facts, Revoke, and its projects (`.dp-list`) in columns Project, Used from away, From
  away, Compose from away, each a switch. Over 8 projects: search, All / Allowed / Compose / Not allowed with counts, Show more. Off is at once. On opens one question
  under the row (`CodeAsk`, `.rl-ask`) with the code; at home further switches of that column join it, from away it is one code each.
  A switch that cannot be used is the word Off or On. On a phone each project's columns stand under its name with their labels.
- Retired projects (M33.4; the owner's pick, 2026-12-15, of
  [design-system/m33/retired.html](design-system/m33/retired.html): A, a part of Storage, with a
  page of its own besides). The action is `archive`, an outline icon button in the row's actions
  (Storage's project rows take a fourth place, `.keep-four`; Usage's rows after the name) or a
  plain button with words (the idle question's "Retire it", History filtered to a project). It
  never retires at once: the confirmation opens under the row on Storage, in a Window elsewhere,
  and says in one bold lead what retiring does, then what goes and what stays side by side
  (`.ret-goes`, `.ret-list`: words left, figures right in `--text-2`), kept files flagged with
  `triangle-alert` in `--status-warning`, what blocks it as an alert in place of the reason field
  and the button, then ghost "Keep it here" and a danger "Retire and free 1.2 GB". The rule that
  retires by itself is one box above the list (`.ret-auto`, `--surface-1`, a hairline,
  `--radius-l`) with "Change in Settings" and the next project with "Keep it here". A retirement
  is a row in four columns (`.ret-rows`, `.ret-row`: the project and its reason; who, with
  `bot`, `monitor`, `square-terminal` or `timer`, and when; what was freed and each node's part,
  `circle-check` in `--status-passed` when freed, `clock` in `--status-queued` while it waits for
  the node, `triangle-alert` when the node runs an older mulebox; Bring back with
  `archive-restore`), one column under 640px. An ended retirement is the same row in `--text-2`,
  how it ended in place of the button. A retired project's job says "Retired" with `archive` in
  `--text-2` beside its name (`web/src/features/retired/`, `web/src/styles/retired.css`).
- A running job's verdict (the user's pick of three, 2026-11-15;
  [design-system/stuck/](design-system/stuck/index.html), option B; design.md, A job that looks
  stuck): one line across the foot of its card, above a hairline, with the verdict's icon in its
  level's colour, its name in words and one figure: `snail` in `--status-warning` for "Slow
  download" with the rate, `hourglass` in `--status-queued` for "Waiting on purpose",
  `text-cursor-input` and `octagon-alert` in `--status-danger` for "Asks for input" and "Looks
  stuck", each with how long the job has been quiet, counting on. A quiet job that is fine has
  the same line in ink (the owner's pick, 2026-12-16, placement 1 of
  [design-system/m33/quiet-working.html](design-system/m33/quiet-working.html); M33.13): `activity`
  for "Quiet, still working" with what of its own moves ("reading and writing 3.1 MB/s"),
  `timer` for "Quiet, as usual" with how long and the stage's usual ("1m 10s, up to 2m 30s is
  usual here"); outline icons in `--text-2`, the label in regular weight, no colour, so from
  fine to stuck only this line changes, to red and bold. It opens like the others. Never a bare
  "Working": nothing while output is fresh (under 30 s), a progress bar or download meter shows,
  or nothing proves it; the page drops a calm verdict when its evidence ends (`holds_until`) or
  while it does not hear the node. A working job shows nothing,
  and the state icon keeps turning, as the job still runs. The line is a button (28px, 44px on
  touch): pressed, it opens in place to the coordinator's sentence, "Open its log" and, where
  the page has controls, the two-step "Cancel job". On the job's page the same verdict is a
  strip under the header, in the danger, warning or plain colours of its level (plain for the
  calm ones, their label in regular weight), with "Go to its
  last line" (`web/src/features/jobs/LooksLine.tsx`, `web/src/features/job/LooksNote.tsx`).
- The tests a finished job ran (the user's pick of three, 2026-11-15;
  [design-system/tests/](design-system/tests/index.html), option B; design.md, Proof that tests
  ran): on its row the count is a quiet number with `list-checks` in `--text-2` ("3675 tests",
  "+12" when the suite grew). Only a count that failed the job or was let through adds a line
  in words under the job's name, the colour on its icon alone: `list-minus` (fewer) and `list-x`
  (none) in `--status-failed`, `list-minus` in `--status-warning` for a drop the agent allowed,
  with its reason in its own words. On the job's page the same is a danger or warning strip
  under the header with its fix, and a Tests panel under Stages with each runner beside the
  last pass; the runners' summary lines in the log are underlined
  (`web/src/features/jobs/TestsBits.tsx`, `web/src/features/job/TestsNote.tsx`, `TestsPanel.tsx`).
- Usage bars (the user's picks, 2026-11-25, of [design-system/usage/](design-system/usage/index.html):
  the Usage page of option A, one run as in option B; design.md, Job usage). A usage bar is 12px
  high and its whole track is the node, ruled in units (a core, or a few GB), so the bars of one
  node share one scale. The solid part (`--meter-fill`) ends at the usual peak, the soft part
  (`--meter-fill-soft`) at the highest, and the numbers are always written under it. It is a
  measurement, not load: one solid fill in both meter styles, like the download meter, and never
  a warning colour, however full. A gap is said in words after `circle-dashed`, never drawn as
  zero. On a job's page there is no bar: each peak is one line under the stage it happened in,
  led by `cpu` or `memory-stick` in `--text-1`, and the average is the panel's last line, above
  a hairline (`web/src/features/usage/`, `web/src/features/job/UsageLines.tsx`).
- A hold (the user's picks, 2026-12-01, of [design-system/holds/](design-system/holds/index.html):
  option A with option B's slot boxes; design.md, Holding a node). A hold is someone's choice,
  not a fault: its icon is `hand`, in ink like frozen and paused, never a status colour. While
  it waits it is a waiting row (hand, "Hold for dev-1", how much, `timer` "for 2h at most", the
  coordinator's sentence, the move arrows, three dots); once held, a card among the running
  ones with a Time meter, one solid fill in both meter styles, and the time left. Only a hold
  about to end because its dev machine went quiet takes `--status-warning`, on its meter and a
  `triangle-alert` line. Release (`undo-2`) is the first item of its three dots and puts its
  question in the menu's place, "Keep hold" first and "Release now" as the danger button. In
  the Machines box a held slot is hatched in ink, a busy one solid, a free one empty, and a
  node held whole has the hand as its state (`web/src/features/jobs/HoldBits.tsx`, `.slot-held`).
- Kept files (the user's picks, 2026-12-01, of [design-system/files/](design-system/files/index.html):
  option B's panel with option A's row hint; design.md, Files back). On a finished row,
  `paperclip` in `--text-2` and the count, like the tests' count. On the job's page a Files
  panel under Stages and Tests: a row per `keep:` entry in mono with what it gave on the
  right, and under it what was left out, each line led by its icon (`file-x` in
  `--status-warning` past the cap, `circle-dashed` for nothing matched, `link-2` for a link);
  then `calendar-clock` with until when the pack stays, the "Download all (.tar.gz)" button
  (`download`) and the fetch command with its copy button
  (`web/src/features/jobs/FilesBits.tsx`, `web/src/features/job/FilesPanel.tsx`).
- The ink tick: a 2px line in `--text-1` across a bar, always a value to hold the bar against,
  never the bar's own. On a stage it is where the stage usually ends, on a usage bar the size
  that fits every run, on a running job's Cores meter its peak so far, on the disk ruler the
  reserve. What it means there is said in the key beside the bar.
- Tooltip, empty state.
- The page before its script (M33.19): the header's bar with the mark and "Loading" at its end, the top row's boxes with their
  titles alone, and in the Jobs box "Loading the dashboard" with what to do if it stays. No motion and no grey bars in place of
  text: the boxes are the page's own, so what follows is drawn into them.
- Screens (M36.7, "The courier": [errors.html](design-system/m36/errors.html) and its neighbours): the mule with its parcels on a
  dashed way to what is in it, mulebox's mark with the code beside it, one title, one or two lines, and the one command or button
  that helps. Only where there is nothing to show: a page that has its data keeps it and says "Not connected. Showing what the page
  last heard". In the app a screen stands under the header in the place of the page (`web/src/features/screens/`); alone in the
  window where a server answers without the app. It says what is known, both reasons where two are left, and what still works.
  Nothing on it moves.
- Tables: the first and the last cell of a row keep `--space-3` from the row's edges, header
  included, so a shaded row never has its name or its buttons on its border (the user's ask,
  2026-11-13).
- Settings controls (the user's agreement, 2026-11-13, for node settings and queue order): a
  switch (on in `--accent`, a visible label beside it, 44px touch target), a segmented choice (one
  of a few, such as High, Normal, Low; arrow keys move between parts), and a number stepper (minus, value in mono, plus; typed values allowed, out-of-range
  refused with the range said).
- The segmented choice is radio marks (the user's pick, 2026-11-13, option C of
  [design-system/segmented-options.html](design-system/segmented-options.html), after the first
  one, an outlined group with an accent line under the chosen part: "especially the underline
  border, it's pretty bad"). No box and no line: a ring before each word (`--border-strong`), the
  chosen ring filled in `--accent` with its word heavier and in `--text-1`, so the choice is
  never colour alone. A part is as wide chosen as not. Hover shades the part (`--surface-3`) and
  darkens its ring; keyboard focus is the page's own ring around the part, a different mark from
  the chosen one. Off or read only, nothing is in the accent: the chosen ring is filled in
  `--text-3`. Parts are 32px high, 28px in dense rows (`small`), 44px on touch or under 520px,
  and wrap under their row's name when the row is narrow, never past its edge. Used for a node's
  Priority, the levels of the queue order and the period of the Statistics table. In code:
  `web/src/ui/Segmented.tsx`, `.seg` in `web/src/styles/components.css`.
- Floating surfaces: a panel opened from a button (anchored to it) and a window (centred, page
  dimmed behind). Both `--surface` with a hairline and `--shadow-2`, dialog semantics, Escape and a
  close button, focus moves in on open and back to the opener on close. A change is "Unsaved" until
  Save, and "Pending" only after Save while a node has yet to take it.
  Their tokens: `--scrim` dims the page under a window (the page colour, part see-through, so it
  follows the theme), and `--window-width` is the widest a window gets, `--window-wide` (a 240px
  list beside that width) the Settings window's.
  In code: `web/src/ui/Stepper.tsx`, `Segmented.tsx` and `Window.tsx`; the page under a window
  cannot be reached while it is open. First used by the
  node settings window, now a node's line under Nodes and Storage in the Settings window
  (`web/src/features/settings/NodePane.tsx`), whose body is the page's
  colour (`--surface-0`) holding panels like the top row's (the user's ask, 2026-11-13, after the
  first table "hurt the eyes"): a panel per setting, with its name and icon, one line on what it
  means, then Suggested, Yours and Runs with as rows with the name on the left and the value on
  the right, a hairline between rows and the reason on a line under its row; beside them a panel
  of what the node reports, as the Disk panel lists its facts. Under them on the Jobs tab, "Room
  for you" (1.39, option A of design-system/owner-room/, the user's pick): one full-width panel
  with two parts, cores and memory kept for the owner, each with the same three rows and a line on
  what jobs with a size share. Both set their panels two to a
  row, one column under 640px of their own width; the panels of a row are as tall as each other
  and their rows (the meaning, Suggested, Yours, Runs with) line up across the row, each panel's
  rows taken from the grid it sits in (`Panel` with `subgrid`, `.setting-panels`), with the
  controls on the panel's right edge. While a save is on its way its
  controls take no edit, and the open window is told of its nodes' changes, keeping
  what the viewer has changed and not saved.
  A panel is `--pop-width` (380px) wide or as wide as its host, whichever is less, and at most
  `--pop-height` (640px) tall: its head and foot stay and its body scrolls. It hangs under the
  button that opened it (CSS anchor positioning), and at its host's top right where that button
  has gone or the browser cannot anchor; the panel itself stays open, so what is typed in it is
  kept. In code:
  `web/src/ui/Float.tsx` (the panel, the notices' since the Order window below became a
  window), `Switch.tsx`, and the same `Segmented.tsx` (`small`, 28px
  and inline, for dense rows) and `Stepper.tsx` (`step`) as the window.
- The Settings window (M33.11, option B of
  [design-system/m33/settings.html](design-system/m33/settings.html), header variant 1): every
  setting of the dashboard in one window, `--window-wide` wide, opened by the gear in the header
  on the category last open, or by a shortcut where a setting used to be, on its own place: the
  Jobs box's Order and GitHub CI buttons, a machine row's node settings button (`settings-2`, on
  that node), the Storage page's cleanup line (Storage of that node). The focus goes back to the
  button that opened it. Down its left (`--spacing-col-m`, `--surface-2`) the categories, each its
  icon, its name and its state in words: Order, Nodes, Storage, GitHub CI, Fresh data, Docker mirrors, Agents,
  Password, 2FA, Bar icon, Logo, This browser.
  The open category unfolds its parts under it, set in a little: Order's five, and with more
  than one node a line per node under Nodes and under Storage ("2 slots", "20 GB, cleans
  up on its own"). A line holds a `--status-warning` dot while it has an unsaved edit and a
  `clock` while a saved change waits for its node. The open line is marked by its whole box: a
  surface step, a full ring (`--border-strong`) and a heavier name, never a stripe on one side.
  The pane holds settings only, under its name and one sentence that ends with where a change
  lands ("Saved on build-1: applies to its next job; running jobs keep their slot", "For every
  node", "in this browser only"). One Save in the foot sends each changed category to its own
  request; a category refused keeps its dot and says why in the foot, the others save. Where
  nothing waits for Save (Password, 2FA, Bar icon, Logo, This browser: theme, meters, the CPU box's
  view) and nothing is unsaved elsewhere, the foot has no Save button: it says that a change applies
  at once and, after one, "Saved on build-1.", "Saved for every browser." or "Saved in this browser."
  with a `check` (the owner, 2026-12-25: a grey Save read as "not saved"). "Unsaved changes in
  Order and build-1" says what waits; closing with unsaved changes asks first (Discard and close,
  Keep editing). One search in the head finds settings by their words across categories and
  nodes, grouped by category, each changed in place with Open beside it, and still finds
  projects, branches and workflows. Password (the owner's pick, 2026-12-24, option A of
  [design-system/m35/password.html](design-system/m35/password.html)) is no part of Save: a state
  box (`lock-keyhole`, or `lock-keyhole-open` with none), then one row an act (Change, Sign out
  everywhere, Remove), each opening its form under it with its own button, one at a time; the
  form that removes has a `--status-danger` ring. In code: `web/src/features/password/`,
  `styles/password.css`. 2FA (the owner's pick, 2026-12-24, option A of
  [design-system/m35/two-factor.html](design-system/m35/two-factor.html)), no part of Save either: a
  state box (`shield`, or `shield-check` once on), then while off its two ways side by side, each
  with its command; a typed key leaves one wide box with the QR code, dark on light in both themes
  as a camera reads it. In code: `web/src/features/twofactor/`, `styles/two-factor.css`. Bar icon (the owner's pick,
  2026-12-25, option A of [design-system/m31/settings-icon.html](design-system/m31/settings-icon.html)):
  a state box, then a row a machine that never moves, its state an icon with words in ink, never a
  status colour (`eye`, `eye-off`, `circle-dashed`, `circle-off`, `circle-question-mark`), under it the one
  command that changes it, named with the machine; only the node that serves the page has switches.
  Above the rows a box holds the one setting for every machine, the number of running jobs beside the icon.
  In code: `web/src/features/baricon/`, `styles/bar-icon.css`. Under 760px the list is the first screen and a category
  opens over it, with Settings to go back. In code: `web/src/features/settings/`,
  `web/src/state/settings*.ts`, `styles/settings.css`.
- Queue order, now the Order category of the Settings window (the owner's pick, 2026-12-13, option D of
  [design-system/m33/order-2.html](design-system/m33/order-2.html), in place of the two-sided
  window of 2026-12-10 and the panel of 2026-11-13): one Order button, at the right end of the
  Jobs box's tab row while the Queue tab is shown (the owner's ask, 2026-12-13: the order is one
  setting for the node, so its button keeps one place, with jobs waiting or none; no lane carries
  one), opens the Settings window at Order. Its five parts (Order, Rules, Projects, Branches,
  GitHub runs) unfold under it in the window's list, each with its state in words ("Quick jobs
  first", "1 of 3 switches on", "2 set"); the window keeps one height whichever is open
  (`--spacing-pop-tall`, as far as the screen allows). Order: the order choice, three radio
  cards side by side with a sentence each (Arrival, Quick jobs first, Custom), so each is read
  before one is picked; under Quick jobs first, set in a little, "Quick means under N seconds"
  with how many of the jobs waiting now that makes quick, counted again as the limit moves; then
  one line of what the choice sets, a mark a switch, and "The rules". Rules: the switches as a
  numbered ladder, strongest first, in the order the coordinator really applies them (by hand,
  levels with aging, quick lane, fair turns, shortest first, arrival), because their order is
  the fact to show; a rule that is always on carries a lock. Under Arrival and Quick jobs first
  the switches show what the choice sets, drawn quiet (outlined, `[data-quiet]`); changing one
  moves the choice to Custom with what was in force kept, and a line says so with Undo (once
  another switch was changed after it, "Turn Fair turns off again": only that switch, never the
  later edits). Projects, Branches and GitHub runs (every GitHub run first, then workflows):
  the levels, which hold in every choice (every GitHub run one fixed row on top of its
  category, above "Workflows"), each with a find of its own and "Set N" or "All" (N
  counts levels as edited, so one put back to Normal is not set, though its row stays until the
  view is picked again); projects headed by use when the node says how they were used. A level's
  name is never broken: it keeps one line, its High, Normal, Low going under it when it needs
  the room and its fact to the next line; one longer than the whole row ends in an ellipsis and
  shows whole on hover (M33.8). One search in the window's head finds across projects, branches
  and workflows: what it finds takes the pane's place, grouped by kind and counted in a status
  line ("14 found across projects, branches and workflows"), no category marked open,
  the hit marked with `.hit` (a weight and an underline, never a colour); picking a category
  leaves the search. What is typed and not found is offered as a new branch pattern or workflow
  (only the kind a category holds, inside one), the focus then going to the new row's level;
  what was typed is echoed with `wrap-anywhere`, in one line. Escape in a find that holds text
  clears it; the next closes. Each change of screen starts at its top, the focus on the entry
  picked. Under 760px the list is the first screen, the
  search above it and a chevron on each entry; a category opens over it, the window titled by
  it ("Rules, strongest first"), held to the top, with "Settings" to go back (the focus
  there, and back on the entry that was open); the list keeps the unsaved dot beside its
  chevrons. A node older than the order choice gets the window with the
  switches alone. A waiting row says why it stands where it does on a second line, in
  `--text-2`, each reason led by its rule's icon: by hand `hand`, a project's level `flag` (a
  low one `arrow-down`), a branch `git-branch`, a workflow or GitHub runs `workflow`, time
  waited `hourglass`, the quick lane `rabbit` ("quick lane: usually 12s, runs beside others"), a
  long job passed once `step-forward`, fair turns `repeat`, shortest first `timer`, arrival
  `clock`; a job the owner would expect to be quick and is not says why after it ("not quick:
  took 9m once in its last 20 runs", "not quick yet: 1 past run, the lane needs 3"). The Order
  button itself is `list-ordered`. In code: `web/src/features/order/`, `styles/order.css`.
- Storage (the user's picks, 2026-11-14, of [design-system/storage/](design-system/storage/index.html):
  view A with C's line in the Disk panel and B's list behind a button, settings A with C's one
  line, notices A for the warning and B for the suggestion). The disk ruler: one bar 20px high for
  a whole disk, what mulebox holds in `--chart-1` to `--chart-5` by kind, everything else in
  `--surface-3`, free space empty, and the reserve hatched at the far end behind a 2px line in
  `--text-1` (`--status-danger` once the used part reaches it); what a removal would free is the
  same hatch outlined in `--status-passed`. Its numbers are always in words above it and in its
  legend. A storage row has three icon buttons, always in this order: `copy` the path, `pin` to
  keep (pressed and in `--accent` when kept), `trash-2` to clean; a clean opens a list of what
  goes under the row, and only its danger button removes. Fates carry an icon and words: `flag`
  latest, `pin` kept, `clock` stays, `timer` goes soon, `loader-circle` in use, `lightbulb` in
  `--status-warning` for a suggestion. A count on a header entry is a filled pill in `--text-1`.
  The page in parts (the user's pick, 2026-12-11, of [design-system/m33/storage.html](design-system/m33/storage.html):
  A, tabs opening on the Overview, with C's legend as the index): the ruler and the cleanup block
  stay on top of every tab; a kind mulebox holds is a link in the legend (its name underlined)
  to the tab that lists it; a question that waits is a box in `--status-warning-soft` with a
  `--status-warning` border and `lightbulb`, said in full, its answers `pin` Keep it and `trash-2`
  Clean it, both secondary (the one danger button is in the list Clean it opens).
- A line longer than its box, such as a GitHub step on a job card (the user's ask, 2026-11-12):
  cut with an ellipsis, the whole text in its tooltip, and a small quiet copy button beside it,
  in `--ink-3` until hovered (`web/src/ui/Copy.tsx`). Over plain HTTP, where browsers give a
  page no clipboard API, it copies through a hidden text field.
- The CPU box's two views (the user's idea, 2026-11-11), switched by a small icon button beside its
  note and remembered per browser: details, a meter per core, the default and unchanged; compact,
  an All meter, the busiest cores by number (six with four to a row, four on narrower screens,
  kept steady until another is 10 points busier) and one line for the rest with their average and
  highest. The switch shows only when compact would hide a core. Neither view scrolls.
- Statistics has two tabs, Run time and Docker images, under one row of filters (M33.20, option A of
  [design-system/m33/mirror-stats.html](design-system/m33/mirror-stats.html)): the second is one table of the sources in the
  order an image asks them, numbered as in Settings and never sorted by amount, with the amount as a bar and a figure, images
  served of those asked, speed, and what was passed on and why. In code: `web/src/features/stats/ImagesTab.tsx`.
- Time saved on Statistics (M34.6, option A of
  [design-system/m34/time-saved.html](design-system/m34/time-saved.html)): a band last on the
  page, after a strong rule (`--border-strong`), "Time saved, apart from job minutes": above the
  rule every number is wall time that ran, under it counts at usual lengths and an estimate, and
  none is ever added to the other or summed into one figure. Two tiles, each by project: CI runs
  not run (the count leads, the time after it as "about X at their usual length", GitHub's ochre
  for the yes share) and Related runs (two bars on one scale: what they took filled, the full runs
  soft with an outline and the word "Estimate"). A related run is said never to be a pass. Its
  own Today or All time switch. In code: `web/src/features/stats/SavedBand.tsx`,
  `web/src/styles/saved.css`.
- Related or full (M33.12, option C of
  [design-system/m33/related-full.html](design-system/m33/related-full.html)): beside a job's
  name, an icon and a word in ink, with a tip: "Related, for `check`" on a related run until it
  ends, "Full gate" on a full run of a gate job (one CI asks about, or one a related run stands in
  for) throughout. A related run that ended says it in its result: "Related passed" and "No test
  reached" in ink, "Related failed" with the failed circle. Jobs that are neither get no mark.
  Where a Kind column stands (History, the waiting line; M33.14, below) the column says it and the
  mark beside the name goes. In code: `web/src/features/jobs/ScopeBits.tsx`,
  `mulebox/coordinator/gate_mark.py`.
- Kinds of run (M33.14, the owner's pick, 2026-12-16, option A of
  [design-system/m33/run-kinds.html](design-system/m33/run-kinds.html)): every job is one of Full
  gate (`shield-check`), Related, for `check` (`list-filter`), Ordinary (`terminal`), CI run
  (`workflow`), Upgrade (`circle-arrow-up`; a restart `rotate-cw`) or Hold (`hand`), an outline
  icon and a word in ink, never a status colour: a kind is not a state. A smart CI run adds ",
  smart". One mark for all (`web/src/features/jobs/KindBits.tsx`).
- History table (M33.14): Result, Kind, Job, Source, Tests, Ended, Took. The heads and the rows are
  one grid, each row a subgrid of the table's columns, so a head always stands over its cells
  (never a grid per row). Tests, Ended and Took to the right; Ended is the time alone today, else
  with its day. A smart CI run's Kind cell has one more line, in `--text-2`: "Skipped: passed on
  the node in job 7F3K2A" (the job underlined, a link) or "The node said no: the node had no pass
  of these files" (only what the node answered, never what the workflow then ran). Under the large container width Source goes into the Job cell; under the medium
  one the heads go and a row folds as the mockup's phone does: result and end, the job with its
  source, the kind, then tests and time. Above the table the period as the segmented choice
  (Today, Yesterday, Last 7 days, Last 30 days, All, Custom with two dates) and its count at the
  right, the number in bold: "38 jobs today: 31 passed, 4 failed, 3 other"; the Kind filter's
  choices carry their counts, "Full gate (4)". A job's page says its kind in one line under the
  title, the kind in bold, then what it means for this job. The waiting line has a Kind column
  before "Starts in about" on the same grid as its heads; folded, the kind leads the figures. A row
  that waits only for another job to end, nobody knowing when, has "when free" there, as a paused
  one has "when resumed", and the reason's line names that job. In
  code: `web/src/features/history/`, `web/src/features/job/KindLine.tsx`,
  `web/src/styles/history.css`.

## Rules

Do:
- Separate with hairlines and one tone step.
- Put status color on the icon only.
- Keep teal for what you can act on and for meters.
- Use mono for what is typed or machine-made.
- Let a panel show less. If a row needs a fourth fact, it goes to the job's page.

Do not:
- No tinted backgrounds for states, and no colored card borders except the strips.
- No text under `--text-xs`, and no facts squeezed into narrow columns.
- No filled icons, no dots standing in for states, no control drawn in `--border` alone.
- No shadows on panels or cards.
- No second accent. If something needs to shout, it is a status.
- No color, size, radius or duration typed into a component: only tokens.
- No stripe on one side of a box, ever (the owner, 2026-12-16: it reads as generated filler).
  No accent, status or thick border on one side of an item, card, quote or group, and no bar
  drawn beside it with `::before`. A chosen item shows as chosen by its whole box: a surface
  step, a full ring and a heavier word. Only a plain 1px divider in `--border` between two
  areas (a list beside its pane, two lanes) is allowed, and the line under the open tab (the
  owner kept it). A mark inside a chart (a tick, a
  limit) is drawn as a thin filled mark, not as a border. `npm run lint` refuses a stripe.

## Open before building

Found in a review of the proposal (2026-11-10), to settle in the first React components (M14.10).
Nothing is open.

Settled in the React dashboard (M14.10):

- Controls are 28 to 32px with a pointer (measured 28 to 34px on the deployed dashboard,
  2026-11-11, which meets WCAG 2.2 AA's 24px) and 44px on touch screens or under 520px, as
  Apple's guidance asks; the user raised it from 36px on 2026-11-11.
- Gaps are on the scale only. The 6px and 10px gaps of the proposal became 4, 8 and 12px
  (`--space-1` to `--space-3`): 4px inside a line of facts, 8px between rows and cards, 12px
  inside a card and between a row's columns.
- A running job that is frozen or boosted keeps its card and gets an outline snowflake or bolt
  beside its three dots, with the word as tooltip; its menu then offers Resume or End boost
  (web/src/lib/menu.ts). Seen on agent jobs and on a GitHub run's card in real Edge.
- The stage waterfall and the live log are components of the job page
  (web/src/features/job/Waterfall.tsx, LogPanel.tsx, CiSteps.tsx for a GitHub run).
- The meter style switch is an icon button in the header, left of the theme switch, and steps
  through Auto, Gauge and Rainbow with the icons `contrast`, `gauge` and `rainbow`; its tooltip
  names the current style and the next one. Under 760px it is a line of the three-dots menu, all
  three styles shown at once.

