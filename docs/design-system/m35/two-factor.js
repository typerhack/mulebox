/* M35.3 mockup: 2FA without a relay, in Settings. Uses ../m33/mock.js's kit (ICONS, ic, ib, btn,
   Mock); the icons it lacks are added here, Lucide's own paths. Nothing is wired: the fields are
   real inputs, the state switch and B's choice of way answer, no more. */
Object.assign(ICONS, {
  "lock-keyhole": "<circle cx='12' cy='16' r='1'/><rect x='3' y='10' width='18' height='12' rx='2'/><path d='M7 10V7a5 5 0 0 1 10 0v3'/>",
  "lock-keyhole-open": "<circle cx='12' cy='16' r='1'/><rect width='18' height='12' x='3' y='10' rx='2'/><path d='M7 10V7a5 5 0 0 1 9.33-2.5'/>",
  "shield": "<path d='M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z'/>",
  "shield-check": "<path d='M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z'/><path d='m9 12 2 2 4-4'/>",
  "smartphone": "<rect width='14' height='20' x='5' y='2' rx='2' ry='2'/><path d='M12 18h.01'/>",
  "qr-code": "<rect width='5' height='5' x='3' y='3' rx='1'/><rect width='5' height='5' x='16' y='3' rx='1'/><rect width='5' height='5' x='3' y='16' rx='1'/><path d='M21 16h-3a2 2 0 0 0-2 2v3'/><path d='M21 21v.01'/><path d='M12 7v3a2 2 0 0 1-2 2H7'/><path d='M3 12h.01'/><path d='M12 3h.01'/><path d='M12 16v.01'/><path d='M16 12h1'/><path d='M21 12v.01'/><path d='M12 21v-1'/>",
  "circle-alert": "<circle cx='12' cy='12' r='10'/><line x1='12' x2='12' y1='8' y2='12'/><line x1='12' x2='12.01' y1='16' y2='16'/>",
  "terminal": "<path d='M12 19h8'/><path d='m4 17 6-6-6-6'/>",
  "settings": "<path d='M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915'/><circle cx='12' cy='12' r='3'/>",
  "archive": "<rect width='20' height='5' x='2' y='3' rx='1'/><path d='M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8'/><path d='M10 12h4'/>",
  "monitor": "<rect width='20' height='14' x='2' y='3' rx='2'/><line x1='8' x2='16' y1='21' y2='21'/><line x1='12' x2='12' y1='17' y2='21'/>",
  "feather": "<path d='M14.086 18.412A2 2 0 0112.67 19H5v-7.672a2 2 0 01.586-1.414L11.75 3.75a6 6 0 118.49 8.49z'/><path d='M16 8 2 22'/><path d='M17.488 15H9'/>",
});

const NODE = "build-1", DEV = "alice-laptop", ADDR = "http://192.168.1.50:8090", RANGE = "192.168.1.0/24";
const CMD1 = "mulebox 2fa setup", CMD2 = "mulebox 2fa setup --on-page", PWCMD = "mulebox dashboard password";
const RESET = "sudo -u mulebox-gateway /usr/local/bin/mulebox-gateway --store /var/lib/mulebox-gateway reset-2fa";
const KEY = "7KQ4-M2XP-9TDW", SECRET = "MULE BOXE XAMP LE23 4567 ABCD EFGH";   // made up, like the QR drawing
let uid = 0;
const nid = () => `f${++uid}`;
const says = (i, o) => (o.err ? `<p class="err" id="${i}d" role="alert">${ic("circle-alert", "s")}<span>${o.err}</span></p>` : o.hint ? `<p class="hint" id="${i}d">${o.hint}</p>` : "");
const told = (i, o) => `${o.err ? 'aria-invalid="true"' : ""} ${o.err || o.hint ? `aria-describedby="${i}d"` : ""} ${o.off ? "disabled" : ""}`;
function code(o = {}) {
  const i = nid();
  return `<div class="fld"><label for="${i}">${o.label || "First code the app shows"}</label>
    <input id="${i}" class="code num ${o.err ? "bad" : ""}" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="000000" value="${o.value || ""}" ${told(i, o)}>${says(i, o)}</div>`;
}
function keyField(o = {}) {
  const i = nid();
  return `<div class="fld"><label for="${i}">Key the command printed</label>
    <input id="${i}" class="code key ${o.err ? "bad" : ""}" type="text" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="14" placeholder="XXXX-XXXX-XXXX" value="${o.value || ""}" ${told(i, o)}>${says(i, o)}</div>`;
}
const copy = (text, cls = "") => `<div class="cmd"><code class="${cls}">${text}</code>${ib("copy", "Copy")}</div>`;
const run = (cmd, label = "On your dev machine, run") => `<div class="fld"><span class="lab">${label}</span>${copy(cmd)}</div>`;
const box = (icon, tone, headText, rest, action = "") => `<div class="pw-state">${ic(icon, tone)}<p><b class="b">${headText}</b> <span class="t2">${rest}</span></p>${action}</div>`;
const head = (title, text, icon) => `<header><h4>${ic(icon)}${title}</h4><p>${text}</p></header>`;
const lone = (html) => `<div class="pane lone">${html}</div>`;
const toast = (text) => `<div class="toast still" role="status">${ic("circle-check", "s c-passed")}<p>${text}</p>${ib("x", "Close")}</div>`;
const note = (icon, html, cls = "t2") => `<p class="note-line ${cls}">${ic(icon, "s")}<span>${html}</span></p>`;

/* A drawing of a QR code: three corner marks and noise. It holds nothing and reads as nothing. */
function qr() {
  let seed = 7, cells = "";
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const corner = (x, y) => (x < 8 && y < 8) || (x > 16 && y < 8) || (x < 8 && y > 16);
  const eye = (x, y) => `<rect x="${x}" y="${y}" width="7" height="7"/><rect class="p" x="${x + 1}" y="${y + 1}" width="5" height="5"/><rect x="${x + 2}" y="${y + 2}" width="3" height="3"/>`;
  for (let y = 0; y < 25; y++) for (let x = 0; x < 25; x++) if (!corner(x, y) && rnd() > 0.52) cells += `M${x} ${y}h1v1h-1z`;
  return `<svg class="qr" viewBox="-2 -2 29 29" role="img" aria-label="QR code for the authenticator app (a drawing here; it holds nothing)"><rect class="p" x="-2" y="-2" width="29" height="29"/><path d="${cells}"/>${eye(0, 0)}${eye(18, 0)}${eye(0, 18)}</svg>`;
}

/* What every option says the same way. */
const HEAD = head("2FA", `A six-digit code from the authenticator app on your phone, asked for the few acts that must really be you. Never asked at sign-in. One secret, kept on ${NODE} where jobs cannot read it. It has its own steps and is not part of Save.`, "shield-check");
const OFF = box("shield", "t2", "2FA is off.", `The first dashboard password, pairing a dev machine and away mode cannot be done from here until it is on.`);
const HTTP = `<p class="note-line warn">${ic("triangle-alert", "s c-warning")}<span><b class="b">This dashboard is on plain HTTP.</b> The secret comes to this page once, and anyone listening on your network could read it on the way. The terminal way keeps it inside SSH: <code>${CMD1}</code>.</span></p>`;
const SUDO = `It asks the sudo password of ${NODE} once, so that jobs can never read the secret.`;
const T_TEXT = `${SUDO} Then the terminal shows the QR code and asks the first code. This page turns to On by itself.`;
const P_TEXT = `${SUDO} Then it prints a one-time key, good for 15 minutes and one setup.`;
const T_LIVE = `<b class="b">Started from ${DEV}, 1 min ago.</b> <span class="t2">Scan the QR code in that terminal and type the first code there. This page turns to On by itself.</span>`;
const keyGo = (o = {}) => `<div class="row">${btn("Show the QR code", { tone: "primary", attrs: o.off ? "disabled" : "" })}</div>`;
const scan = () => `<p><b class="b">Scan this with the authenticator app on your phone.</b> <span class="t2">It adds an entry named "mulebox".</span></p>
  <div class="fld wide"><span class="lab">Cannot scan? Type this secret into the app</span>${copy(SECRET, "secret")}</div>`;
const first = (o = {}) => `${code({ value: o.code, err: o.codeErr, hint: "Proves the app has the secret. Then 2FA is on." })}
  <div class="row">${btn("Turn on 2FA", { tone: "primary" })}${btn("Cancel", { tone: "ghost" })}</div>`;
const ONCE = note("timer", "The secret is shown once, and the key is good for 11 more minutes. Leave this page before the first code and a new key is needed.");
const qrForm = (o = {}) => `<form class="pw-form bare" aria-label="Scan and type the first code"><div class="qr-row">${qr()}<div class="qr-side">${scan()}${first(o)}</div></div>${ONCE}</form>`;

/* On: since when, what for, a lost phone. No off button, on purpose. */
const USES = [["lock-keyhole", "Setting the first dashboard password", "Changing or removing it takes the password or a code."], ["laptop", "Pairing a dev machine", "For work away from home, through a relay."],
  ["globe", "Turning away mode on", "And the limits and devices on the Remote access page."], ["zap", "A third boost in a row for one project", "And a change of the order rules sent from a dev machine."]];
const LOST = `<div class="tf-box"><h5>${ic("smartphone")}Lost the phone, or the app's entry?</h5>
  <p>Being at the node is the way back. In a terminal on ${NODE}:</p>${copy(RESET)}
  <p class="sm t2">It forgets the secret; paired dev machines stay paired. This page then says Off, and either way sets up a new one. There is no off button here: an open dashboard is open to anyone on your network, and none of them may turn 2FA off.</p></div>`;
const ON = (o = {}) => `${HEAD}${box("shield-check", "c-passed", "2FA is on.", o.fresh ? `Since a moment ago, set up on this page. The entry "mulebox" in your app gives the codes.` : `Since 24 Dec 2026, 14:02, set up from ${DEV}. The entry "mulebox" in your app gives the codes.`,
    o.back ? btn("Back to Password", { icon: "lock-keyhole", tone: "primary" }) : "")}
  ${o.back ? note("lock-keyhole", `You came from Password: the first password can be set now, with a code.`) : ""}
  <div class="stack s1"><p class="sub">A code is asked for</p><ul class="rows boxed uses">${USES.map(([i, a, b]) => `<li>${ic(i, "s t2")}<p><b class="b">${a}</b><br><span class="sm t2">${b}</span></p></li>`).join("")}</ul>
  <p class="sm t2">Not asked for signing in, or for anything else on this dashboard.</p></div>${o.short ? "" : LOST}`;

/* A: the two ways side by side, both open; the page follows whichever is run. */
const way = (icon, title, body, cls = "", mark = "") => `<section class="way ${cls}"><h5>${ic(icon)}${title}${mark ? `<span class="sm t2">${mark}</span>` : ""}</h5>${body}</section>`;
const A_PANE = {
  off: (o = {}) => `${HEAD}${OFF}<div class="ways">${way("terminal", "All in the terminal", `${run(CMD1)}<p class="sm t2">${T_TEXT}</p><p class="fact-line">${ic("lock-keyhole", "s")}The secret stays inside SSH.</p>`)}
    ${way("qr-code", "QR code on this page", `${run(CMD2)}<p class="sm t2">${P_TEXT}</p>${keyField({ value: o.key })}${keyGo()}<p class="fact-line">${ic("triangle-alert", "s c-warning")}<span>On plain HTTP, as here, a listener on your network could read the secret on its way to this page.</span></p>`)}</div>`,
  term: () => `${HEAD}${OFF}<div class="ways">${way("loader-circle", "Setting up in a terminal", `<p>${T_LIVE}</p><p class="sm t2">Started by mistake? Stop it there with Ctrl-C; nothing is kept.</p>`, "in-use")}
    ${way("qr-code", "QR code on this page", `<p class="sm t2">Not while a setup is under way in a terminal. Stop that one first to use this way.</p>${keyField({ off: true })}${keyGo({ off: true })}`)}</div>`,
  key: () => A_PANE.off({ key: KEY }),
  qr: () => `${HEAD}${OFF}<div class="ways">${way("qr-code", "QR code on this page", qrForm({ code: "418" }), "in-use wide", "Key accepted")}</div>`,
  on: () => ON(),
};

/* B: one numbered path; a choice says where the QR code shows, and the steps follow it. */
let BWAY = "term";
const step = (n, state, title, body = "") => `<li class="${state}" ${state === "now" ? 'aria-current="step"' : ""}><span class="n">${state === "done" ? ic("check", "s") : n}</span><div><p class="title">${title}</p>${body}</div></li>`;
function B_PANE(view) {
  const wayNow = view === "key" || view === "qr" ? "page" : view === "term" ? "term" : BWAY;
  if (view === "on") return ON();
  const choose = `<div class="choose"><span class="b" id="bw">Show the QR code</span><span class="seg" role="radiogroup" aria-labelledby="bw">${[["term", "In the terminal"], ["page", "On this page"]].map(([k, w]) =>
    `<span role="radio" tabindex="0" aria-checked="${k === wayNow}" data-way="${k}" class="${k === wayNow ? "on" : ""}">${w}</span>`).join("")}</span></div>`;
  const s = (i) => ({ off: ["now", "later", "later", "later"], term: ["done", "now", "later"], key: ["done", "now", "later", "later"], qr: ["done", "done", "now", "now"] }[view][i]);
  const steps = wayNow === "term" ? [
    step(1, s(0), "Run this on your dev machine", view === "term" ? "" : `${copy(CMD1)}<p class="sm t2">${SUDO}</p>`),
    step(2, s(1), "Scan the QR code the terminal shows, and type the first code there", view === "term" ? `<p class="fact-line">${ic("loader-circle", "s c-running")}<span>Started from ${DEV}, 1 min ago. Waiting for the first code.</span></p>` : ""),
    step(3, s(2), "This page turns to On by itself")]
    : [step(1, s(0), "Run this on your dev machine", view === "off" ? `${copy(CMD2)}<p class="sm t2">${P_TEXT}</p>` : ""),
      step(2, s(1), "Type the key it printed", view === "qr" ? "" : `${view === "key" ? HTTP : ""}${keyField({ value: view === "key" ? KEY : "" })}${keyGo()}`),
      step(3, s(2), "Scan the QR code with your authenticator app", view === "qr" ? `<div class="qr-row">${qr()}<div class="qr-side">${scan()}</div></div>` : ""),
      step(4, s(3), "Type the first code the app shows", view === "qr" ? `${first({ code: "418" })}${ONCE}` : "")];
  return `${HEAD}${OFF}${choose}<ol class="steps">${steps.join("")}</ol>`;
}

/* C: the page offers what the page does; the terminal way is one line under it. */
const C_TERM = (live) => (live ? `<p class="note-line box">${ic("loader-circle", "s c-running")}<span>${T_LIVE}</span></p>`
  : note("terminal", `<b class="b t1">All in a terminal instead:</b> <code>${CMD1}</code> shows the QR code there and asks the first code. This page turns to On by itself.`));
const C_PANE = {
  off: (o = {}) => `${HEAD}${OFF}<div class="tf-box"><h5>${ic("shield-check")}Turn on 2FA</h5>${run(CMD2)}<p class="sm t2">${P_TEXT}</p>${o.live ? "" : HTTP}${keyField({ value: o.key, off: o.live })}${keyGo({ off: o.live })}</div>${C_TERM(o.live)}`,
  term: () => C_PANE.off({ live: true }),
  key: () => C_PANE.off({ key: KEY }),
  qr: () => `${HEAD}${OFF}<div class="tf-box"><h5>${ic("shield-check")}Turn on 2FA</h5>${qrForm({ code: "418" })}</div>`,
  on: () => ON(),
};

/* The Settings window around a pane, as password.js draws it; 2FA sits under Password. */
const SAYS = { off: "Off", term: "Setting up in a terminal", key: "Off", qr: "Setting up", on: "On since 24 Dec", no: "Not on this node" };
const CATS = (now, tf, pw) => [["list-ordered", "Order", "Quick jobs first"], ["server", "Nodes", "4 slots"], ["hard-drive", "Storage", "20 GB, cleans up on its own"],
  ["archive", "Retiring", "After 30 days"], ["workflow", "GitHub CI", "Smart"], ["feather", "Light jobs", "On, 1 place"], ["layers", "Docker mirrors", "Docker Hub alone"],
  ["bot", "Agents", "Ask me first"], ["lock-keyhole", "Password", pw], ["shield-check", "2FA", tf], ["monitor", "This browser", "Dark, Gauge meters"]].map((c) => [...c, c[1] === now]);
const rail = ({ name, tf, pw, phone }) => `<nav class="rail" aria-label="Settings, by category">${CATS(name, tf, pw).map(([i, n, t, on]) =>
  `<button type="button" class="cat" ${on && !phone ? 'aria-current="true"' : ""}>${ic(i)}<b>${n}</b><span class="tail">${phone ? ic("chevron-right", "s") : ""}</span><small>${t}</small></button>`).join("")}</nav>`;
function win({ phone, list, pane, name = "2FA", tf = "Off", pw = "None, open to your network" }) {
  const top = phone && !list ? `<button type="button" class="back">${ic("arrow-left")}Settings</button><span class="grow"></span>` : `${ic("settings")}<h3 class="grow">Settings</h3>`;
  return `<div class="win ${phone ? "ph" : ""}" role="dialog" aria-label="Settings"><div class="win-h">${top}${ib("x", "Close")}</div>
    <div class="win-b">${phone && !list ? "" : rail({ name, tf, pw, phone })}${list ? "" : `<div class="pane" role="region" aria-label="${name}">${pane}</div>`}</div>
    ${phone && list ? "" : `<div class="win-f"><p class="sm t2">No unsaved changes. ${name === "2FA" ? "2FA" : "The password"} is not part of Save.</p><button type="button" class="btn primary" disabled>Save</button></div>`}</div>`;
}
const W = (panes, view, o = {}) => win({ ...o, tf: SAYS[view], pane: typeof panes === "function" ? panes(view) : panes[view]() });

/* Stills: the key refused, the code refused, a node that cannot, and the Password category. */
const keyBox = (o) => `<div class="tf-box">${keyField(o)}${keyGo({ off: o.off })}</div>`;
const CANNOT = (headText, rest, more) => `${HEAD}${box("shield", "t2", headText, rest)}${more}
  ${note("lock-keyhole", `The dashboard's password can still be set on the node: <code>${PWCMD}</code>.`)}`;
const PW_HEAD = head("Password", `One shared password for everyone who opens the dashboard at <span class="mono">${ADDR}</span>. Optional. It has its own button and applies at once, with no restart; Save below does not touch it.`, "lock-keyhole");
const PW_NONE = (action = "") => box("lock-keyhole-open", "t2", "No password.", `Any device on your network (${RANGE}) can open this dashboard, read job logs and steer jobs.`, action);
const PW_OFF = `${PW_HEAD}${PW_NONE()}<div class="tf-box"><h5>${ic("shield")}The first password takes 2FA, which is off</h5>
  <p>Setting one here asks a code from your authenticator app, so that nobody else on your network can set a password and lock you out. ${NODE} has no 2FA yet.</p>
  <div class="row">${btn("Set up 2FA", { icon: "shield-check", tone: "primary" })}<span class="sm t2">A few minutes, once. You come back here after.</span></div>
  ${run(PWCMD, "Or set the password on the node, with no 2FA")}</div>`;
const PW_READY = `${PW_HEAD}${PW_NONE(btn("Set a password", { icon: "lock-keyhole", tone: "primary" }))}${note("shield-check", `2FA is on since a moment ago, so this page can set the first password. It asks one code.`)}`;
const STILLS = {
  "k-wrong": () => keyBox({ value: "7KQ4-M2XP-9TDV", err: "Wrong key. 4 tries left, then this key ends. Nothing was shown." }),
  "k-expired": () => keyBox({ value: KEY, err: `This key is over: it was made more than 15 minutes ago. Run <code>${CMD2}</code> again for a new one.` }),
  "k-ended": () => keyBox({ off: true, err: `Five wrong keys were typed, so the key made at 14:02 is over and shows nothing. Run <code>${CMD2}</code> again for a new one.` }),
  "k-used": () => keyBox({ value: KEY, err: `This key was used already. A key is for one setup; run <code>${CMD2}</code> again for a new one.` }),
  "q-wrong": () => `<div class="tf-box">${qrForm({ codeErr: "Wrong code. 2FA is still off. Type the code the app shows now." })}</div>`,
  "q-gone": () => lone(`${box("circle-alert", "c-warning", "The QR code was shown once.", "This page was left or reloaded before the first code, and the secret cannot be shown again. 2FA is still off.")}
    ${run(CMD2, "For a new key, on your dev machine run")}<p class="sm t2">If the app already has an entry "mulebox", delete it: it holds a secret that was never turned on.</p>`),
  "on-new": () => `${lone(ON({ fresh: true, back: true, short: true }))}${toast(`<b class='b'>2FA is on.</b> The entry "mulebox" in your app gives the codes.`)}`,
  "on": () => lone(ON()),
  "no-mac": () => lone(CANNOT("Not on this node.", `mac-1 is a Mac. 2FA lives with mulebox's gateway, which runs on Linux nodes only.`, "").replace(`kept on ${NODE}`, "kept on the node")),
  "no-old": () => lone(CANNOT("Not on this node yet.", `${NODE}'s gateway is 1.150.2; setting 2FA up from here needs 1.183.0 or newer.`, run(`mulebox setup ${NODE}`, "To upgrade it, on your dev machine run"))),
  "pw-off": () => lone(PW_OFF), "pw-ready": () => lone(PW_READY),
};

let NOW = "off";
const SCREENS = {
  "a": () => W(A_PANE, NOW), "b": () => W(B_PANE, NOW), "c": () => W(C_PANE, NOW),
  "ph-list": () => W(A_PANE, "off", { phone: true, list: true }), "ph-off": () => W(A_PANE, "off", { phone: true }), "ph-term": () => W(A_PANE, "term", { phone: true }),
  "ph-qr": () => W(A_PANE, "qr", { phone: true }), "ph-on": () => W(A_PANE, "on", { phone: true }),
  "ph-pw": () => win({ phone: true, name: "Password", pane: PW_OFF }),
};

const q = new URLSearchParams(location.search);
if (SAYS[q.get("now")]) NOW = q.get("now");
if (q.get("way")) BWAY = q.get("way");
Mock.start(SCREENS);
document.querySelectorAll("[data-still]").forEach((el) => { el.innerHTML = STILLS[el.dataset.still](); });
const paint = () => {
  document.querySelectorAll(".sw button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.now === NOW)));
  document.querySelectorAll("[data-screen]").forEach((el) => { el.innerHTML = SCREENS[el.dataset.screen](false); });
};
paint();
document.addEventListener("click", (event) => {
  const now = event.target.closest(".sw button"), wayPick = event.target.closest("[data-way]");
  if (now) { NOW = now.dataset.now; paint(); }
  if (wayPick && NOW === "off") { BWAY = wayPick.dataset.way; paint(); }
});
