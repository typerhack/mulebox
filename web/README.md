# The dashboard's front end

React 19, Vite, TypeScript and Tailwind CSS v4, following the design system
([../docs/design-system.md](../docs/design-system.md)). What it shows and which routes it reads:
[../docs/interfaces-m2.md](../docs/interfaces-m2.md).

## Work on it

Node 22 and npm.

```sh
cd web
npm ci
npm run dev          # http://localhost:5173/app/ with made-up data
```

`npm run dev` alone serves a stand-in API (`dev/mock.ts`, `dev/fixtures.ts`): a queue with every
kind of row, and controls that change it, so menus, arrows, Pause and Cancel can be tried without
touching a real queue, and a history of 120 jobs to search, filter and page (`dev/history.ts`).
`MULEBOX_MOCK_MACHINES=20 npm run dev` gives twenty machines.
`MULEBOX_MOCK_SCENE=split|wide|downloads|settings|order|quick|looks|tests|pauses|pause|upgrade|upgraded|notices|where` picks another queue (`dev/scenes.ts`; `notices` has a notice of every group for the notices panel, a resting node for the line kept in sight, and two running jobs on one node to move a boost between; `pauses` has one pause of every kind in the strip, `pause` a paused project with nothing waiting;
`upgrade` and `upgraded` an upgrade of build-1 at its restart, then passed: stop the server on
`upgrade` and start it on `upgraded` with `MULEBOX_MOCK_VERSION` and `MULEBOX_MOCK_TO` set to one
new version, and an open page goes through an upgrade's restart, `dev/upgrade.ts`);
`downloads` has the Down meter in each state, `settings` has node settings in every state the
settings window shows (with `MULEBOX_MOCK_MACHINES=4`, build-4 on 1.25 without the settings of
1.26, and build-2 with a size limit and cleanup on its own off), `order` has the order rules on (`dev/order.ts`), `quick` has Quick jobs first on with a job in the quick place (`dev/quick.ts`), `tests` has a finished job in each situation of
"Proof that tests ran" (`dev/tests.ts`), and
`where` (with `MULEBOX_MOCK_MACHINES=4`) has nodes in other places for Where jobs go (`dev/placement.ts`);
`home-broken`, `home-gone`, `home-updating`, `home-off`, `home-fault` and, for a dev machine's own page, `away-relay-off`, `away-lock-shut`,
`away-unreachable` and more have nothing to show and say why (`dev/screens.ts`; `/api/dev/screen?show=<name>` switches while the server
runs). The screens the servers send by themselves are at `/app/screens/<name>.html` (`dev/screenPages.tsx`);
`MULEBOX_MOCK_CONTROLS=off` turns the controls off.

To see real data, point it at a dashboard; requests go through Vite's proxy:

```sh
MULEBOX_DASHBOARD=http://192.168.1.50:8090 npm run dev
```

Reading works. The dashboard refuses changes from the dev server's origin, as it would from any
page that is not its own, so try the controls against the stand-in.

## Checks

```sh
npm run lint         # eslint, then scripts/check-classes.mjs
npm run typecheck
npm test             # vitest
npm run build        # into ../mulebox/dashboard/app/, with compressed copies, which the Python package ships
```

The repository's CI runs the same four (`web` job).

## Rules

- **Tokens only.** `src/styles/theme.css` maps
  [../docs/design-system/tokens.css](../docs/design-system/tokens.css) into Tailwind and leaves
  Tailwind's own palette and scales out, so `gap-3` is `--space-3` and `text-ink-2` is
  `--text-2`. tokens.css is imported by path and never copied. `scripts/check-classes.mjs` fails
  on an arbitrary value (`w-[10px]`), a duration or a colour typed into code, and a colour or
  px length in a stylesheet other than theme.css. A size the design system states in words but
  has no token for is named once, in theme.css, derived from a token.
- **The page's security policy** allows scripts, styles, fonts and images from its own origin
  only, and no inline script or style. React sets styles through the DOM, which is allowed.
  Do not add a library that injects a `<style>` element (Radix's Select and ScrollArea do, and
  its modal layers lock scrolling that way: menus here are `modal={false}`).
- **Small modules**, as in the rest of the repository: under about 300 lines, one job each.
  `src/lib/` holds what needs no React and has the tests; `src/ui/` the design system's
  components; `src/features/` one folder per view; `src/state/` the live data.
- **No state library.** The event stream (`/api/events`) fills small stores (`src/lib/store.ts`)
  that components read with `useSyncExternalStore`.
- Icons are Lucide, outline. An icon that stands alone has a tooltip and an accessible name.

## How it is served

`npm run build` writes static files to `mulebox/dashboard/app/` (not in git). The dashboard
serves them at `/` and `/app/` (`mulebox/dashboard/pages.py`); without them `/` answers 503 with
how to build. `mulebox setup` runs the build before it makes the wheel it sends, so a build
machine needs no Node.js, and stops when it cannot (no npm on the dev machine).

The sign-in page of `lan` mode is a second entry, `login.html` with `src/login/login.css`: no
script, tokens and fonts only. It builds to fixed names, `login.css` and `fonts/<name>.woff2`,
which the server lets through before a session exists (`mulebox/dashboard/login.py`); keep
them fixed. Its theme follows the system setting.
