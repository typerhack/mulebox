/* M31.1 mockup: mulebox in the desktop's bar. Draws the icons, the bars, the menus and the Waybar
   module from the data below, so every option shows the same five cases. In a function of its own, as mock.js has names of its
   own (btn, panel). The page's frame, its
   theme switch and the Lucide icons are ../m33/mock.js's. Example data only. */
(() => {
Object.assign(ICONS, {
  "house": "<path d='M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8'/><path d='M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'/>",
  "layout-dashboard": "<rect width='7' height='9' x='3' y='3' rx='1'/><rect width='7' height='5' x='14' y='3' rx='1'/><rect width='7' height='9' x='14' y='12' rx='1'/><rect width='7' height='5' x='3' y='16' rx='1'/>",
  "wifi": "<path d='M12 20h.01'/><path d='M2 8.82a15 15 0 0 1 20 0'/><path d='M5 12.859a10 10 0 0 1 14 0'/><path d='M8.5 16.429a5 5 0 0 1 7 0'/>",
  "battery": "<rect width='16' height='10' x='2' y='7' rx='2'/><path d='M22 11v2'/>",
  "eye-off": "<path d='M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49'/><path d='M14.084 14.158a3 3 0 0 1-4.242-4.242'/><path d='M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143'/><path d='m2 2 20 20'/>",
  "log-in": "<path d='m10 17 5-5-5-5'/><path d='M15 12H3'/><path d='M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4'/>",
});

/* ---------- The mule head (web/src/lib/logos.ts, mark E), on its 32 unit grid ---------- */
const HEAD = "M2 31 Q2 22 8 17 L3 18 Q5 13 10 12 Q5 8 5 1 Q12 2 14 11 Q15 3 22 0 Q22 7 19 11 Q23 12 24 16 L30 22 C34 27 28 33 23 30 L15 26 L12 31 Z";
const EYES = " M17 17 a2 2 0 1 0 4 0 a2 2 0 1 0 -4 0 M25 24.5 a1.5 1.5 0 1 0 3 0 a1.5 1.5 0 1 0 -3 0";
const FIT = "translate(1.6 1.6) scale(0.9)";   // room for the outline's stroke at the edges
let masks = 0;

const solid = `<path fill="currentColor" fill-rule="evenodd" d="${HEAD}${EYES}"/>`;
const outline = `<path fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round" d="${HEAD}"/><circle fill="currentColor" cx="19" cy="17.5" r="2"/>`;
const SLASH = "M4 3 L29 30";
const PLAY = "M22.5 0.5 L31.5 6 L22.5 11.5 Z";
const BANG = `<rect fill="currentColor" x="25" y="0" width="4" height="8.5" rx="1.4"/><circle fill="currentColor" cx="27" cy="12.2" r="2.2"/>`;
const DOT = `<circle fill="currentColor" cx="26" cy="6.5" r="5.5"/>`;

// One icon: a head, what is cut out of it (so a mark never touches it), and the mark.
function icon(head, cut = "", mark = "") {
  const id = `bxm${++masks}`;
  return `<svg class="bx-i" viewBox="0 0 32 32" aria-hidden="true"><mask id="${id}"><rect width="32" height="32" fill="white"/>${cut}</mask>` +
    `<g mask="url(#${id})"><g transform="${FIT}">${head}</g></g>${mark}</svg>`;
}
const slashCut = `<path d="${SLASH}" stroke="black" stroke-width="8" stroke-linecap="round"/>`;
const slashMark = `<path d="${SLASH}" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>`;
const cornerCut = `<circle cx="26.5" cy="6.5" r="8.5" fill="black"/>`;

const STATES = ["idle", "running", "needs", "unreachable"];
const WORDS = { idle: "Idle", running: "Running", needs: "Needs you", unreachable: "Unreachable" };
const ICON = {
  // A: the head never changes; a mark in the free corner beside the ear says the state.
  a: {
    idle: () => icon(solid),
    running: () => icon(solid, cornerCut, `<path fill="currentColor" d="${PLAY}"/>`),
    needs: () => icon(solid, cornerCut, BANG),
    unreachable: () => icon(solid, slashCut, slashMark),
  },
  // B: the head itself is the state: empty, full, full with a dot, empty and struck through.
  b: {
    idle: () => icon(outline),
    running: () => icon(solid),
    needs: () => icon(solid, cornerCut, DOT),
    unreachable: () => icon(outline, slashCut, slashMark),
  },
};
ICON.c = ICON.b;
const COUNT = { idle: "", running: "2", needs: "!1", unreachable: "" };

const BARS = [
  ["macOS menu bar", "light, template image, 18 px", "bx-light", ""],
  ["macOS menu bar", "dark, template image, 18 px", "bx-dark", ""],
  ["GNOME top bar", "symbolic icon, 16 px", "bx-dark", "s16"],
  ["KDE or Xfce panel", "light, 22 px", "bx-light", "s22"],
];

function icons(opt) {
  const cell = (state, near) => `<span class="bx-cell">${near ? ic("wifi", "bx-near far") : ""}${ICON[opt][state]()}` +
    `${opt === "c" && COUNT[state] ? `<span class="bx-count">${COUNT[state]}</span>` : ""}${near ? ic("battery", "bx-near") : ""}</span>`;
  const heads = `<div class="bx-line heads"><span class="bx-where"></span><div class="bx-cols heads">${STATES.map((s) => `<span>${WORDS[s]}</span>`).join("")}</div></div>`;
  const bars = BARS.map(([name, what, tone, size]) =>
    `<div class="bx-line"><span class="bx-where"><b>${name}</b>${what}</span><div class="bx-cols bx-strip ${tone} ${size}">${STATES.map((s) => cell(s, true)).join("")}</div></div>`).join("");
  const zoom = `<div class="bx-line"><span class="bx-where"><b>The drawing</b>four times the size</span><div class="bx-cols bx-zoom">${STATES.map((s) => cell(s, false)).join("")}</div></div>`;
  return `<div class="bx-grid">${heads}${bars}${zoom}</div>`;
}

/* ---------- The menu ---------- */
const row = (icn, text, cls = "") => `<div class="bx-row ${cls}">${icn ? ic(icn, "s") : ""}<span>${text}</span></div>`;
const off = (icn, text) => row(icn, text, icn ? "off" : "off plain");
const head = (text) => row("", text, "head");
const label = (text) => row("", text, "label");
const more = (icn, text, open) => `<div class="bx-row ${open ? "open" : ""}">${ic(icn, "s")}<span>${text}</span>${ic("chevron-right", "s bx-go")}</div>`;
const SEP = `<div class="bx-sep"></div>`;
const menu = (rows, cls = "") => `<div class="bx-menu ${cls}" role="img" aria-label="A menu, drawn">${rows.join("")}</div>`;

const MINE = [row("circle-check", "example-app lint passed, 12m ago"), row("circle-x", "example-app check failed, 1h ago"), row("circle-check", "example-api test passed, 2h ago")];
const NODES = [off("server", "build-1: 2 of 2 slots busy"), off("server", "mac-1: free")];
const acts = ({ away, failure = true, pause = "Pause a node", stale } = {}) => [
  away ? off("layout-dashboard", "Open the dashboard: only at home") : row("layout-dashboard", "Open the dashboard"),
  away ? off("circle-x", "Open the latest failure: only at home") : failure ? row("circle-x", "Open the latest failure") : off("circle-x", "No failure to open"),
  away || stale ? off("pause", away ? "Pause or resume: only at home" : "Pause or resume: no answer") : more("pause", pause),
  row("rotate-cw", stale ? "Try again now" : "Refresh"),
  off("", stale ? "Last tried 14:11, next in 30s" : away ? "Updated 14:02, through the relay" : "Updated 14:02"),
  SEP, more("eye-off", "Hide the icon"),
];

const CASES = [
  ["busy", "Busy", "running", "at home"],
  ["idle", "Idle", "idle", "at home"],
  ["needs", "Needs you", "needs", "at home"],
  ["unreachable", "Unreachable", "unreachable", "old facts, said as old"],
  ["away", "Away from home", "running", "through the relay"],
];

const FLAT = {
  busy: () => [head("2 running, 3 waiting"), label("Running"), row("play", "example-app check, 4m of about 9m, on build-1"), row("play", "example-api test, 1m of about 3m, on build-1"),
    off("clock", "3 waiting, the next starts in about 5m"), SEP, label("From this dev machine"), ...MINE, SEP, ...NODES, off("house", "At home, over SSH"), SEP, ...acts()],
  idle: () => [head("Idle"), off("", "Nothing is running or waiting"), SEP, label("From this dev machine"), ...MINE.slice(0, 2), SEP,
    off("server", "build-1: free, 2 slots"), off("server", "mac-1: free"), off("house", "At home, over SSH"), SEP, ...acts()],
  needs: () => [head("Needs you: 1 failure, 1 ask, 1 pause"), row("circle-x", "example-app check failed 3m ago, exit 1"), row("bot", "Claude Code asks for 30 GB more space on build-1"),
    row("pause", "mac-1 paused by alice 20m ago: macOS update"), SEP, label("Running"), row("play", "example-api test, 1m of about 3m, on build-1"), off("clock", "Nothing waiting"), SEP,
    off("server", "build-1: 1 of 2 slots busy"), off("server", "mac-1: paused"), off("house", "At home, over SSH"), SEP, ...acts({ pause: "Resume mac-1, or pause a node" })],
  unreachable: () => [head("build-1 does not answer"), off("unplug", "Tried at home and through the relay"), SEP, label("As it was at 14:02, 9m ago"),
    off("play", "2 were running, 3 waiting"), off("circle-check", "example-app lint passed at 13:50"), off("circle-x", "example-app check failed at 13:01"), SEP, ...acts({ stale: true, failure: false })],
  away: () => [head("1 running, 1 waiting"), off("", "Your projects from away: example-app, example-api"), label("Running"), row("play", "example-app check, 4m of about 9m, on build-1"),
    off("clock", "1 waiting, starts in about 6m"), SEP, label("From this dev machine"), ...MINE.slice(0, 2), SEP, off("server", "build-1: answers"), off("radio", "Away, through the relay until 21:30"), SEP, ...acts({ away: true })],
};

// B: six short rows; the facts are one level down. Each case shows the submenu that matters there.
const top = (c, open) => {
  const n = { busy: [0, 2, 3], idle: [0, 0, 0], needs: [3, 1, 0], unreachable: [0, 2, 3], away: [0, 1, 1] }[c];
  const stale = c === "unreachable", away = c === "away";
  const rows = [head({ busy: "2 running, 3 waiting", idle: "Idle", needs: "Needs you: 3", unreachable: "build-1 does not answer", away: "1 running, 1 waiting" }[c])];
  if (stale) rows.push(off("", "As it was at 14:02, 9m ago"));
  if (n[0]) rows.push(more("triangle-alert", `Needs you (${n[0]})`, open === "needs"));
  rows.push(n[1] ? more("play", `${stale ? "Was running" : "Running"} (${n[1]})`, open === "running") : off("play", "Nothing running"));
  rows.push(n[2] ? more("clock", `${stale ? "Was waiting" : "Waiting"} (${n[2]})`, open === "waiting") : off("clock", "Nothing waiting"));
  rows.push(more("laptop", "From this dev machine", open === "mine"), more(away ? "radio" : stale ? "unplug" : "house", away ? "Nodes and route: away until 21:30" : stale ? "Nodes and route: no answer" : "Nodes and route: at home", open === "nodes"));
  return [...rows, SEP, ...acts({ away, stale, failure: c !== "idle" && !stale }).slice(0, 4), SEP, more("eye-off", "Hide the icon")];
};
const SUBS = {
  busy: ["running", [row("play", "example-app check, 4m of about 9m, on build-1"), row("play", "example-api test, 1m of about 3m, on build-1")]],
  idle: ["mine", MINE.slice(0, 2)],
  needs: ["needs", [row("circle-x", "example-app check failed 3m ago, exit 1"), row("bot", "Claude Code asks for 30 GB more space on build-1"), row("pause", "mac-1 paused by alice 20m ago: macOS update")]],
  unreachable: ["nodes", [off("unplug", "Tried at home and through the relay"), off("", "Last tried 14:11, next in 30s")]],
  away: ["nodes", [off("server", "build-1: answers"), off("radio", "Away, through the relay until 21:30"), off("", "Your projects from away: example-app, example-api")]],
};

// C: a small window of the tray's own, with the same facts as A and what a list cannot draw.
const card = (icn, title, right, note, pct) => `<div class="bx-card"><div class="top">${ic(icn, "s")}<b>${title}</b><span>${right}</span></div>` +
  `${pct == null ? "" : `<div class="bx-meter"><i style="width:${pct}%"></i></div>`}${note ? `<small>${note}</small>` : ""}</div>`;
const btn = (icn, text, dead) => `<span class="bx-btn" aria-disabled="${dead ? "true" : "false"}">${ic(icn, "s")}${text}</span>`;
const line = (icn, text, right = "") => `<div class="bx-pl">${ic(icn, "s")}<span>${text}</span><span class="r">${right}</span></div>`;
const RUN1 = card("play", "example-app check", "about 5m left", "on build-1, tests, 212 of 480", 44);
const RUN2 = card("play", "example-api test", "about 2m left", "on build-1, installing", 30);
const LAST = line("circle-check", "example-app lint passed", "12m ago") + line("circle-x", "example-app check failed", "1h ago");
const NODE2 = line("server", "build-1", "2 of 2 slots busy") + line("server", "mac-1", "free");
const PANEL = {
  busy: ["2 running, 3 waiting", "14:02", RUN1 + RUN2 + line("clock", "3 waiting", "next in about 5m") + LAST + NODE2 + line("house", "At home, over SSH"), false],
  idle: ["Idle", "14:02", `<p class="t2 sm">Nothing is running or waiting.</p>` + LAST + line("server", "build-1", "free, 2 slots") + line("server", "mac-1", "free") + line("house", "At home, over SSH"), false],
  needs: ["Needs you: 3", "14:02", card("circle-x", "example-app check failed", "3m ago", "exit 1, in tests: 2 of 480 failed") + card("bot", "Claude Code asks", "5m ago", "30 GB more space on build-1") +
    card("pause", "mac-1 is paused", "20m ago", "by alice: macOS update") + card("play", "example-api test", "about 2m left", "on build-1, installing", 30) + line("house", "At home, over SSH"), false],
  unreachable: ["build-1 does not answer", "as of 14:02", `<p class="bx-old sm">Tried at home and through the relay; next try in 30s. As it was 9m ago:</p><div class="bx-old">` +
    line("play", "2 were running, 3 waiting") + line("circle-check", "example-app lint passed", "13:50") + `</div>`, true],
  away: ["1 running, 1 waiting", "14:02", RUN1 + line("clock", "1 waiting", "in about 6m") + LAST + line("server", "build-1", "answers") + line("radio", "Away, through the relay", "until 21:30"), true],
};
const panel = (c) => {
  const [title, when, body, dead] = PANEL[c];
  return `<div class="bx-panel" role="img" aria-label="A small window, drawn"><div class="bx-panel-h">${ICON.b[CASES.find((x) => x[0] === c)[2]]()}${title}<span>${when}</span></div>${body}` +
    `<div class="bx-btns">${btn("layout-dashboard", "Dashboard", c === "away")}${btn("circle-x", "Failure", c !== "needs" && c !== "busy")}${btn("pause", "Pause", dead)}${btn("rotate-cw", "Refresh")}</div></div>`;
};

function menus(opt) {
  return `<div class="bx-cases">${CASES.map(([c, name, state, note]) => {
    const body = opt === "a" ? menu(FLAT[c]()) : opt === "b" ? menu(top(c, SUBS[c][0])) + menu(SUBS[c][1], "sub") : panel(c);
    return `<figure class="bx-case"><figcaption>${ICON.b[state]()}${name}<span>${note}</span></figcaption>${body}</figure>`;
  }).join("")}</div>`;
}

/* ---------- Waybar ---------- */
const WAY = {
  a: { idle: "○", running: "● 2 +3", needs: "! 1  ● 1", unreachable: "× 14:02", away: "● 1 +1 ⇄" },
  b: { idle: "idle", running: "2 run, 3 wait", needs: "1 failed, 1 run", unreachable: "no answer since 14:02", away: "1 run, 1 wait, away" },
  c: { idle: "mulebox idle", running: "example-app check 4m, 4 more", needs: "example-app check failed", unreachable: "build-1 not reached since 14:02", away: "example-app check 4m, 1 more, away" },
};
const WAYCASE = [["idle", "Idle", "idle"], ["running", "Busy", "running"], ["needs", "Needs you", "needs"], ["unreachable", "Unreachable", "unreachable old"], ["away", "Away from home", "running away"]];
function waybar(opt) {
  return `<div class="bx-way">${WAYCASE.map(([c, name, cls]) =>
    `<div class="bx-wayline"><span class="bx-where"><b>${name}</b></span><div class="bx-wb bx-dark"><span class="near">cpu 12%</span><span class="mod ${cls.split(" ")[0]}">${WAY[opt][c]}</span><span class="near">14:02</span></div>` +
    `<span class="bx-cls">class <code>${cls}</code></span></div>`).join("")}</div>`;
}

const TIPS = {
  "Busy": "mulebox: 2 running, 3 waiting\n\nrunning  example-app check  4m  build-1\nrunning  example-api test   1m  build-1\nwaiting  3, the next in about 5m\n\nfrom this dev machine\npassed   example-app lint   12m ago\nfailed   example-app check  1h ago\n\nbuild-1  2 of 2 slots busy\nmac-1    free\nat home, over SSH    updated 14:02",
  "Needs you": "mulebox: needs you\n\nfailed   example-app check  3m ago, exit 1\nask      Claude Code: 30 GB more space on build-1\npaused   mac-1, by alice 20m ago: macOS update\n\nrunning  example-api test   1m  build-1\n\nat home, over SSH    updated 14:02\nclick: open the latest failure",
  "Unreachable": "mulebox: build-1 does not answer\ntried at home and through the relay\nlast tried 14:11, next in 30s\n\nas it was at 14:02, 9m ago\n2 were running, 3 waiting\npassed   example-app lint   13:50",
};

/* ---------- Show and hide ---------- */
const term = (lines) => `<div class="bx-term" role="img" aria-label="A terminal, drawn">${lines.map(([cmd, out]) => `<div><b>$ ${cmd}</b></div>${out ? `<div class="o">${out}</div>` : ""}`).join("")}</div>`;
const fig = (name, note, body) => `<figure class="bx-case"><figcaption>${name}<span>${note}</span></figcaption>${body}</figure>`;
function hide() {
  const tail = menu([off("", "..."), row("rotate-cw", "Refresh"), off("", "Updated 14:02"), SEP, more("eye-off", "Hide the icon", true)]) +
    menu([row("eye-off", "Until I log in again"), row("eye-off", "For good"), off("", "Bring it back: mulebox tray show"), SEP, row("log-in", "Start at login: on")], "sub");
  return `<div class="bx-cases">${fig("In the icon's menu", "macOS and Linux, the same rows", tail)}` +
    fig("From a terminal", "works when the icon is gone", term([["mulebox tray show", "the icon is in the menu bar, and starts at login"], ["mulebox tray hide", "hidden, and no longer started at login\nbring it back: mulebox tray show"],
      ["mulebox tray status", "hidden by you on this dev machine (2026-12-24 14:02)\nthis desktop has a tray: yes (KDE Plasma)"]])) +
    fig("First time", "nothing shows until asked", term([["mulebox tray install", "installed as a user service (systemd), starts at login\nthe icon is in the tray\nhide it: mulebox tray hide, or the icon's own menu"]])) + `</div>`;
}

/* ---------- The icon changing ---------- */
const STEPS = [
  ["idle", "14:00", "Nothing in line", "Outline."],
  ["running", "14:01", "A job is sent and waits", "Full: a waiting job counts as work."],
  ["running", "14:03", "It starts", "No change: the menu's first row says 1 running."],
  ["needs", "14:12", "It fails", "The dot, within 5 s of the node knowing."],
  ["idle", "14:15", "The menu is opened", "Seen: the dot goes, and with nothing else in line, back to the outline."],
];
const LOST = [
  ["running", "14:20", "A job runs", "Full."],
  ["running", "14:20:30", "One refresh missed", "Kept: the menu says Updated 14:20."],
  ["unreachable", "14:21:30", "Three missed", "Struck through, never the dot."],
  ["running", "14:26", "The node answers", "Back to what is true now."],
];
const strip = (steps) => `<ol class="bx-seq">${steps.map(([st, at, what, why]) =>
  `<li><span class="bx-chip bx-dark">${ICON.b[st]()}</span><span class="num t3 sm">${at}</span><b>${what}</b><span class="t2 sm">${why}</span></li>`).join("")}</ol>`;
function sequence() {
  return `<h3 class="bx-sub">One job, from waiting to seen</h3>${strip(STEPS)}<h3 class="bx-sub">Losing the connection</h3>${strip(LOST)}` +
    `<h3 class="bx-sub">As it moves</h3><div class="bx-live"><span class="bx-chip bx-dark big" id="bx-live-i">${ICON.b.idle()}</span>` +
    `<span id="bx-live-t" class="t2" aria-live="polite">Nothing in line</span><button type="button" class="btn small" id="bx-play">${ic("play", "s")}Play both</button></div>`;
}
function play() {
  const box = document.getElementById("bx-live-i"), text = document.getElementById("bx-live-t"), all = [...STEPS, ...LOST, STEPS[0]];
  const fade = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--dur-base")) || 0;
  let n = 0;
  const step = () => {
    const [st, at, what] = all[n];
    box.classList.add("out");                       // one cross-fade of --dur-base; 0 ms with reduced motion
    setTimeout(() => { box.innerHTML = ICON.b[st](); box.classList.remove("out"); text.textContent = `${at}  ${what}`; }, fade);
    if (++n < all.length) setTimeout(step, 1500);
  };
  step();
}

document.querySelectorAll("[data-hide]").forEach((el) => { el.innerHTML = hide(); });
document.querySelectorAll("[data-seq]").forEach((el) => { el.innerHTML = sequence(); });
document.getElementById("bx-play")?.addEventListener("click", play);
document.querySelectorAll("[data-icons]").forEach((el) => { el.innerHTML = icons(el.dataset.icons); });
document.querySelectorAll("[data-menus]").forEach((el) => { el.innerHTML = menus(el.dataset.menus); });
document.querySelectorAll("[data-waybar]").forEach((el) => { el.innerHTML = waybar(el.dataset.waybar); });
document.querySelectorAll("[data-tips]").forEach((el) => {
  el.innerHTML = Object.entries(TIPS).map(([name, text]) => `<figure class="bx-case"><figcaption>${name}</figcaption><div class="bx-tipbox">${text}</div></figure>`).join("");
});
Mock.start({});
})();
