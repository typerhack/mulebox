/* M35.1 mockup: the dashboard's password, from the dashboard. Uses ../m33/mock.js's kit (ICONS, ic,
   ib, btn, seg, Mock); the icons the kit lacks are added here, Lucide's own paths. Nothing is
   wired: the fields are real inputs, the eye and the "prove it with" choice answer, no more. */
Object.assign(ICONS, {
  "lock-keyhole": "<circle cx='12' cy='16' r='1'/><rect x='3' y='10' width='18' height='12' rx='2'/><path d='M7 10V7a5 5 0 0 1 10 0v3'/>",
  "lock-keyhole-open": "<circle cx='12' cy='16' r='1'/><rect width='18' height='12' x='3' y='10' rx='2'/><path d='M7 10V7a5 5 0 0 1 9.33-2.5'/>",
  "key-round": "<path d='M2.586 17.414A2 2 0 0 0 2 18.828V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.172a2 2 0 0 0 1.414-.586l.814-.814a6.5 6.5 0 1 0-4-4z'/><circle cx='16.5' cy='7.5' r='.5' fill='currentColor'/>",
  "eye": "<path d='M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0'/><circle cx='12' cy='12' r='3'/>",
  "eye-off": "<path d='M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49'/><path d='M14.084 14.158a3 3 0 0 1-4.242-4.242'/><path d='M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143'/><path d='m2 2 20 20'/>",
  "shield-check": "<path d='M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z'/><path d='m9 12 2 2 4-4'/>",
  "log-out": "<path d='m16 17 5-5-5-5'/><path d='M21 12H9'/><path d='M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4'/>",
  "circle-alert": "<circle cx='12' cy='12' r='10'/><line x1='12' x2='12' y1='8' y2='12'/><line x1='12' x2='12.01' y1='16' y2='16'/>",
  "terminal": "<path d='M12 19h8'/><path d='m4 17 6-6-6-6'/>",
  "settings": "<path d='M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915'/><circle cx='12' cy='12' r='3'/>",
  "archive": "<rect width='20' height='5' x='2' y='3' rx='1'/><path d='M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8'/><path d='M10 12h4'/>",
  "monitor": "<rect width='20' height='14' x='2' y='3' rx='2'/><line x1='8' x2='16' y1='21' y2='21'/><line x1='12' x2='12' y1='17' y2='21'/>",
  "feather": "<path d='M14.086 18.412A2 2 0 0112.67 19H5v-7.672a2 2 0 01.586-1.414L11.75 3.75a6 6 0 118.49 8.49z'/><path d='M16 8 2 22'/><path d='M17.488 15H9'/>",
});

const ADDR = "http://192.168.1.50:8090", RANGE = "192.168.1.0/24", CMD = "mulebox dashboard password";
let uid = 0;
const nid = () => `f${++uid}`;
const says = (i, o) => (o.err ? `<p class="err" id="${i}d" role="alert">${ic("circle-alert", "s")}<span>${o.err}</span></p>` : o.hint ? `<p class="hint" id="${i}d">${o.hint}</p>` : "");
const told = (i, o) => `${o.err ? 'aria-invalid="true"' : ""} ${o.err || o.hint ? `aria-describedby="${i}d"` : ""} ${o.off ? "disabled" : ""}`;

/* A password field: a real label, the right autocomplete, an eye that shows what was typed. */
function pw(label, o = {}) {
  const i = nid();
  return `<div class="fld" ${o.part ? `data-part="${o.part}"` : ""} ${o.hidden ? "hidden" : ""}><label for="${i}">${label}</label>
    <span class="field ${o.err ? "bad" : ""}"><input id="${i}" type="${o.shown ? "text" : "password"}" autocomplete="${o.ac || "new-password"}" value="${o.value || ""}" ${told(i, o)}>
    <button type="button" class="ib eye" aria-label="Show what is typed" aria-pressed="${Boolean(o.shown)}" ${o.off ? "disabled" : ""}>${ic(o.shown ? "eye-off" : "eye", "s")}</button></span>${says(i, o)}</div>`;
}
/* The six-digit code, as web/src/features/remote/CodeField.tsx takes it. */
function code(o = {}) {
  const i = nid();
  return `<div class="fld" ${o.part ? `data-part="${o.part}"` : ""} ${o.hidden ? "hidden" : ""}><label for="${i}">${o.label || "Code from your authenticator app"}</label>
    <input id="${i}" class="code num ${o.err ? "bad" : ""}" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="000000" value="${o.value || ""}" ${told(i, o)}>${says(i, o)}</div>`;
}
/* Changing or removing takes the current password or the code: one choice, one field. */
const prove = (by = "password", o = {}) => `<div class="fld prove"><span class="lab" id="pv${uid + 1}">Prove it is you with</span>
  <span class="seg" role="radiogroup" aria-labelledby="pv${uid + 1}">${[["password", "The current password"], ["code", "A code from your app"]].map(([k, w]) =>
    `<span role="radio" tabindex="0" aria-checked="${k === by}" data-by="${k}" class="${k === by ? "on" : ""}">${w}</span>`).join("")}</span></div>
  ${pw("Current password", { ac: "current-password", part: "password", hidden: by !== "password", value: o.value, err: by === "password" && o.err, off: o.off })}
  ${code({ part: "code", hidden: by !== "code", err: by === "code" && o.err, off: o.off })}`;

const box = (icon, tone, head, rest, action = "") => `<div class="pw-state">${ic(icon, tone)}<p><b class="b">${head}</b> <span class="t2">${rest}</span></p>${action}</div>`;
const NONE = (action = "") => box("lock-keyhole-open", "t2", "No password.", `Any device on your network (${RANGE}) can open this dashboard, read job logs and steer jobs.`, action);
const SET = box("lock-keyhole", "c-passed", "Password is on.", "A sign-in lasts 24 hours. 3 browsers are signed in, this one included.");
const HTTP = `<p class="note-line warn">${ic("triangle-alert", "s c-warning")}<span><b class="b">This dashboard is on plain HTTP.</b> Anyone listening on your network can read what a browser sends, the password too. Pick one you use nowhere else. HTTPS is turned on on the node: <code>lan_tls</code> in node.toml.</span></p>`;
const TUNNEL = `<p class="note-line t2">${ic("terminal", "s")}<span>The SSH tunnel (127.0.0.1) never asks for a password, set or not.</span></p>`;
const head = (title, text, icon = "lock-keyhole") => `<header><h4>${ic(icon)}${title}</h4><p>${text}</p></header>`;
const HEAD = head("Password", `One shared password for everyone who opens the dashboard at <span class="mono">${ADDR}</span>. Optional. It has its own button and applies at once, with no restart; Save below does not touch it.`);
const copy = (text) => `<div class="cmd"><code>${text}</code>${ib("copy", "Copy the command")}</div>`;
const ends = (go, tone = "primary", stay = "Cancel", off = false) => `<div class="row">${btn(go, { tone, attrs: off ? "disabled" : "" })}${btn(stay, { tone: "ghost" })}</div>`;
const AGENT = `<p class="note-line box">${ic("bot", "s")}<span><b class="b">Opened by Claude Code</b> <span class="t2">from alice-laptop, 2 min ago: "the dashboard is open to the whole office network". You type the password here. The agent never sees it; it is only told whether one was set.</span></span></p>`;
const wait = (s) => `<p class="note-line stop" role="alert">${ic("octagon-alert", "s c-danger")}<span><b class="b">Too many wrong tries. Try again in <span class="num">${s}</span>.</b> The wait grows with each wrong try, up to 15 minutes. <code>${CMD}</code> on the node sets a new one with no wait.</span></p>`;

/* The three forms and the one confirmation. `o`: what is typed, what was refused, who opened it. */
const FORM = {
  set: (o = {}) => `<form class="pw-form ${o.bare ? "bare" : ""}" aria-label="Set a password">${o.agent ? AGENT : ""}${o.bare ? "" : `<h5>Set a password</h5>`}
    ${pw("New password", { value: o.pw, err: o.pwErr, shown: o.shown, hint: "At least 10 characters. There are no user names: everyone you let in types this one." })}
    ${pw("New password, again", { value: o.again, err: o.againErr })}
    ${code({ value: o.code, err: o.codeErr, off: o.wait, hint: "Six digits. It proves you are the owner, so nobody else on your network can set a password and lock you out." })}
    ${o.wait ? wait(o.wait) : ""}${o.bare ? "" : `${ends("Set password", "primary", "Cancel", o.wait)}
    <p class="sm t2">This browser stays signed in. Every other device is asked for the password on its next click.</p>`}</form>`,
  change: (o = {}) => `<form class="pw-form" aria-label="Change the password"><h5>Change the password</h5>
    ${prove(o.by, { value: o.cur, err: o.proveErr, off: o.wait })}
    ${pw("New password", { value: o.pw, hint: "At least 10 characters." })}${pw("New password, again", { value: o.again })}
    ${o.wait ? wait(o.wait) : ""}${ends("Change password", "primary", "Cancel", o.wait)}
    <p class="sm t2">This browser stays signed in. The 2 other browsers are signed out and need the new password.</p></form>`,
  remove: (o = {}) => `<form class="pw-form danger" aria-label="Remove the password"><h5>${ic("triangle-alert", "c-danger")}Remove the password?</h5>
    <p>After this, any device on your network (${RANGE}) opens the dashboard with no sign-in. It can read every job's log and cancel, pause, boost or reorder jobs.</p>
    ${prove(o.by, { value: o.cur })}${ends("Remove password", "danger-fill", "Keep the password")}
    <p class="sm t2">Applies at once. The SSH tunnel works as before.</p></form>`,
  out: () => `<div class="pw-form" role="group" aria-label="Sign out everywhere"><h5>Sign out the 2 other browsers?</h5>
    <p>Each of them is asked for the password on its next click. This browser stays signed in, and the password stays the same. To keep someone out who knows it, change the password instead.</p>
    ${ends("Sign out 2 browsers", "", "Cancel")}</div>`,
};
const ACTS = (open, form = "") => `<ul class="rows boxed acts">${[
  ["change", "Change the password", "Takes the current password or a code. Signs out every other browser.", "Change", "key-round", ""],
  ["out", "Sign out everywhere", "Ends the 2 other sign-ins. This browser stays signed in.", "Sign out everywhere", "log-out", ""],
  ["remove", "Remove the password", "Opens the dashboard again to every device on your network.", "Remove", "lock-keyhole-open", "danger"],
].map(([k, name, text, word, icon, tone]) => `<li><p><b class="b">${name}</b><br><span class="sm t2">${text}</span></p>${btn(word, { icon, tone, attrs: `aria-expanded="${k === open}"` })}</li>${k === open ? `<li class="in">${form}</li>` : ""}`).join("")}</ul>`;

/* The pane of the pick (A): every state by name. */
const PANE = {
  none: () => `${HEAD}${NONE(btn("Set a password", { icon: "lock-keyhole", tone: "primary" }))}${HTTP}${TUNNEL}`,
  setting: (o) => `${HEAD}${NONE()}${FORM.set(o || { pw: "plum-ferry-42-tide", again: "plum-ferry-42-tide", code: "418" })}${HTTP}`,
  set: () => `${HEAD}${SET}${ACTS()}${HTTP}${TUNNEL}`,
  changing: () => `${HEAD}${SET}${ACTS("change", FORM.change({ by: "password", cur: "plum-ferry-42-tide", pw: "nine-quiet-harbours" }))}`,
  removing: () => `${HEAD}${SET}${ACTS("remove", FORM.remove({ by: "password" }))}${HTTP}`,
  no2fa: () => `${HEAD}${NONE()}<div class="pw-form"><h5>${ic("shield-check")}This page cannot set the first password</h5>
    <p>Setting one takes a code from your authenticator app, and this node has none set up. Without that check, anyone on your network could set a password here and lock you out.</p>
    <div class="fld"><span class="lab">On the node, run</span>${copy(CMD)}</div>
    <p class="sm t2">It asks twice and applies at once. A code comes with remote access: <code>mulebox remote setup</code>.</p></div>${HTTP}`,
  local: () => `${head("Password", "One shared password for everyone who opens the dashboard on your network. Optional.")}${box("terminal", "t2", "Not needed here.", "This dashboard is reached only through the SSH tunnel, which lets in whoever holds your SSH key. A password would guard nothing.")}
    <p class="note-line t2">${ic("globe", "s")}<span>It matters once the dashboard is served to your network (<code>mode = "lan"</code> in node.toml): docs/install.md, Dashboard on the LAN.</span></p>`,
};

/* The Settings window around a pane. */
const CATS = (name, icon, text) => [["list-ordered", "Order", "Quick jobs first"], ["server", "Nodes", "4 slots"], ["hard-drive", "Storage", "20 GB, cleans up on its own"],
  ["archive", "Retiring", "After 30 days"], ["workflow", "GitHub CI", "Smart"], ["feather", "Light jobs", "On, 1 place"], ["layers", "Docker mirrors", "Docker Hub alone"],
  ["bot", "Agents", "Ask me first"], [icon, name, text, true], ["monitor", "This browser", "Dark, Gauge meters"]];
const rail = ({ name = "Password", icon = "lock-keyhole", text, dot, phone }) => `<nav class="rail" aria-label="Settings, by category">${CATS(name, icon, text).map(([i, n, t, on]) =>
  `<button type="button" class="cat" ${on && !phone ? 'aria-current="true"' : ""}>${ic(i)}<b>${n}</b><span class="tail">${on && dot ? `<span class="dot" role="img" aria-label="unsaved changes"></span>` : ""}${
    phone ? ic("chevron-right", "s") : ""}</span><small>${t}</small></button>`).join("")}</nav>`;
const QUIET = `<p class="sm t2">No unsaved changes. The password is not part of Save.</p><button type="button" class="btn primary" disabled>Save</button>`;
function win({ phone, list, pane, foot = QUIET, over = "", ...r }) {
  const top = phone && !list ? `<button type="button" class="back">${ic("arrow-left")}Settings</button><span class="grow"></span>` : `${ic("settings")}<h3 class="grow">Settings</h3>`;
  return `<div class="win ${phone ? "ph" : ""}" role="dialog" aria-label="Settings"><div class="win-h">${top}${ib("x", "Close")}</div>
    <div class="win-b">${phone && !list ? "" : rail({ ...r, phone })}${list ? "" : `<div class="pane" role="region" aria-label="${r.name || "Password"}">${pane}</div>`}</div>
    ${phone && list ? "" : `<div class="win-f">${foot}</div>`}${over}</div>`;
}
const SAYS = { none: "None, open to your network", setting: "None, open to your network", set: "On, 3 browsers signed in", local: "Not needed, tunnel only" };
const A = (view, o = {}) => win({ ...o, text: SAYS[view] || SAYS[view === "no2fa" ? "none" : "set"], pane: PANE[view](o.form) });

/* B: the pane is the state and the acts; a step is a small window of its own. */
const B = (view) => win({ text: SAYS[view],
  pane: `${head("Password", `One shared password for everyone who opens the dashboard at <span class="mono">${ADDR}</span>. Optional. Each step opens on its own and applies at once.`)}${
    view === "set" ? `${SET}${ACTS()}` : NONE(btn("Set a password", { icon: "lock-keyhole", tone: "primary", attrs: `aria-expanded="${view === "setting"}"` }))}${HTTP}${TUNNEL}`,
  over: view !== "setting" ? "" : `<div class="scrim"></div><div class="mini" role="dialog" aria-label="Set a password"><div class="pop-h">${ic("lock-keyhole")}<h3 class="grow">Set a password</h3>${ib("x", "Close")}</div>
    ${FORM.set({ bare: true, pw: "plum-ferry-42-tide", again: "plum-ferry-42-tide", code: "418" })}
    <div class="pop-f"><span class="sm t2 grow">This browser stays signed in.</span>${btn("Cancel", { tone: "ghost" })}${btn("Set password", { tone: "primary" })}</div></div>` });

/* C: a category for every way in; the password is one of its settings and waits for Save. */
function C(view) {
  const on = view !== "none", typing = view === "setting", i = nid();
  const way = (icon, name, text, mark) => `<li>${ic(icon, "s t2")}<p class="grow"><b class="b">${name}</b><br><span class="sm t2">${text}</span></p><span class="sm">${mark}</span></li>`;
  return win({ name: "Access", icon: "key-round", dot: typing, text: on && !typing ? "Password, plain HTTP" : "No password, plain HTTP",
    pane: `${head("Access", "Who can open this dashboard, and what they are asked. For this node; a change here waits for Save, which asks your code.", "key-round")}
      <ul class="rows boxed acts">${way("globe", "On your network", `<span class="mono">${ADDR}</span>, for devices in ${RANGE}`, "Plain HTTP")}${way("terminal", "SSH tunnel", "127.0.0.1, for whoever holds your SSH key", "Never asks")}
      <li><p class="grow"><b class="b" id="${i}">Ask for a password</b>${typing ? ` <span class="unsaved">Unsaved</span>` : ""}<br><span class="sm t2">${on ? "On your network only. One password for everyone; a sign-in lasts 24 hours." : "Off: any device on your network opens the dashboard, reads job logs and steers jobs."}</span></p>
        <span role="switch" tabindex="0" aria-checked="${on}" aria-labelledby="${i}" class="switch ${on ? "on" : ""}"></span></li></ul>
      ${typing ? `<div class="pw-form bare">${pw("New password", { value: "plum-ferry-42-tide", hint: "At least 10 characters." })}${pw("New password, again", { value: "plum-ferry-42-tide" })}</div>`
        : on ? `<div class="row">${btn("Change the password", { icon: "key-round" })}${btn("Sign out everywhere", { icon: "log-out" })}<span class="sm t2">3 browsers are signed in.</span></div>` : ""}${HTTP}`,
    foot: typing ? `<p class="sm"><b class="b">Unsaved changes</b> <span class="t2">in Access: a password is set</span></p>${code({ label: "Code", value: "418" }).replace('class="fld"', 'class="foot-code"')}
      ${btn("Discard", { tone: "ghost" })}${btn("Save", { tone: "primary" })}` : `<p class="sm t2">No unsaved changes.</p><button type="button" class="btn primary" disabled>Save</button>` });
}

/* Part 4 and 5: an agent's ask, and the sign-in page. */
const lone = (html) => `<div class="pane lone">${html}</div>`;
const toast = (text) => `<div class="toast still" role="status">${ic("circle-check", "s c-passed")}<p>${text}</p>${ib("x", "Close")}</div>`;
const NOTICE = `<div class="pop still wide"><div class="pop-h">${ic("bell")}<h3 class="grow">Notices</h3>${ib("x", "Close")}</div><div class="pop-b"><h4 class="sub-h">To answer</h4>
  <div class="notice">${ic("bot", "status")}<div><p><strong class="b">Claude Code asks you to set a dashboard password.</strong> <span class="t2">"The dashboard is open to the whole office network."</span></p>
  <p class="sm t2">Asked from alice-laptop, 2 min ago. You type it yourself; the agent never sees it.</p>
  <div class="row tight up">${btn("Set a password", { icon: "lock-keyhole", small: true })}${btn("Not now", { tone: "ghost", small: true })}</div></div></div></div></div>`;
const TERM = `<div class="term"><i>$</i> mulebox dashboard password --ask "the dashboard is open to the whole office network"
<i>asked: the owner sees it under Notices on the dashboard</i>
<i>or give them this link:</i> ${ADDR}/#/settings/password
<i>waiting for the owner (Ctrl-C leaves the ask standing)</i>
password: set by the owner on the dashboard</div>`;
const forgot = (open) => `<details class="forgot" ${open ? "open" : ""}><summary>Forgot the password?</summary>
  <p>It cannot be read or sent from here. On the machine that runs mulebox, set a new one:</p><code>${CMD}</code></details>`;
function login({ error, open } = {}) {
  const i = nid();
  return `<div class="login-shot"><main class="login"><h1>mulebox</h1><p class="lead">Sign in to see the nodes.</p>
    ${error ? `<p class="login-error" role="alert">${ic("octagon-alert")}<span>${error}</span></p>` : ""}
    <form onsubmit="return false"><label for="${i}">Password</label><input id="${i}" type="password" autocomplete="current-password" required><button type="submit">Sign in</button></form>${forgot(open)}</main></div>`;
}

let NOW = "setting";
const SCREENS = {
  "a": () => A(NOW), "b": () => B(NOW), "c": () => C(NOW),
  "ph-list": () => A("set", { phone: true, list: true }), "ph-none": () => A("none", { phone: true }), "ph-setting": () => A("setting", { phone: true }),
  "ph-set": () => A("set", { phone: true }), "ph-removing": () => A("removing", { phone: true }), "ph-agent": () => A("setting", { phone: true, form: { agent: true } }),
  "ph-login": () => login({ error: "Wrong password.", open: true }),
};
const STILLS = {
  "f-set": () => (FORM.set({ pw: "plum-ferry-42-tide", again: "plum-ferry-42-tide", code: "418203", shown: true })),
  "f-change": () => (FORM.change({ by: "code", pw: "nine-quiet-harbours", again: "nine-quiet-harbours" })),
  "f-remove": () => (FORM.remove({ by: "password", cur: "plum-ferry-42-tide" })),
  "f-out": () => (FORM.out()),
  "s-no2fa": () => lone(PANE.no2fa()), "s-local": () => lone(PANE.local()),
  "s-code": () => (FORM.set({ pw: "plum-ferry-42-tide", again: "plum-ferry-42-tide", codeErr: "Wrong code. No password was set. Type the code your app shows now." })),
  "s-fields": () => (FORM.set({ pw: "plum-42", pwErr: "Too short: 7 characters, at least 10 are needed.", again: "plum-43", againErr: "Not the same as the one above.", code: "418203" })),
  "s-wait": () => (FORM.change({ by: "password", proveErr: "Wrong password. Nothing was changed.", wait: "30 s", pw: "nine-quiet-harbours", again: "nine-quiet-harbours" })),
  "s-saved": () => `${lone(`${SET}${ACTS()}`)}<div class="stack up">${toast("<b class='b'>Password set.</b> This browser stays signed in; every other device is asked for it.")}${
    toast("<b class='b'>Password changed.</b> 2 other browsers were signed out.")}${toast("<b class='b'>Signed out 2 browsers.</b> This one stays signed in.")}${
    toast("<b class='b'>Password removed.</b> The dashboard is open to your network again.")}</div>`,
  "g-notice": () => NOTICE, "g-form": () => (FORM.set({ agent: true })), "g-term": () => TERM,
  "l-closed": () => login(), "l-open": () => login({ open: true }), "l-wrong": () => login({ error: "Wrong password." }), "l-wait": () => login({ error: "Too many attempts. Try again in 30&nbsp;s.", open: true }),
};

Mock.start(SCREENS);
document.querySelectorAll("[data-still]").forEach((el) => { el.innerHTML = STILLS[el.dataset.still](); });
const paint = () => {
  document.querySelectorAll(".sw button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.now === NOW)));
  document.querySelectorAll("[data-screen]").forEach((el) => { el.innerHTML = SCREENS[el.dataset.screen](false); });
};
paint();
document.addEventListener("click", (event) => {
  const now = event.target.closest(".sw button"), eye = event.target.closest(".eye"), by = event.target.closest("[data-by]");
  if (now) { NOW = now.dataset.now; paint(); }
  if (eye) {
    const input = eye.parentElement.querySelector("input"), show = input.type === "password";
    input.type = show ? "text" : "password";
    eye.setAttribute("aria-pressed", String(show));
    eye.innerHTML = ic(show ? "eye-off" : "eye", "s");
  }
  if (by) {
    const form = by.closest(".pw-form");
    form.querySelectorAll("[data-by]").forEach((r) => { r.classList.toggle("on", r === by); r.setAttribute("aria-checked", String(r === by)); });
    form.querySelectorAll("[data-part]").forEach((f) => { f.hidden = f.dataset.part !== by.dataset.by; });
  }
});
