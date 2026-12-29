/* M36.5 mockup: a permission an agent asked for, answered from a link, and the devices part of
   the Remote access page anew. Uses ../m33/mock.js's kit (ICONS, ic, ib, btn, seg, sw, field,
   tabs, panel, app, Mock); the icons the kit lacks are added here, Lucide's own paths. Nothing is
   wired: the page's two switches pick the state and the place that part 1's screens show. */
Object.assign(ICONS, {
  "route": "<circle cx='6' cy='19' r='3'/><path d='M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15'/><circle cx='18' cy='5' r='3'/>",
  "minus": "<path d='M5 12h14'/>",
  "circle-alert": "<circle cx='12' cy='12' r='10'/><line x1='12' x2='12' y1='8' y2='12'/><line x1='12' x2='12.01' y1='16' y2='16'/>",
  "shield-off": "<path d='m2 2 20 20'/><path d='M5 5a1 1 0 0 0-1 1v7c0 5 3.5 7.5 7.67 8.94a1 1 0 0 0 .67.01c2.35-.82 4.48-1.97 5.9-3.71'/><path d='M9.309 3.652A12.252 12.252 0 0 0 11.24 2.28a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1v7a9.784 9.784 0 0 1-.08 1.264'/>",
});

const Q = new URLSearchParams(location.search);
let NOW = Q.get("now") || "ask", AT = Q.get("at") === "node" ? "node" : "relay", uid = 0;
const NODE = "build-1", DEVICE = "alice-mac", PROJECT = "example-app", HOME = "http://192.168.1.50:8090", LINK = "http://127.0.0.1:8090/#/allow/k7f2";
const QUESTION = `Let ${DEVICE} run compose jobs of ${PROJECT} from away?`;
const note = (tone, icon, head, rest) => `<div class="note-line ${tone}">${ic(icon, `s ${tone === "warn" ? "c-warning" : tone === "ok" ? "c-passed" : ""}`)}<div class="stack s1"><p><b class="b">${head}</b> ${rest}</p></div></div>`;
const cmd = (text) => `<div class="cmd"><code>${text}</code>${ib("copy", "Copy the command")}</div>`;
const code = (err = "") => { const i = `f${++uid}`; return `<div class="fld"><label for="${i}">Code from your authenticator app</label>
  <input id="${i}" class="code num ${err ? "bad" : ""}" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="000000" ${err ? `aria-invalid="true" aria-describedby="${i}e"` : ""}>${
  err ? `<p class="err" id="${i}e" role="alert">${ic("circle-alert", "s")}<span>${err}</span></p>` : ""}</div>`; };

/* ---------- The question: one form, wherever it is asked ---------- */
function ask(st, at, small) {
  const who = `<p class="who">${ic("bot", "s")}<span><b class="b">Claude Code</b> on ${DEVICE} asked ${st === "old" ? "32 min ago" : "2 min ago"}, for the job ${PROJECT} / check.${
    at === "relay" ? " You opened this from away, through the relay." : ""}</span></p>`;
  const head = `${who}<h2 class="ask-q">${QUESTION}</h2>`;
  const form = (go = "Allow") => `${code(st === "wrong" ? "Wrong code. Nothing was allowed. Type the code your app shows now." : "")}<div class="row">${btn(go, { tone: "primary" })}${btn("Not now", { tone: "ghost" })}</div>`;
  if (st === "done") return `<div class="ask ${small ? "small" : ""}">${head}${note("ok", "circle-check", "Allowed.", `${PROJECT} / check started by itself, 4 s ago. There is nothing to tell your agent.`)}
    <div class="row">${btn("Open the job", { tone: "primary" })}${btn("Close", { tone: "ghost" })}</div><p class="foot-line">${at === "relay" ? "The dashboard at home shows a notice of this, with Take back." : `To take it back: Remote access, Devices, ${DEVICE}.`} Taking back asks no code.</p></div>`;
  if (st === "already") return `<div class="ask ${small ? "small" : ""}">${head}${note("ok", "circle-check", "Already allowed.", "Since today, 14:02, by you. There is nothing to do here.")}
    <p>The job that asked has ended meanwhile. Tell your agent to try again.</p><div class="row">${btn("Close")}</div></div>`;
  return `<div class="ask ${small ? "small" : ""}">${head}${st === "old" ? note("warn", "clock", "This ask is old.", "A job waits 10 minutes for the answer; this one gave up 22 minutes ago and was not started. You can still allow it. Then tell your agent to try again.") : ""}
    <p class="t2">A compose job starts the project's own containers on ${NODE}. From away it runs walled, with no way into your home network. It stays allowed until you take it back.</p>
    ${form(st === "old" ? "Allow for next time" : "Allow")}<p class="foot-line">Only this project, which is on ${DEVICE}'s list already, and only this device. Your agent never sees the code.</p></div>`;
}

/* ---------- The devices part ---------- */
const P = [[PROJECT, "5 min ago", 1, 0], ["example-api", "today", 1, 1], ["docs-site", "yesterday", 1, null], ["billing-service", "3 days ago", 1, 1], ["mobile-app", "last week", 1, 0],
  ["data-tools", "3 weeks ago", 0, 0], ["landing-page", "never from away", 0, null], ["infra-scripts", "never from away", 0, 0]];
const DEV = [["laptop", DEVICE, "Away now, through the relay", "5 projects, compose for 2", "Trusted until 14 Mar"], ["laptop", "alice-desk", "At home", "3 projects, no compose", "Trusted until 2 Feb"],
  ["server", "build-2", "Node in another place, connected", "Runs 2 projects", "Trusted until 20 Mar"]];
const TABS = tabs([["Devices", 3], ["Device history", 4], ["Settings"], ["Audit log"], ["Settings history"]], "Devices");
const tools = `<div class="tools">${field("Search 90 projects")}${seg(["All 90", "Allowed 5", "Compose 2", "Not allowed 85"], "All 90")}</div>`;
const none = `<span class="pair t3">No compose file</span>`;
const prow = ([name, used, on, comp]) => `<li class="pr"><b class="b">${name}</b><span class="sm t2 num pr-used">${used}</span>
  <span class="pair"><span class="lab-s">From away</span>${sw(on, `${name} from away`)}</span>${comp === null ? none : `<span class="pair"><span class="lab-s">Compose from away</span>${sw(comp, `${name}, compose from away`)}</span>`}</li>`;
const plist = (skip) => `<ul class="pr-list"><li class="pr head"><span>Project</span><span>Used from away</span><span>From away</span><span>Compose from away</span></li>${P.filter(([name]) => name !== skip).map(prow).join("")}</ul>
  <div class="row"><p class="sm t2 grow">Used lately first, then by name. Off is at once; on asks your code.</p>${btn("Show 82 more", { small: true })}</div>`;
const shell = (body) => `<section class="panel" aria-label="Devices and settings"><div class="panel-h">${TABS}</div><div class="panel-b s3">${body}</div></section>`;
const facts = ([, , where, , trust]) => `<p class="dv-facts"><span>${where}</span><span>${trust}</span><span>Paired 14 Dec at home</span></p>`;

const devA = () => shell(`<div class="dv-cards">${DEV.map((d, i) => `<section class="dv-card"><header class="row tight">${ic(d[0])}<b class="b grow">${d[1]}</b>${btn("Change projects", { small: true })}${dots(d[1])}</header>${facts(d)}
  <div class="chips">${(i ? P.slice(1, i === 1 ? 4 : 3) : P.slice(0, 5)).map(([name, , , comp]) => `<span class="chip">${comp && i < 2 ? ic("layers", "s") : ""}${name}</span>`).join("")}</div></section>`).join("")}</div>
  <p class="sm t2 row tight">${ic("layers", "s")}marks a project whose compose jobs the device may also run from away.</p>`);
const mark2 = (on, word) => `<span class="pair ${on ? "t1" : "t3"}">${ic(on ? "check" : "minus", `s ${on ? "c-passed" : ""}`)}${word}</span>`;
const devB = () => shell(`${tools}<div class="mx-wrap"><table class="mx"><thead><tr><th>Project<small>used lately first</small></th>${DEV.map((d) => `<th>${d[1]}<small>${d[2]}</small></th>`).join("")}</tr></thead><tbody>${
  P.map(([name, , on, comp], r) => `<tr><th>${name}</th>${DEV.map((d, i) => { const here = i === 0 ? on : (r + i) % 3 === 1; return `<td>${mark2(here, "From away")}${comp === null ? "" : mark2(here && (i === 0 ? comp : r === 1), "Compose")}</td>`; }).join("")}</tr>`).join("")}</tbody></table></div>
  <div class="row"><p class="sm t2 grow">A cell is pressed to change it. On asks your code.</p>${btn("Show 82 more", { small: true })}</div>`);
function devC(st) {
  return shell(`<div class="dv"><nav class="dv-list" aria-label="Devices">${DEV.map((d, i) => `<button type="button" class="dv-item" aria-current="${i === 0}">${ic(d[0], "s")}<b class="b">${d[1]}</b><small>${d[2]}</small><small>${d[3]}</small></button>`).join("")}</nav>
    <div class="dv-pane"><header class="row tight">${ic("laptop")}<b class="b grow">${DEVICE}</b>${btn("Revoke", { small: true, icon: "shield-off", tone: "danger" })}${dots(DEVICE)}</header>${facts(DEV[0])}
    ${st ? `<div class="asked">${ask(st, "node", true)}</div>` : ""}${tools}${plist(st ? PROJECT : "")}</div></div>`);
}

/* ---------- From away: what the page leaves out ---------- */
const AWAYMARK = (phone) => `<a href="#" class="mark calm ${phone ? "box" : ""}" aria-expanded="true">${ic("route", "s")}${phone ? "" : "From away"}</a>`;
const LEFTOUT = `<div class="pop still"><div class="pop-h"><h3 class="grow">Opened from away</h3>${ib("x", "Close")}</div><div class="pop-b"><p>This dashboard comes from ${DEVICE} itself, through the relay. It shows ${DEVICE}'s projects and can cancel the jobs it sent.</p>
  <div class="stack s1"><p class="sub-h">Left out here</p><p class="sm">Remote access and its devices, Settings, Storage, Statistics, the password.</p></div>
  <div class="stack s1"><p class="sub-h">Where they are</p><p class="sm">On the dashboard at home, on your own network:</p>${cmd(HOME)}</div>
  <div class="stack s1"><p class="sub-h">Still answered here</p><p class="sm">What an agent asks you, with your code. See Notices.</p></div></div></div>`;
const AWAYPAGE = `<div class="away-page">${ic("house")}<h3 class="b">Remote access opens at home</h3><p class="t2">You opened this dashboard from away, and it leaves the owner's settings out. Devices and what they may do are on the dashboard on your own network:</p>${cmd(`${HOME}/#/remote`)}
  <p class="t2">A question from an agent does not need that page. It has a link of its own, and waits under Notices.</p></div>`;

/* ---------- Part 1's three screens ---------- */
const bellNum = `<a href="#" class="mark">${ic("bell", "s")}1</a>`;
const marks = (at, phone) => `${at === "relay" ? AWAYMARK(phone).replace(' aria-expanded="true"', "") : ""}${bellNum}`;
const DRAW = {
  a: (st, at) => `<div class="ask-page"><header>${LOGO}mulebox<span class="t2 sm">${NODE}</span><a href="#" class="link sm end">Open the dashboard</a></header><main class="ask-card">${ask(st, at)}</main></div>`,
  b: (st, at, phone) => app({ phone, marks: marks(at, phone), top: false, body: `<p class="stub">The Queue page, as it was when the link was opened</p><p class="stub">&nbsp;</p>`,
    over: `<div class="scrim"></div><div class="window slim" role="dialog" aria-label="${QUESTION}"><div class="pop-h"><h3 class="grow">An agent asks</h3>${ib("x", "Close")}</div><div class="pop-b">${ask(st, at)}</div></div>` }),
  c: (st, at, phone) => app({ phone, current: "", marks: marks(at, phone), top: false, body: at === "relay" ? `${panel("Remote access", "globe", "", AWAYPAGE, { strong: true })}<p class="stub">From away this option has no page to land on, so the link would have to open A's page instead.</p>` : devC(st) }),
};

/* ---------- Stills ---------- */
const TERM = `<div class="term">$ mulebox check
error [remote.compose_refused]: ${DEVICE} may not send ${PROJECT}'s compose jobs from away
<i>ask k7f2 waits for the owner, for 10 minutes; the job starts by itself when they allow it</i>
  open: ${LINK}
  or:   mulebox remote allow k7f2        <i>(the owner types the code; never ask them for it)</i>
<i>say both to your user now, in these words:</i> mulebox guide ask</div>`;
const CHAT = `<div class="chat"><p class="who">${ic("bot", "s")}<span><b class="b">Claude Code</b></span></p>
  <p>mulebox did not start the check. <b class="b">${DEVICE} is not yet allowed to run ${PROJECT}'s compose jobs from away</b>, and only you can allow it, with a code from your authenticator app.</p>
  <p>Open this and answer the one question:<br><a href="#">${LINK}</a></p><p>Or in a terminal: <code>mulebox remote allow k7f2</code></p>
  <p>The job waits 10 minutes and starts by itself once you allow it. I never see the code. Meanwhile I go on with the type check, which needs no compose.</p></div>`;
const noticePop = (inside) => `<div class="pop still"><div class="pop-h"><h3 class="grow">Notices</h3>${ib("x", "Close")}</div><div class="pop-b"><p class="sub-h">To answer</p>${inside}
  <p class="sub-h">To know</p><p class="sm t2">${DEVICE} is on mulebox 1.211.5, the node on 1.212.0.</p></div></div>`;
const HIST = [["laptop", DEVICE, "Trusted now, in Devices", ["Revoked 12 Dec by you, paired 2 Nov", "Ended 30 Oct, unused for 30 days, paired 1 Sep"]], ["laptop", "old-desk", "No longer trusted", ["Revoked 3 Oct by you, paired 20 Jun"]]];
const STILLS = {
  "n-in": () => noticePop(`<div class="asked">${ask("ask", "node", true)}</div>`),
  "n-go": () => noticePop(`<div class="row top">${ic("bot", "s up")}<p class="grow"><b class="b">${QUESTION}</b> <span class="sm t2">Claude Code on ${DEVICE}, 2 min ago. Its job waits 8 more minutes.</span></p>${btn("Answer", { small: true })}</div>`),
  "n-took": () => `<div class="pop still"><div class="pop-h"><h3 class="grow">Notices</h3>${ib("x", "Close")}</div><div class="pop-b"><p class="sub-h">To know</p>
    <div class="row top">${ic("route", "s up")}<p class="grow"><b class="b">${DEVICE} may now run compose jobs of ${PROJECT} from away.</b> <span class="sm t2">Allowed from away with your code, today 14:02, asked by Claude Code.</span></p>${btn("Take back", { small: true })}</div>
    <p class="sm t2">Take back is at once and asks no code.</p></div></div>`,
  "t-term": () => TERM, "t-chat": () => CHAT,
  "d-a": devA, "d-b": devB, "d-c": () => devC(),
  "w-pop": () => `<div class="row tight" style="justify-content: flex-end">${AWAYMARK()}${bellNum}</div>${LEFTOUT}`, "w-page": () => panel("Remote access", "globe", "", AWAYPAGE, { strong: true }),
  "h-list": () => `<div class="panel"><div class="panel-b"><ul class="rows hist">${HIST.map(([icon, name, now, old]) => `<li>${ic(icon, "s")}<span class="grow"><b class="b">${name}</b> <span class="sm t2">${now}</span></span>
    <span class="sm t2">${old.length} earlier ${old.length > 1 ? "pairings" : "pairing"}</span>${ib("chevron-down", `Earlier pairings of ${name}`, 'aria-expanded="true"')}<span class="stack s1 sm t2" style="flex-basis: 100%; padding-left: var(--space-5)">${old.map((o) => `<span>${o}</span>`).join("")}</span></li>`).join("")}</ul></div></div>`,
};
const STATES = ["ask", "wrong", "done", "already", "old"];
const SCREENS = { a: (phone) => DRAW.a(NOW, AT, phone), b: (phone) => DRAW.b(NOW, AT, phone), c: (phone) => DRAW.c(NOW, AT, phone),
  "p-notice": () => `<div style="padding-top: var(--space-4)">${STILLS["n-in"]()}</div>`, "p-dev": (phone) => app({ phone, current: "", marks: bellNum, top: false, body: devC() }),
  "p-away": () => `<div style="padding-top: var(--space-4)">${LEFTOUT}</div>` };
for (const o of "abc") for (const st of STATES) for (const at of ["node", "relay"]) SCREENS[`${o}-${st}-${at}`] = (phone) => DRAW[o](st, at, phone);
Mock.start(SCREENS);
document.querySelectorAll("[data-still]").forEach((el) => { el.innerHTML = STILLS[el.dataset.still](); });
const paint = () => {
  document.querySelectorAll(".sw button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.now === NOW || b.dataset.at === AT)));
  document.querySelectorAll("[data-screen]").forEach((el) => { el.innerHTML = SCREENS[el.dataset.screen](false); });
  document.querySelectorAll(".app").forEach((el) => { el.style.minHeight = ""; const low = Math.max(0, ...[...el.querySelectorAll(".window")].map((f) => f.offsetTop + f.offsetHeight)); if (low) el.style.minHeight = `${low + 24}px`; });
};
paint();
document.addEventListener("click", (event) => {
  const b = event.target.closest(".sw button");
  if (!b) return;
  if (b.dataset.now) NOW = b.dataset.now; else AT = b.dataset.at;
  paint();
});
