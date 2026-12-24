/* What the bar shows, from what the feed said and when: plain values in, plain values out, so it
   is tested without a menu bar (tests/client/test_tray_mac_view.py). The words of the menu are the
   feed's own (`mulebox status --bar --menu`); the few here are for when the feed says nothing. */
"use strict";

const SILENT_S = 180;     // the feed prints at least once a minute; this long without is no answer
const GIVE_UP_S = 60;     // nothing heard this long after the feed ended or the Mac woke
const BACKOFF_S = [1, 2, 4, 8, 16, 30];
const STATES = ["idle", "running", "needs_you", "unreachable"];
const KINDS = ["head", "row", "separator"];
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

const fact = (text) => ({ kind: "row", icon: null, text, enabled: false, run: null, tray: null, rows: [] });
const act = (icon, text, tray) => ({ kind: "row", icon, text, enabled: true, run: null, tray, rows: [] });
const headRow = (text) => ({ ...fact(text), kind: "head" });
const line = () => ({ ...fact(""), kind: "separator" });

// A row as the menu draws it: every key there, and one it does not know is a plain greyed row.
function tidy(row) {
  const known = row && KINDS.includes(row.kind);
  const run = known && Array.isArray(row.run) && row.run.length && row.run.every((a) => typeof a === "string") ? row.run : null;
  const tray = known && TRAY.includes(row.tray) ? row.tray : null;
  const rows = known && Array.isArray(row.rows) ? row.rows.map(tidy) : [];
  return {
    kind: known ? row.kind : "row", icon: known && row.icon || null,
    text: String(row && row.text || "").replace(/\s+/g, " ").trim(),
    enabled: Boolean(known && row.enabled !== false && (run || tray || rows.length)), run, tray, rows,
  };
}

// The same rows with nothing left to click but what the bar itself does.
function greyed(rows) {
  return rows.map((row) => {
    const below = greyed(row.rows);
    return { ...row, run: null, rows: below, enabled: Boolean(row.tray || below.some((r) => r.enabled)) };
  });
}

// What to run when the menu of `said` opens: the feed's own words for "these failures are seen", or
// null. A failure that came after the menu was drawn is not among them.
function seenRun(said) {
  const run = said && said.seen_run;
  const ours = Array.isArray(run) && run.length === 4 && run.every((a) => typeof a === "string") &&
    ["status", "--bar", "--seen"].every((word, i) => run[i] === word);
  return ours ? run : null;
}

/* Hiding: `remove` takes the icon out of the login items, `write` keeps that it is hidden, each true
   when it worked. Null when the icon may go, else why it stays: gone but back at the next login, with
   nothing said, is worse than still there. */
function hideFirst(until, remove, write) {
  if (until === "for-good" && !remove()) {
    return "Hide the icon for good: could not take it out of the login items. Run: mulebox tray hide";
  }
  return write() ? null : "Hide the icon: could not write that it is hidden. Run: mulebox tray hide";
}

const hasTray = (rows) => rows.some((r) => r.tray || hasTray(r.rows));
const OWN = () => [line(), act("rotate-cw", "Try again now", "refresh"),
  { ...act("eye-off", "Hide the icon", null), rows: [act("eye-off", "Until I log in again", "hide-until-login"),
    act("eye-off", "For good", "hide"), fact("Bring it back: mulebox tray show")] }];

/* `m`: `said` the last object read or null, `heard` when, `ended` when the feed last ended or the
   Mac woke with nothing heard since (null while it is heard), `woke` whether it was the latter,
   `trouble` why the feed cannot start, `failed` the last click that did not work. All in seconds. */
function view(m, now) {
  const quiet = m.ended === null ? now - m.heard > SILENT_S : now - m.ended > GIVE_UP_S;
  const lost = Boolean(m.trouble) || quiet;
  let out;
  if (!m.said) {
    const text = lost ? "mulebox gives no answer" : "Asking the node";
    out = { state: "unreachable", dim: !lost, title: text,
      rows: [headRow(text), ...(m.trouble ? [fact(m.trouble)] : []), ...OWN()] };
  } else {
    const rows = (Array.isArray(m.said.menu) ? m.said.menu : [headRow(m.said.state.replace("_", " "))]).map(tidy);
    const own = hasTray(rows) ? [] : OWN();
    const title = (rows.find((r) => r.text) || fact("mulebox")).text;
    const late = now - (m.said.at || m.heard) > SILENT_S && !m.said.old && m.said.state !== "unreachable";
    if (!lost && !m.woke && !late) {
      out = { state: m.said.state, dim: false, title, rows: [...rows, ...own] };
    } else {
      const text = lost ? "mulebox gives no answer" : "Asking the node again";
      out = { state: lost ? "unreachable" : m.said.state, dim: !lost, title: text,
        rows: [headRow(text), ...(m.trouble ? [fact(m.trouble)] : []), line(),
          headRow(`As it was at ${clock(m.said.at || m.heard)}`), ...greyed(rows).map((r) => r.kind === "head" ? { ...r, kind: "row" } : r), ...own] };
    }
  }
  if (m.failed) out.rows = [...out.rows, line(), fact(`Did not work: ${m.failed}`)];
  return out;
}
