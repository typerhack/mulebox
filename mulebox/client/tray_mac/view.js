/* What the bar shows, from what the feed said and when: plain values in, plain values out, so it
   is tested without a menu bar (tests/client/test_tray_mac_view.py). The words of the menu are the
   feed's own (`mulebox status --bar --menu`); the few here are for when the feed says nothing. */
"use strict";

const SILENT_S = 180;     // the feed prints at least once a minute; this long without is no answer
const GIVE_UP_S = 60;     // nothing heard this long after the feed ended or the Mac woke
const BACKOFF_S = [1, 2, 4, 8, 16, 30];
const STATES = ["idle", "running", "needs_you", "unreachable"];
// What `look` may say more than a state (client/bar/standing.py); one not known here is the state alone.
const LOOKS = { needs_you: ["paused", "off"], unreachable: ["off"] };
const KINDS = ["head", "row", "separator"];
const LETTERS = ["a", "b", "c", "d", "e"];   // the five logos; the last, the mule head, by default
const ROLES = ["board", "cancel", "more"];   // the rows drawn as small buttons, side by side
const TRAY = ["refresh", "hide", "hide-until-login"];

const two = (n) => String(n).padStart(2, "0");
function clock(at) {
  const d = new Date(at * 1000);
  return `${two(d.getHours())}:${two(d.getMinutes())}`;
}

function backoff(tries) {
  return BACKOFF_S[Math.min(tries, BACKOFF_S.length - 1)];
}

// One line of the feed, or null for one that is not an object this version can read.
function parse(line) {
  let said;
  try { said = JSON.parse(line); } catch (e) { return null; }
  if (!said || typeof said !== "object" || !STATES.includes(said.state)) return null;
  return said;
}

const fact = (text) => ({ kind: "row", icon: null, text, enabled: false, run: null, tray: null, rows: [], gone: null,
  name: null, detail: "", said: "", role: null });
const act = (text, tray, icon) => ({ ...fact(text), enabled: true, tray, icon });
const line = () => ({ ...fact(""), kind: "separator" });

const plainText = (value) => (typeof value === "string" ? value.replace(/\s+/g, " ").trim() : "");

// A row as the menu draws it: every key there, and one it does not know is a plain greyed row.
function tidy(row) {
  const known = row && KINDS.includes(row.kind);
  const run = known && Array.isArray(row.run) && row.run.length && row.run.every((a) => typeof a === "string") ? row.run : null;
  const tray = known && TRAY.includes(row.tray) ? row.tray : null;
  const rows = known && Array.isArray(row.rows) ? row.rows.map(tidy) : [];
  return {
    kind: known ? row.kind : "row", icon: known && row.role === "history" ? "history" : (known && row.icon || null),
    text: String(row && row.text || "").replace(/\s+/g, " ").trim(),
    enabled: Boolean(known && row.enabled !== false && (run || tray || rows.length)), run, tray, rows,
    gone: known && typeof row.gone === "string" && row.gone || null,
    name: known && plainText(row.name) || null, detail: known ? plainText(row.detail) : "", said: known ? plainText(row.said) : "",
    role: known && ROLES.includes(row.role) ? row.role : null,
  };
}

/* The rows of a menu that is open. `drawn` is what it held when it opened, `next` what a new one
   would hold, `running` the ids of the jobs that still run. A row stays where it is and what it is,
   so a click does what was under the pointer; only its words follow, those over a list too, which is
   known by its button or its picture. A row whose job ended meanwhile says so, greyed. What is new waits for the menu to close. */
function held(drawn, next, running) {
  const acts = (r) => Boolean(r.run || r.tray), like = (r) => JSON.stringify([r.run, r.tray]);
  const plain = (r) => r.kind !== "separator" && !acts(r) && !r.rows.length && !r.role;
  const facts = next.filter(plain), same = drawn.filter(plain).length === facts.length;
  return drawn.map((row) => {
    if (row.rows.length) {
      const now = next.find((r) => r.rows.length && r.role === row.role && (row.role || r.icon === row.icon));
      // Only the running jobs are told apart from those that ended: one that waits is in its list or not.
      return { ...(now || row), rows: held(row.rows, now ? now.rows : [], row.icon === "clock" ? [] : running) };
    }
    if (acts(row)) {
      const now = next.filter((r) => like(r) === like(row));
      if (now.length === 1 && drawn.filter((r) => like(r) === like(row)).length === 1) return now[0];
      const ended = row.gone && row.run && running && !row.run.some((word) => running.includes(word));
      return ended ? { ...row, text: row.gone, enabled: false, run: null, name: null, detail: "", said: "" } : row;
    }
    return plain(row) && same ? facts.shift() : row;
  });
}

// Which list a row opens: a button's by its role, the others' by their picture.
const listOf = (row) => row.role || row.icon;

/* The rows as the menu draws them. One with a list (what waits, History) is a `fold`, its rows right
   under it, hidden until it is the one opened (`open`, listOf). Those with a role are one item of small
   buttons, and under it the rows of the button that is pressed, those of the others hidden. `plain`: for a keyboard or
   a screen reader, which reach nothing inside such an item, they stay rows with a submenu. */
function laid(rows, open, plain) {
  if (plain) return rows;
  const tools = rows.filter((r) => r.role);
  const under = (row) => row.rows.map((r) => ({ ...r, hidden: listOf(row) !== open }));
  const folds = (r) => !r.role && r.rows.length && ["clock", "history"].includes(r.icon);
  return rows.flatMap((r) => {
    if (r === tools[0]) return [{ ...fact(""), kind: "buttons", tools, open }, ...tools.flatMap(under)];
    if (folds(r)) return [{ ...r, kind: "fold", open: listOf(r) === open }, ...under(r)];
    return r.role ? [] : [r];
  });
}

// The same rows with nothing left to click but what the bar itself does.
function greyed(rows) {
  return rows.map((row) => {
    const below = greyed(row.rows);
    return { ...row, run: null, rows: below, enabled: Boolean(row.tray || below.some((r) => r.enabled)) };
  });
}

// What to run when the menu of `said` opens: the feed's own words for "these failures are seen" or for
// "ask the node", or null. A failure that came after the menu was drawn is not among them.
function seenRun(said) {
  const run = said && said.seen_run;
  const ours = Array.isArray(run) && [2, 4].includes(run.length) && run.every((a) => typeof a === "string") &&
    ["status", "--bar", "--seen"].slice(0, run.length).every((word, i) => run[i] === word);
  return ours ? run : null;
}

/* Hiding: `remove` takes the icon out of the login items, `write` keeps that it is hidden, each true
   when it worked. Null when the icon may go, else why it stays: gone but back at the next login, with
   nothing said, is worse than still there. */
function hideFirst(until, remove, write) {
  if (until === "for-good" && !remove()) {
    return "Turn the icon off: could not take it out of the login items. Run: mulebox tray off";
  }
  return write() ? null : "Turn the icon off: could not write that it is hidden. Run: mulebox tray off";
}

const hasTray = (rows) => rows.some((r) => r.tray || hasTray(r.rows));
const OWN = () => [line(), act("Try again", "refresh", "rotate-cw"),
  { ...act("More", null, "ellipsis"), role: "more", rows: [act("Turn the icon off", "hide", "eye-off"),
    act("Turn it off until I log in again", "hide-until-login", "eye-off"), { ...fact("Bring it back: mulebox tray on"), icon: "terminal" }] }];

/* `m`: `said` the last object read or null, `heard` when, `ended` when the feed last ended or the
   Mac woke with nothing heard since (null while it is heard), `woke` whether it was the latter,
   `trouble` why the feed cannot start, `failed` the last click that did not work. All in seconds. */
function view(m, now) {
  const quiet = m.ended === null ? now - m.heard > SILENT_S : now - m.ended > GIVE_UP_S;
  const lost = Boolean(m.trouble) || quiet;
  let out;
  if (!m.said) {
    const text = lost ? "mulebox gives no answer" : "Asking the node";
    out = { state: "unreachable", dim: !lost, title: text, label: "",
      rows: [fact(text), ...(m.trouble ? [fact(m.trouble)] : []), ...OWN()] };
  } else {
    const rows = (Array.isArray(m.said.menu) ? m.said.menu : [fact(m.said.state.replace("_", " "))]).map(tidy);
    const own = hasTray(rows) ? [] : OWN();
    const title = typeof m.said.title === "string" && m.said.title || "mulebox";
    const late = now - (m.said.at || m.heard) > SILENT_S && !m.said.old && m.said.state !== "unreachable";
    if (!lost && !m.woke && !late) {
      out = { state: m.said.state, dim: false, title, label: typeof m.said.label === "string" ? m.said.label : "", rows: [...rows, ...own] };
    } else {
      const text = lost ? "mulebox gives no answer" : "Asking the node again";
      out = { state: lost ? "unreachable" : m.said.state, dim: !lost, title: text, label: "",
        rows: [fact(text), ...(m.trouble ? [fact(m.trouble)] : []), line(),
          fact(`As it was at ${clock(m.said.at || m.heard)}:`), ...greyed(rows), ...own] };
    }
  }
  if (m.failed) out.rows = [fact(`Did not work: ${m.failed}`), line(), ...out.rows];
  const part = m.said && m.said.upgrade;   // eighths of an upgrade, which the logo fills up with
  out.icon = out.state === "running" && Number.isInteger(part) && part >= 0 ? `upgrade_${Math.min(part, 7)}` : out.state;
  if (m.said && !lost && LOOKS[m.said.state] && LOOKS[m.said.state].includes(m.said.look)) out.icon = m.said.look;
  // The way in, from the feed's last answer; a lost one has none.
  if (out.state !== "unreachable" && m.said.route && m.said.route.via === "relay") out.icon += "_relay";
  out.logo = m.said && LETTERS.includes(m.said.logo) ? m.said.logo : LETTERS[4];
  return out;
}

// Avoid redundant writes and defer button changes during tracking as a precaution.
// Frequent width changes in the two-display drill did not reproduce the large offset.
function updateButton(button, before, v, tracking, image, leading, only) {
  if (tracking) return before;
  if (!before || before.logo !== v.logo || before.icon !== v.icon) button.setImage(image(v.logo, v.icon));
  if (!before || before.label !== v.label) {
    button.setTitle(v.label);
    if (!before || Boolean(before.label) !== Boolean(v.label)) button.setImagePosition(v.label ? leading : only);
  }
  if (!before || before.dim !== v.dim) button.setAppearsDisabled(v.dim);
  if (!before || before.title !== v.title) {
    button.setToolTip(`mulebox: ${v.title}`);
    button.setAccessibilityLabel(`mulebox: ${v.title}`);
  }
  return v;
}

/* Where the menu's top left corner goes, in AppKit's coordinates (up is more). With two displays macOS
   shows a copy of the icon on one of them, at another place where a notch pushes icons aside. The first
   click on the copy moves the real icon there, by way of a wrong place: until it is done, the icon's
   window and the click itself both say one hundreds of points away, and a menu macOS places itself
   opened there (seen 2026-12-26: 260). The pointer is always where it is. `pointer` with `inside`, how far into the
   icon it was pressed, is null for a key or a screen reader. */
const MENU_LEFT = 5, MENU_DOWN = 6;   // where macOS starts a menu of its own, from its icon
const NEAR = 40;   // a hand moves on this far while the click is on its way
function menuSpot(icon, pointer, screens) {
  const spot = (left, under) => ({ x: left - MENU_LEFT, y: under - MENU_DOWN });
  const wide = icon.size.width, x = icon.origin.x, top = (frame) => frame.origin.y + frame.size.height;
  const on = (frame) => pointer.x >= frame.origin.x && pointer.x < frame.origin.x + frame.size.width &&
    pointer.y >= frame.origin.y && pointer.y <= top(frame);
  const screen = pointer && screens.find((one) => on(one.frame));
  if (!screen) return spot(x, icon.origin.y);
  // A menu bar that hides itself is not taken off what is visible.
  const hides = top(screen.visible) >= top(screen.frame);
  const under = hides ? top(screen.frame) - icon.size.height : top(screen.visible);
  const there = x >= screen.frame.origin.x && pointer.x >= x - NEAR && pointer.x <= x + wide + NEAR;
  const inside = pointer.inside >= 0 && pointer.inside <= wide ? pointer.inside : wide / 2;
  return spot(there ? x : pointer.x - inside, under);
}
