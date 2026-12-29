/* M36.2 and M36.4 mockup: remote access turned on from the dashboard, always connected, several
   relays. Uses ../m33/mock.js's kit (ICONS, ic, ib, btn, seg, sw, tabs, app, Mock); the icons the
   kit lacks are added here, Lucide's own paths. Nothing is wired: the page's two switches pick
   the state and the number of relays that the three screens show, no more. Example data only. */
Object.assign(ICONS, {
  "cloud": "<path d='M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z'/>",
  "route": "<circle cx='6' cy='19' r='3'/><path d='M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15'/><circle cx='18' cy='5' r='3'/>",
  "route-off": "<circle cx='6' cy='19' r='3'/><path d='M9 19h8.5c.4 0 .9-.1 1.3-.2'/><path d='M5.2 5.2A3.5 3.53 0 0 0 6.5 12H12'/><path d='m2 2 20 20'/><path d='M21 15.3a3.5 3.5 0 0 0-3.3-3.3'/><path d='M15 5h-4.3'/><circle cx='18' cy='5' r='3'/>",
  "infinity": "<path d='M6 16c5 0 7-8 12-8a4 4 0 0 1 0 8c-5 0-7-8-12-8a4 4 0 1 0 0 8'/>",
  "power": "<path d='M12 2v10'/><path d='M18.4 6.6a9 9 0 1 1-12.77.04'/>",
  "minus": "<path d='M5 12h14'/>",
  "circle-alert": "<circle cx='12' cy='12' r='10'/><line x1='12' x2='12' y1='8' y2='12'/><line x1='12' x2='12.01' y1='16' y2='16'/>",
  "life-buoy": "<circle cx='12' cy='12' r='10'/><path d='m4.93 4.93 4.24 4.24'/><path d='m14.83 9.17 4.24-4.24'/><path d='m14.83 14.83 4.24 4.24'/><path d='m9.17 14.83-4.24 4.24'/><circle cx='12' cy='12' r='4'/>",
});

const Q = new URLSearchParams(location.search);
let NOW = Q.get("now") || "off", N = Q.get("n") === "3" ? 3 : 1, uid = 0;
const HOST = "m.example.com", UNTIL = "18:42", NODE = "build-1";
const STATES = ["off", "form", "code", "going", "down", "token", "timed", "always", "lost"];
const OPEN = new Set(["form", "code", "going", "down", "token"]);
const isOn = (s) => s === "timed" || s === "always" || s === "lost";
const RELAYS = [
  { id: "main", host: HOST, who: [["server", NODE], ["laptop", "alice-mac"], ["laptop", "alice-desk"]] },
  { id: "studio", host: "relay.example.org", who: [["server", "build-2"], ["laptop", "sam-dev"]], fixed: "always" },
  { id: "spare", host: "r.example.net", backupFor: "main", fixed: "off" },
];
const NEW = { id: "New relay", host: "r2.example.net", who: [] };
/* With three relays the page's state is main's; studio is always connected, spare is off. A
   refused token is then a fourth row, the relay being added. */
const listOf = (st, n) => (n === 1 ? [[{ ...RELAYS[0], id: HOST, host: "" }, st]]
  : [...RELAYS.map((r) => [r, r.fixed || (st === "token" ? "off" : st)]), ...(st === "token" ? [[NEW, "token"]] : [])]);

/* ---------- What every option says the same ---------- */
const note = (tone, icon, head, rest, extra = "") => `<div class="note-line ${tone}" ${tone === "box" ? "" : 'role="alert"'}>${ic(icon, `s ${tone === "stop" ? "c-danger" : tone === "warn" ? "c-warning" : ""}`)}
  <div class="stack s1"><p><b class="b">${head}</b> ${rest}</p>${extra}</div></div>`;
const cmd = (text) => `<div class="cmd"><code>${text}</code>${ib("copy", "Copy the command")}</div>`;
const ALWAYS = note("box", "infinity", "Always connected.", `The node keeps its line to the relay open, after a restart too, until you turn it off. A dev machine you paired can then reach the node at any time. It tries your home network first and uses the relay only when the node does not answer there. Nobody else gets in, and the relay can read nothing that passes.`);
const DOWN = note("stop", "octagon-alert", `The relay at ${HOST} is off or cannot be reached.`, "Nothing was turned on: the node closed its side again. Start the relay on its own page, or on the VPS:",
  `${cmd("sudo mulebox relay on --for 3h")}<p>Then try again. It asks a new code.</p>`);
const LOST = note("warn", "unplug", "The node lost the relay at 16:05.", `It tries again by itself every 30 s; the last try was 12 s ago. Until it is back, dev machines away cannot reach ${NODE}. Jobs sent at home run as before. It is still on until ${UNTIL}. To check the VPS from a dev machine:`,
  cmd(`mulebox relay check ${HOST}`));
const WRONG = "Wrong code. Nothing was turned on. Type the code your app shows now.";
const REFUSED = "r2.example.net refused this token. The relay was not added and nothing was turned on. On that VPS, <code>sudo mulebox relay home</code> gives a new one.";
const SAY = {
  off: ["route-off", "t2", "Off", "Nothing from outside reaches the node through it."],
  new: ["circle-dashed", "t2", "Not added yet", ""],
  going: ["loader-circle", "c-running spin", "Connecting", ""],
  timed: ["circle-check", "c-passed", `On until ${UNTIL}`, "2h 14m left. Connected since 15:42."],
  always: ["infinity", "c-passed", "Always connected", "Since 12 Dec, 09:10."],
  lost: ["unplug", "c-warning", "Connection lost", `Trying again. Still on until ${UNTIL}.`],
};
const say = (s) => { const [icon, tone, head, more] = SAY[s] || SAY.off; return `<p class="say">${ic(icon, `status ${tone}`)}<span><b class="b">${head}</b>${more ? ` <span class="t2">${more}</span>` : ""}</span></p>`; };
const OFFBTN = `<div class="row">${btn("Turn off", { icon: "power" })}<span class="sm t2">At once, with no code.</span></div>`;

const text = (label, value, o = {}) => { const i = `f${++uid}`; return `<div class="fld"><label for="${i}">${label}</label><span class="field ${o.err ? "bad" : ""}"><input id="${i}" type="${o.secret ? "password" : "text"}" value="${value}" autocomplete="off" ${o.err ? `aria-invalid="true" aria-describedby="${i}e"` : ""}></span>${
  o.err ? `<p class="err" id="${i}e" role="alert">${ic("circle-alert", "s")}<span>${o.err}</span></p>` : o.hint ? `<p class="hint">${o.hint}</p>` : ""}</div>`; };
const code = (err = "") => { const i = `f${++uid}`; return `<div class="fld"><label for="${i}">Code from your authenticator app</label>
  <input id="${i}" class="code num ${err ? "bad" : ""}" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="000000" ${err ? `aria-invalid="true" aria-describedby="${i}e"` : ""}>${
  err ? `<p class="err" id="${i}e" role="alert">${ic("circle-alert", "s")}<span>${err}</span></p>` : `<p class="hint">Six digits. It proves that you are the owner.</p>`}</div>`; };
const addFields = (bad) => `${text("Its address", "r2.example.net", { hint: "The name the relay answers at." })}${
  text("Home token", "mbh_4f1c9a7e2b", { secret: true, err: bad && REFUSED, hint: "Shown once on the VPS when the relay was installed. It stays on the node." })}${text("A name of your own", "travel")}`;
const which = (add, bad) => `<div class="fld wide"><span class="lab" id="w${++uid}">Relay</span><div class="pickr" role="radiogroup" aria-labelledby="w${uid}">
  <span class="ch ${add ? "" : "on"}" role="radio" aria-checked="${!add}" tabindex="0"><span><b class="b mono">${HOST}</b><span class="sm t2">The relay this node already has</span></span></span>
  <span class="ch ${add ? "on" : ""}" role="radio" aria-checked="${Boolean(add)}" tabindex="0"><span><b class="b">Add a relay</b><span class="sm t2">One you installed on another VPS</span></span></span></div></div>${add ? addFields(bad) : ""}`;
const LENGTHS = ["3 hours", "5 hours", "12 hours", "My own time", "Until I turn it off"], TIMES = LENGTHS.slice(0, 4);
const SOFT = ["Never", "After 3 hours", "After 5 hours", "After 12 hours", "My own time"];
const howLong = (words, on, label = "How long") => `<div class="fld wide">${label ? `<span class="lab">${label}</span>` : ""}${seg(words, on)}${
  on === "My own time" ? `<span class="row tight"><input class="code own num" type="text" value="2d" aria-label="Your own time"><span class="hint">Minutes, hours or days, such as 90m, 8h or 2d. At most 7 days.</span></span>` : ""}${
  on === "Until I turn it off" || on === "Never" ? ALWAYS : `<p class="hint">Turns off by itself at ${on.includes("5 hours") ? "20:42" : UNTIL}.</p>`}</div>`;
const steps = (at, fail) => `<ol class="steps" aria-label="Progress">${["Code accepted", `Relay at ${HOST} answers`, "Node connected to the relay", "Checked from end to end"].map((word, i) =>
  `<li class="${i > at ? "t3" : i === at ? "b" : ""}">${ic(i < at ? "circle-check" : i > at ? "circle-dashed" : fail ? "circle-x" : "loader-circle", `s status ${i < at ? "c-passed" : i > at ? "" : fail ? "c-danger" : "c-running spin"}`)}${word}</li>`).join("")}</ol>`;
const GOING = `${steps(2)}<p class="hint">Usually a few seconds. Leaving this page does not stop it.</p>`;
const ends = (go) => `<div class="row">${btn(go, { tone: "primary", icon: "power" })}${btn("Cancel", { tone: "ghost" })}</div>`;
/* The form of A and B. `pick`: the form itself asks which relay; `soft`: B's, where staying on is
   the rule and a time the exception. */
function turnOn(s, { pick, soft } = {}) {
  if (s === "going") return GOING;
  if (s === "down") return `${steps(1, true)}${DOWN}<div class="row">${btn("Try again", { tone: "primary" })}${btn("Cancel", { tone: "ghost" })}</div>`;
  const add = s === "token", length = s === "code" ? "5 hours" : "3 hours";
  return `${pick ? which(add, add) : add ? addFields(true) : ""}${soft ? howLong(SOFT, s === "code" ? "After 5 hours" : "Never", "Turn off by itself") : howLong(LENGTHS, length)}${code(s === "code" ? WRONG : "")}${ends(add ? "Add and turn on" : "Turn on")}`;
}

/* The header's route mark (M27.10, mark 1): words while a way in is open, the icon alone when none is. */
function mark(st, n, phone) {
  const many = n > 1, word = st === "going" ? "Connecting" : st === "lost" ? (many ? "1 of 2 relays unreachable" : "Relay unreachable")
    : st === "timed" ? (many ? "2 relays on" : `Away until ${UNTIL}`) : st === "always" ? (many ? "2 relays on" : "Always connected") : many ? "1 relay on" : "";
  return `<a href="#" class="mark ${st === "lost" ? "warn" : word && st !== "going" ? "calm" : "quiet"} ${phone ? "box" : ""}" title="${word || "Remote access off"}. Open Remote access" aria-label="${word || "Remote access off"}. Open Remote access">${
    ic(st === "lost" ? "unplug" : word ? "route" : "route-off", `s ${st === "lost" ? "c-warning" : ""}`)}${phone ? "" : word}</a>`;
}
const REST = (what) => `<section class="panel" aria-label="Devices and settings"><div class="panel-h">${tabs([["Devices", 3], ["Device history", 4], ["Settings"], ["Audit log"], ["Settings history"]], "Devices")}</div><div class="panel-b"><p class="stub">${what}</p></div></section>`;
const page = (phone, st, n, body, over = "") => app({ phone, current: "", marks: `${mark(st, n, phone)}${ib("bell", "Notices")}`, body: `${body}${REST("Devices (only those trusted now), Device history, Settings, Audit log and Settings history")}`, over });
const uses = (r) => (r.backupFor ? bit("life-buoy", `Backup for ${r.backupFor}`) : r.who.map(([icon, name]) => bit(icon, name)).join(""));
const head = (r, n) => `<header class="row tight">${ic("cloud")}<b class="b">${n > 1 ? r.id : "Relay"}</b><span class="mono t2 grow">${n > 1 ? r.host : r.id}</span>${dots(`relay ${r.id}`)}</header>`;
const ADD = btn("Add a relay", { icon: "plus", small: true });

/* ---------- A: in the picture ---------- */
function aPanel(st, n) {
  const up = isOn(st) && st !== "lost", look = up ? "on" : st === "lost" ? "warn" : "off";
  const dev = (name, icon, tone, word, via) => `<li>${ic("laptop", "s")}<b class="b">${name}</b>${bit(icon, word, tone)}${n > 1 ? `<span class="t3">through ${via}</span>` : ""}</li>`;
  const box = ([r, s]) => `<section class="rbox ${OPEN.has(s) ? "open" : ""}" aria-label="Relay ${r.id}">${head(r, n)}${say(r === NEW ? "new" : s)}${s === "lost" ? LOST : ""}${
    OPEN.has(s) ? `<div class="stack s3">${turnOn(s, { pick: n === 1 })}</div>` : isOn(s) ? OFFBTN : `<div class="row">${btn("Turn on", { tone: r.fixed ? "" : "primary", icon: "power" })}</div>`}${
    n > 1 && !OPEN.has(s) ? `<div class="row tight sm">${uses(r)}</div>` : ""}</section>`;
  return panel("Remote access", "globe", "", `<div class="bd">
    <section class="bd-col" aria-label="Dev machines"><h3>${ic("laptop")}Dev machines</h3><ul>
      ${dev("alice-mac", up ? "check" : st === "lost" ? "triangle-alert" : "minus", up ? "c-passed" : st === "lost" ? "c-warning" : "", up ? "Away, connected" : st === "lost" ? "Away, cut off" : "Away, not let in", "main")}
      ${dev("alice-desk", "house", "", "At home, on your network", "main")}${n > 1 ? dev("sam-dev", "check", "c-passed", "Away, connected", "studio") : ""}</ul></section>
    <div class="bd-ln" data-look="${look}" aria-hidden="true"></div>
    <div class="bd-mid">${listOf(st, n).map(box).join("")}${n > 1 && st !== "token" ? `<div>${ADD}</div>` : ""}</div>
    <div class="bd-ln" data-look="${look}" aria-hidden="true"></div>
    <section class="bd-col" aria-label="At home"><h3>${ic("house")}At home</h3><ul><li>${ic("server", "s")}<b class="b">Coordinator</b><span class="t2">on ${NODE}</span></li>
      ${n > 1 ? `<li>${ic("server", "s")}<b class="b">build-2</b><span class="t2">in another place, through studio</span></li>` : ""}</ul>
      <p class="sm t2 row tight top">${ic("lock", "s up")}<span class="grow">At home everything uses your own network. Nothing of it passes a relay.</span></p></section></div>`, { strong: true });
}
/* ---------- B: a list of relays ---------- */
function bPanel(st, n, only) {
  const row = ([r, s]) => `<li class="rl-row ${OPEN.has(s) || s === "lost" ? "open" : ""}"><div class="rl-top">${ic("cloud")}<div class="rl-id"><b class="b">${r.id}</b>${r.host ? `<span class="mono t2">${r.host}</span>` : ""}</div>
    <div class="rl-st">${say(r === NEW ? "new" : s)}</div><div class="rl-use sm">${uses(r)}</div><span class="rl-end">${sw(isOn(s) || s === "going", `Remote access through ${r.id}`)}${dots(`relay ${r.id}`)}</span></div>${
    OPEN.has(s) ? `<div class="rl-in"><div class="stack s3">${turnOn(s, { soft: true })}</div></div>` : s === "lost" ? `<div class="rl-in">${LOST}</div>` : ""}</li>`;
  const rows = listOf(st, n).filter(([r]) => !only || r.id === only || r === NEW);
  return panel(n > 1 ? "Relays" : "Remote access", "globe", "", `<ul class="rl">${rows.map(row).join("")}</ul>${only ? "" : `<p class="sm t2">The switch turns a relay off at once, with no code. Turning one on asks your code.</p>`}`, { strong: true, head: only || st === "token" ? "" : `<span class="end">${ADD}</span>` });
}
/* ---------- C: steps in a window ---------- */
function wizard(st) {
  if (st === "going") return GOING;
  const at = { form: 1, code: 2 }[st] ?? 0, add = st === "token";
  const parts = [["Relay", HOST, `${st === "down" ? DOWN : ""}${which(add, add)}`], ["How long", `3 hours, until ${UNTIL}`, `${howLong(TIMES, "3 hours", "")}<p class="hint">To keep it on with no end, use Always connected on the page.</p>`], ["Code", "", code(st === "code" ? WRONG : "")]];
  return `<ol class="wz">${parts.map(([title, sum, html], i) => `<li class="${i === at ? "now" : i < at ? "done" : "later"}" ${i === at ? 'aria-current="step"' : ""}><div class="wz-h"><span class="wz-n num">${i < at ? ic("check", "s") : i + 1}</span><b class="b">${title}</b>${
    i < at ? `<span class="t2 grow">${sum}</span><button type="button" class="link sm">Change</button>` : ""}</div>${
    i === at ? `<div class="wz-b stack s3">${html}<div class="row">${btn(i === 2 ? "Turn on" : st === "down" ? "Try again" : "Next", { tone: "primary" })}${i ? btn("Back", { tone: "ghost" }) : ""}</div></div>` : ""}</li>`).join("")}</ol>`;
}
function cPanel(st, n) {
  const card = ([r, s]) => { const shown = OPEN.has(s) ? "off" : s; return `<section class="rcard" aria-label="Relay ${r.id}">${head(r, n)}${say(shown)}${s === "lost" ? LOST : ""}${n > 1 ? `<div class="row tight sm">${uses(r)}</div>` : ""}
    ${shown === "always" ? "" : isOn(shown) ? OFFBTN : `<div class="row">${btn("Turn on for a time", { tone: r.fixed ? "" : "primary", icon: "power" })}</div>`}
    <div class="keep row top">${sw(shown === "always", `Always connected through ${r.id}`)}<p class="grow"><b class="b">Always connected</b> <span class="t2 sm">${shown === "always"
      ? "On. A dev machine you paired can reach the node at any time; at home it uses your own network. Off at once, with no code."
      : "Off. The node connects only when you turn it on here. Switching this on asks your code once."}</span></p></div></section>`; };
  return panel("Remote access", "globe", "", `<div class="cards ${n === 1 ? "one" : ""}">${listOf(st, n).filter(([r]) => r !== NEW).map(card).join("")}</div>${n > 1 ? `<div>${ADD}</div>` : ""}`, { strong: true });
}
const cWindow = (st) => (OPEN.has(st) ? `<div class="scrim"></div><div class="window slim" role="dialog" aria-label="Turn on remote access"><div class="pop-h"><h3 class="grow">Turn on remote access</h3>${ib("x", "Close")}</div><div class="pop-b">${wizard(st)}</div></div>` : "");
const PICTURE = `<p class="stub">The route picture and Active now, as today</p>`;
const DRAW = {
  a: (st, n, phone) => page(phone, st, n, aPanel(st, n)),
  b: (st, n, phone) => page(phone, st, n, `${bPanel(st, n)}${PICTURE}`),
  c: (st, n, phone) => page(phone, st, n, `${cPanel(st, n)}${PICTURE}`, cWindow(st)),
};

/* ---------- Stills: one state each, for parts 2 to 5 ---------- */
const lone = (html) => `<div class="rbox open">${html}</div>`;
const pickOne = (word) => `<button type="button" class="btn small">${word}${ic("chevron-down", "s")}</button>`;
const WHO = [["server", NODE, "node, the coordinator", "main", "spare"], ["server", "build-2", "node in another place", "studio", "None"], ["laptop", "alice-mac", "dev machine", "main", "spare"],
  ["laptop", "alice-desk", "dev machine", "main", "None"], ["laptop", "sam-dev", "dev machine", "studio", "None"]];
const MARKS = [["off", 1, "Off", "The crossed icon alone, quiet, as today. It still opens the page."], ["going", 1, "Connecting", "Grey, with the word, for the few seconds it takes."],
  ["timed", 1, "On for a time", "As today: until when, in ink."], ["always", 1, "Always connected", "Words too. A way in that is open all the time is what this mark is there to say."],
  ["lost", 1, "Connection lost", "The amber box, as today. The fix is on the page and a notice."], ["always", 3, "Several relays, two on", "A count, never three marks. The page says which."],
  ["lost", 3, "Several, one lost", "Amber, and how many, so one lost relay is not read as all of them."]];
const STILLS = {
  "e-code": () => bPanel("code", 1, HOST), "e-down": () => bPanel("down", 1, HOST), "e-token": () => bPanel("token", 3, "none"), "e-lost": () => bPanel("lost", 1, HOST),
  "k-a": () => lone(`${howLong(LENGTHS, "Until I turn it off")}${code()}${ends("Turn on")}`),
  "k-b": () => lone(`${howLong(SOFT, "Never", "Turn off by itself")}${code()}${ends("Turn on")}`),
  "k-c": () => `<div class="rcard">${say("timed")}<div class="keep row top">${sw(true, "Always connected")}<p class="grow"><b class="b">Always connected</b> <span class="t2 sm">Keep ${HOST} connected after ${UNTIL} too, and after a restart?</span></p></div>${ALWAYS}${code()}${ends("Keep it connected")}</div>`,
  "m-menu": () => `<div class="menu still" role="menu">${[["clock", "Change the time"], ["infinity", "Keep always connected"], ["life-buoy", "Use as a backup"], ["laptop", "Who uses it"], ["settings-2", "Rename"], ["trash-2", "Remove this relay"]]
    .map(([icon, word]) => `<button type="button" role="menuitem">${ic(icon, "s")}${word}</button>`).join("")}</div>`,
  "m-who": () => `<div class="panel"><div class="panel-b"><ul class="rows who">${WHO.map(([icon, name, kind, relay, backup]) => `<li>${ic(icon, "s")}<span class="grow"><b class="b">${name}</b> <span class="sm t2">${kind}</span></span>
    <span class="pair">Relay ${pickOne(relay)}</span><span class="pair">Backup ${pickOne(backup)}</span></li>`).join("")}</ul></div></div>`,
  "marks": () => `<ul class="marks">${MARKS.map(([st, n, name, why]) => `<li><span class="bar-bit">${mark(st, n)}${ib("bell", "Notices")}</span><p><b>${name}.</b> ${why}</p></li>`).join("")}</ul>`,
};

const SCREENS = { a: (phone) => DRAW.a(NOW, N, phone), b: (phone) => DRAW.b(NOW, N, phone), c: (phone) => DRAW.c(NOW, N, phone) };
for (const o of "abc") for (const st of STATES) for (const n of [1, 3]) SCREENS[`${o}-${st}-${n}`] = (phone) => DRAW[o](st, n, phone);
Mock.start(SCREENS);
document.querySelectorAll("[data-still]").forEach((el) => { el.innerHTML = STILLS[el.dataset.still](); });
const paint = () => {
  document.querySelectorAll(".sw button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.now === NOW || Number(b.dataset.n) === N)));
  document.querySelectorAll("[data-screen]").forEach((el) => { el.innerHTML = SCREENS[el.dataset.screen](false); });
  document.querySelectorAll(".app").forEach((el) => { el.style.minHeight = ""; const low = Math.max(0, ...[...el.querySelectorAll(".window")].map((f) => f.offsetTop + f.offsetHeight)); if (low) el.style.minHeight = `${low + 24}px`; });
};
paint();
document.addEventListener("click", (event) => {
  const b = event.target.closest(".sw button");
  if (!b) return;
  if (b.dataset.now) NOW = b.dataset.now; else N = Number(b.dataset.n);
  paint();
});
