/* M33 mockups: what the four pages share. Icons are Lucide's own paths (outline). Each page
   calls Mock.start(screens): a screen is a function of `phone` that gives the dashboard's HTML.
   Opened plainly, the page fills every [data-screen] and loads an iframe for every
   [data-phone]; opened with ?s=<screen> it is that one screen at the frame's own width. */
const ICONS = {
  "loader-circle": "<path d='M21 12a9 9 0 1 1-6.219-8.56'/>",
  "chevron-up": "<path d='m18 15-6-6-6 6'/>",
  "chevron-down": "<path d='m6 9 6 6 6-6'/>",
  "chevron-right": "<path d='m9 18 6-6-6-6'/>",
  "check": "<path d='M20 6 9 17l-5-5'/>",
  "rotate-cw": "<path d='M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8'/><path d='M21 3v5h-5'/>",
  "clock": "<circle cx='12' cy='12' r='10'/><path d='M12 6v6l4 2'/>",
  "circle-check": "<circle cx='12' cy='12' r='10'/><path d='m16 9-5.5 5.5L8 12'/>",
  "circle-x": "<circle cx='12' cy='12' r='10'/><path d='m15 9-6 6'/><path d='m9 9 6 6'/>",
  "pause": "<rect x='14' y='3' width='5' height='18' rx='1'/><rect x='5' y='3' width='5' height='18' rx='1'/>",
  "user": "<path d='M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2'/><circle cx='12' cy='7' r='4'/>",
  "laptop": "<path d='M18 5a2 2 0 0 1 2 2v8.526a2 2 0 0 0 .212.897l1.068 2.127a1 1 0 0 1-.9 1.45H3.62a1 1 0 0 1-.9-1.45l1.068-2.127A2 2 0 0 0 4 15.526V7a2 2 0 0 1 2-2z'/><path d='M20.054 15.987H3.946'/>",
  "folder": "<path d='M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z'/>",
  "timer": "<line x1='10' x2='14' y1='2' y2='2'/><line x1='12' x2='15' y1='14' y2='11'/><circle cx='12' cy='14' r='8'/>",
  "git-branch": "<path d='M15 6a9 9 0 0 0-9 9V3'/><circle cx='18' cy='6' r='3'/><circle cx='6' cy='18' r='3'/>",
  "ellipsis": "<circle cx='12' cy='12' r='1'/><circle cx='19' cy='12' r='1'/><circle cx='5' cy='12' r='1'/>",
  "x": "<path d='M18 6 6 18'/><path d='m6 6 12 12'/>",
  "undo-2": "<path d='M9 14 4 9l5-5'/><path d='M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11'/>",
  "octagon-alert": "<path d='M12 16h.01'/><path d='M12 8v4'/><path d='M15.312 2a2 2 0 0 1 1.414.586l4.688 4.688A2 2 0 0 1 22 8.688v6.624a2 2 0 0 1-.586 1.414l-4.688 4.688a2 2 0 0 1-1.414.586H8.688a2 2 0 0 1-1.414-.586l-4.688-4.688A2 2 0 0 1 2 15.312V8.688a2 2 0 0 1 .586-1.414l4.688-4.688A2 2 0 0 1 8.688 2z'/>",
  "triangle-alert": "<path d='m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3'/><path d='M12 9v4'/><path d='M12 17h.01'/>",
  "radio": "<path d='M16.247 7.761a6 6 0 0 1 0 8.478'/><path d='M19.075 4.933a10 10 0 0 1 0 14.134'/><path d='M4.925 19.067a10 10 0 0 1 0-14.134'/><path d='M7.753 16.239a6 6 0 0 1 0-8.478'/><circle cx='12' cy='12' r='2'/>",
  "list": "<path d='M3 5h.01'/><path d='M3 12h.01'/><path d='M3 19h.01'/><path d='M8 5h13'/><path d='M8 12h13'/><path d='M8 19h13'/>",
  "server": "<rect width='20' height='8' x='2' y='2' rx='2' ry='2'/><rect width='20' height='8' x='2' y='14' rx='2' ry='2'/><line x1='6' x2='6.01' y1='6' y2='6'/><line x1='6' x2='6.01' y1='18' y2='18'/>",
  "hard-drive": "<path d='M10 16h.01'/><path d='M2.212 11.577a2 2 0 0 0-.212.896V18a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-5.527a2 2 0 0 0-.212-.896L18.55 5.11A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z'/><path d='M21.946 12.013H2.054'/><path d='M6 16h.01'/>",
  "history": "<path d='M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8'/><path d='M3 3v5h5'/><path d='M12 7v5l4 2'/>",
  "chart-column": "<path d='M3 3v16a2 2 0 0 0 2 2h16'/><path d='M18 17V9'/><path d='M13 17V5'/><path d='M8 17v-3'/>",
  "cpu": "<path d='M12 20v2'/><path d='M12 2v2'/><path d='M17 20v2'/><path d='M17 2v2'/><path d='M2 12h2'/><path d='M2 17h2'/><path d='M2 7h2'/><path d='M20 12h2'/><path d='M20 17h2'/><path d='M20 7h2'/><path d='M7 20v2'/><path d='M7 2v2'/><rect x='4' y='4' width='16' height='16' rx='2'/><rect x='8' y='8' width='8' height='8' rx='1'/>",
  "chevrons-up": "<path d='m17 11-5-5-5 5'/><path d='m17 18-5-5-5 5'/>",
  "chevrons-down": "<path d='m7 6 5 5 5-5'/><path d='m7 13 5 5 5-5'/>",
  "sun": "<circle cx='12' cy='12' r='4'/><path d='M12 2v2'/><path d='M12 20v2'/><path d='m4.93 4.93 1.41 1.41'/><path d='m17.66 17.66 1.41 1.41'/><path d='M2 12h2'/><path d='M20 12h2'/><path d='m6.34 17.66-1.41 1.41'/><path d='m19.07 4.93-1.41 1.41'/>",
  "moon": "<path d='M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401'/>",
  "list-ordered": "<path d='M11 5h10'/><path d='M11 12h10'/><path d='M11 19h10'/><path d='M4 4h1v5'/><path d='M4 9h2'/><path d='M6.5 20H3.4c0-1 2.6-1.925 2.6-3.5a1.5 1.5 0 0 0-2.6-1.02'/>",
  "house": "<path d='M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8'/><path d='M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'/>",
  "circle-dashed": "<path d='M10.1 2.182a10 10 0 0 1 3.8 0'/><path d='M13.9 21.818a10 10 0 0 1-3.8 0'/><path d='M17.609 3.721a10 10 0 0 1 2.69 2.7'/><path d='M2.182 13.9a10 10 0 0 1 0-3.8'/><path d='M20.279 17.609a10 10 0 0 1-2.7 2.69'/><path d='M21.818 10.1a10 10 0 0 1 0 3.8'/><path d='M3.721 6.391a10 10 0 0 1 2.7-2.69'/><path d='M6.391 20.279a10 10 0 0 1-2.69-2.7'/>",
  "bell": "<path d='M10.268 21a2 2 0 0 0 3.464 0'/><path d='M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326'/>",
  "flag": "<path d='M4 22V4a1 1 0 0 1 .4-.8A6 6 0 0 1 8 2c3 0 5 2 7.333 2q2 0 3.067-.8A1 1 0 0 1 20 4v10a1 1 0 0 1-.4.8A6 6 0 0 1 16 16c-3 0-5-2-8-2a6 6 0 0 0-4 1.528'/>",
  "hand": "<path d='M18 11V6a2 2 0 0 0-2-2a2 2 0 0 0-2 2'/><path d='M14 10V4a2 2 0 0 0-2-2a2 2 0 0 0-2 2v2'/><path d='M10 10.5V6a2 2 0 0 0-2-2a2 2 0 0 0-2 2v8'/><path d='M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6-3.6a2 2 0 0 1 2.83-2.82L7 15'/>",
  "repeat": "<path d='m17 2 4 4-4 4'/><path d='M3 11v-1a4 4 0 0 1 4-4h14'/><path d='m7 22-4-4 4-4'/><path d='M21 13v1a4 4 0 0 1-4 4H3'/>",
  "lightbulb": "<path d='M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5'/><path d='M9 18h6'/><path d='M10 22h4'/>",
  "pin": "<path d='M12 17v5'/><path d='M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z'/>",
  "trash-2": "<path d='M10 11v6'/><path d='M14 11v6'/><path d='M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6'/><path d='M3 6h18'/><path d='M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2'/>",
  "package": "<path d='M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z'/><path d='M12 22V12'/><polyline points='3.29 7 12 12 20.71 7'/><path d='m7.5 4.27 9 5.15'/>",
  "wrench": "<path d='M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.106-3.105c.32-.322.863-.22.983.218a6 6 0 0 1-8.259 7.057l-7.91 7.91a1 1 0 0 1-2.999-3l7.91-7.91a6 6 0 0 1 7.057-8.259c.438.12.54.662.219.984z'/>",
  "layers": "<path d='M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z'/><path d='M2 12a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 12'/><path d='M2 17a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 17'/>",
  "settings-2": "<path d='M14 17H5'/><path d='M19 7h-9'/><circle cx='17' cy='17' r='3'/><circle cx='7' cy='7' r='3'/>",
  "bed": "<path d='M2 4v16'/><path d='M2 8h18a2 2 0 0 1 2 2v10'/><path d='M2 17h20'/><path d='M6 8v9'/>",
  "circle-question-mark": "<circle cx='12' cy='12' r='10'/><path d='M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3'/><path d='M12 17h.01'/>",
  "memory-stick": "<path d='M12 12v-2'/><path d='M12 18v-2'/><path d='M16 12v-2'/><path d='M16 18v-2'/><path d='M2 11h1.5'/><path d='M20 18v-2'/><path d='M20.5 11H22'/><path d='M4 18v-2'/><path d='M8 12v-2'/><path d='M8 18v-2'/><rect x='2' y='6' width='20' height='10' rx='2'/>",
  "grip-vertical": "<circle cx='9' cy='12' r='1'/><circle cx='9' cy='5' r='1'/><circle cx='9' cy='19' r='1'/><circle cx='15' cy='12' r='1'/><circle cx='15' cy='5' r='1'/><circle cx='15' cy='19' r='1'/>",
  "arrow-down": "<path d='M12 5v14'/><path d='m19 12-7 7-7-7'/>",
  "panel-right": "<rect width='18' height='18' x='3' y='3' rx='2'/><path d='M15 3v18'/>",
  "zap": "<path d='M15.914 4a1.5 1.5 0 00-2.474-1.561l-9 9A1.5 1.5 0 005.5 14h4.002a.5.5 0 01.471.666L8.086 20a1.5 1.5 0 002.475 1.56l9-9A1.5 1.5 0 0018.5 10h-3.997a.5.5 0 01-.472-.667z'/>",
  "search": "<path d='m21 21-4.34-4.34'/><circle cx='11' cy='11' r='8'/>",
  "plus": "<path d='M5 12h14'/><path d='M12 5v14'/>",
  "lock": "<rect width='18' height='11' x='3' y='11' rx='2' ry='2'/><path d='M7 11V7a5 5 0 0 1 10 0v4'/>",
  "hourglass": "<path d='M5 22h14'/><path d='M5 2h14'/><path d='M17 22v-4.172a2 2 0 0 0-.586-1.414L12 12l-4.414 4.414A2 2 0 0 0 7 17.828V22'/><path d='M7 2v4.172a2 2 0 0 0 .586 1.414L12 12l4.414-4.414A2 2 0 0 0 17 6.172V2'/>",
  "workflow": "<rect width='8' height='8' x='3' y='3' rx='2'/><path d='M7 11v4a2 2 0 0 0 2 2h4'/><rect width='8' height='8' x='13' y='13' rx='2'/>",
  "copy": "<rect width='14' height='14' x='8' y='8' rx='2' ry='2'/><path d='M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2'/>",
  "bot": "<path d='M12 8V4H8'/><rect width='16' height='12' x='4' y='8' rx='2'/><path d='M2 14h2'/><path d='M20 14h2'/><path d='M15 13v2'/><path d='M9 13v2'/>",
  "globe": "<circle cx='12' cy='12' r='10'/><path d='M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20'/><path d='M2 12h20'/>",
  "unplug": "<path d='m19 5 3-3'/><path d='m2 22 3-3'/><path d='M6.3 20.3a2.4 2.4 0 0 0 3.4 0L12 18l-6-6-2.3 2.3a2.4 2.4 0 0 0 0 3.4Z'/><path d='M7.5 13.5 10 11'/><path d='M10.5 16.5 13 14'/><path d='m12 6 6 6 2.3-2.3a2.4 2.4 0 0 0 0-3.4l-2.6-2.6a2.4 2.4 0 0 0-3.4 0Z'/>",
  "play": "<path d='M5 5a2 2 0 0 1 3.008-1.728l11.997 6.998a2 2 0 0 1 .003 3.458l-12 7A2 2 0 0 1 5 19z'/>",
  "ban": "<circle cx='12' cy='12' r='10'/><path d='M4.929 4.929 19.07 19.071'/>",
  "arrow-left": "<path d='m12 19-7-7 7-7'/><path d='M19 12H5'/>",
  "gauge": "<path d='m12 14 4-4'/><path d='M3.34 19a10 10 0 1 1 17.32 0'/>",
  "contrast": "<circle cx='12' cy='12' r='10'/><path d='M12 18a6 6 0 0 0 0-12v12z'/>",
};
const LOGO = "<svg class='logo' viewBox='0 0 32 32' aria-hidden='true'><mask id='lg'><rect width='32' height='32' fill='white'/><path fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-dasharray='0 10' stroke-dashoffset='-5' d='M8.22 24.78A11 11 0 1 1 23.78 24.78' pathLength='100'/></mask><g mask='url(#lg)'><path class='ink-s' stroke-width='5' d='M8.22 24.78A11 11 0 1 1 23.78 24.78' pathLength='100'/><path class='acc-s' stroke-width='5' stroke-dasharray='62 100' d='M8.22 24.78A11 11 0 1 1 23.78 24.78' pathLength='100'/></g><rect class='ink' x='13' y='14' width='6' height='6' rx='0.5'/></svg>";
const VIEWS = [["Queue", "list"], ["Machines", "server"], ["Storage", "hard-drive"], ["History", "history"], ["Statistics", "chart-column"], ["Usage", "cpu"]];
const VERSION = "1.99.3";

const ic = (name, cls = "") => `<svg class="i ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;
const btn = (text, { icon, tone = "", small, attrs = "" } = {}) =>
  `<button type="button" class="btn ${tone} ${small ? "small" : ""}" ${attrs}>${icon ? ic(icon, "s") : ""}${text}</button>`;
const ib = (icon, label, attrs = "") => `<button type="button" class="ib" aria-label="${label}" title="${label}" ${attrs}>${ic(icon, icon === "ellipsis" ? "" : "s")}</button>`;
const dots = (what) => ib("ellipsis", `More for ${what}`);
const seg = (words, on) => `<span class="seg" role="radiogroup">${words.map((w) => `<span role="radio" aria-checked="${w === on}" class="${w === on ? "on" : ""}">${w}</span>`).join("")}</span>`;
const levels = (on) => seg(["High", "Normal", "Low"], on);
const sw = (on, label) => `<span role="switch" aria-checked="${on}" aria-label="${label}" class="switch ${on ? "on" : ""}"></span>`;
const field = (placeholder, value = "", on = false) =>
  `<label class="field grow ${on ? "on" : ""}">${ic("search", "s t2")}<input type="text" placeholder="${placeholder}" value="${value}" aria-label="${placeholder}"></label>`;
const moves = (first) => `<span class="moves" role="group" aria-label="Move in line">${
  [["chevrons-up", "To the front", first], ["chevron-up", "Up", first], ["chevron-down", "Down", false], ["chevrons-down", "To the back", false]]
    .map(([icon, word, off]) => `<button class="ib" type="button" aria-label="${word}"${off ? " disabled" : ""}>${ic(icon)}</button>`).join("")}</span>`;
const jobName = (project, job) => `<a class="name" href="#">${project}${job ? ` <i>/</i> ${job}` : ""}</a>`;
const branch = (b) => `<span class="bit mono">${ic("git-branch", "s")}${b}</span>`;
const bit = (icon, text, cls = "") => `<span class="bit ${cls}">${ic(icon, "s")}${text}</span>`;
const tabs = (items, on) => `<div class="tabs" role="tablist">${items.map(([word, count]) =>
  `<button type="button" role="tab" class="tab" aria-selected="${word === on}">${word}${count === undefined ? "" : `<span class="count num">${count}</span>`}</button>`).join("")}</div>`;
const panel = (title, icon, note, body, { strong, head = "", cls = "" } = {}) =>
  `<section class="panel" aria-label="${title}"><header class="panel-h"><h2 class="${strong ? "strong" : ""}">${ic(icon)}${title}</h2>${head}${
    note ? `<span class="note num">${note}</span>` : ""}</header><div class="panel-b ${cls}">${body}</div></section>`;

/* The header as web/src/features/header/Header.tsx draws it. `marks`: what a screen adds on the
   right, before Queue actions; `storage`: the count on the Storage view, if any. */
function header({ phone, current = "Queue", marks = "", storage = 0, live = true }) {
  const views = `<nav class="views" aria-label="Views">${VIEWS.map(([word, icon]) =>
    `<a href="#"${word === current ? ' aria-current="page"' : ""}>${ic(icon)}<span>${word}</span>${
      word === "Storage" && storage ? `<span class="pill num" title="${storage} idle project to decide on">${storage}</span>` : ""}</a>`).join("")}</nav>`;
  if (phone) {
    return `<header class="hd ph"><div class="bar"><a class="brand" href="#">${LOGO}mulebox</a>
      <div class="ctl"><span role="status" aria-label="Live" class="live-mark">${ic("radio", "status")}</span>${marks}${ib("list-ordered", "Queue actions")}${dots("the dashboard")}</div></div>${views}</header>`;
  }
  return `<header class="hd"><div class="bar"><a class="brand" href="#">${LOGO}mulebox</a><span class="ver">${VERSION}</span>${views}
    <div class="ctl">${marks}${btn("Queue actions", { icon: "list-ordered", small: true })}
      <span role="status" class="live">${ic("radio", `status ${live ? "c-passed" : "c-warning"}`)}Live</span>
      ${ib("bot", "Agents")}${ib("gauge", "Meters: Gauge")}${ib("moon", "Theme: dark")}</div></div></header>`;
}

/* The top row every page keeps: CPU, Memory over Disk, Machines. Drawn as it is today; no
   option on these pages changes it. On a phone frame it is one dashed box, to keep the frame
   on the part in question (the real row stacks there, as today). */
const CORES = [38, 71, 12, 55, 64, 9, 47, 22];
const meter = (name, v, text) => `<div class="meter-row"><span>${name}</span><div class="meter" style="--v:${v}%"><i></i></div><span class="num">${text ?? `${v}%`}</span></div>`;
function topRow(phone) {
  if (phone) return `<div class="top-stub">CPU, Memory, Disk and Machines, exactly as today</div>`;
  const pts = [40, 44, 39, 52, 61, 58, 49, 43, 47, 55, 63, 70, 66, 59, 51, 46, 42, 40, 45, 53, 49, 41, 38, 40];
  const line = pts.map((v, i) => `${i ? "L" : "M"}${(i * 100 / (pts.length - 1)).toFixed(1)} ${100 - v}`).join(" ");
  const cpu = panel("CPU", "cpu", "8 cores, 40% now",
    `<div class="graph-box"><svg class="graph" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="Average CPU, last 5 minutes"><path class="area" d="${line} L100 100 L0 100 Z"/><path d="${line}"/></svg></div>
     <div class="cores">${CORES.map((v, i) => meter(i, v)).join("")}</div>`,
    { cls: "cpu", head: `<span class="sm row tight"><b class="b">build-1</b>${ic("house", "s")}<span class="t2">Dashboard host</span></span>` });
  const memory = panel("Memory", "memory-stick", "11.2 GB of 31.3 GB",
    `${meter("Used", 36)}<div class="fact"><span>Jobs</span><span class="num">4.8 GB</span></div><div class="fact"><span>Swap</span><span class="num">Off</span></div>`);
  const disk = panel("Disk", "hard-drive", "182.4 GB free",
    `<p class="sm t2">/home/alice/mulebox</p>${meter("", 62, "297.6 GB of 480.0 GB")}
     <div class="fact"><span>Docker</span><span class="num">38.0 GB</span></div>
     <a class="more-line" href="#"><span>Storage: mulebox holds 68.2 GB</span>${ic("chevron-right", "s t2")}</a>`);
  const machine = (name, host, cpuV, mem, busy, state) => `<div class="machine"><div class="row"><span class="row tight"><b class="b">${name}</b>${host ? ic("house", "s") : ""}</span>
    <span class="row tight end sm">${state}${ib("pause", `Pause ${name}`)}${ib("settings-2", `Settings of ${name}`)}</span></div>
    ${meter("CPU", cpuV)}${meter("Mem", mem)}
    <div class="row sm t2"><span class="row tight"><span class="slots">${[0, 1, 2, 3].map((i) => `<i class="${i < busy ? "busy" : ""}"></i>`).join("")}</span>${busy} of 4 slots busy</span></div></div>`;
  const machines = panel("Machines", "server", "2 of 2 online, 5 slots free",
    `<div>${machine("build-1", true, 40, 36, 2, `${ic("loader-circle", "s status c-running")}Running`)}${machine("build-2", false, 18, 22, 1, `${ic("loader-circle", "s status c-running")}Running`)}</div>`);
  return `<div class="top-row">${cpu}<div class="top-side">${memory}${disk}</div>${machines}</div>`;
}

/* One dashboard screen. `strips` go above the top row, as today; `over` floats above the page. */
function app({ phone, current, marks, storage, strips = "", body = "", over = "", minH = 0, top = true }) {
  return `<div class="app" style="${minH ? `min-height: calc(var(--space-7) * ${minH})` : ""}">${header({ phone, current, marks, storage })}
    <main class="main">${strips}${top ? topRow(phone) : ""}${body}</main>${over}</div>`;
}

const Mock = {
  start(screens) {
    const q = new URLSearchParams(location.search), root = document.documentElement;
    const theme = q.get("t") === "light" ? "light" : "dark";
    root.dataset.theme = theme;
    const one = q.get("s");
    if (one && screens[one]) {
      root.classList.add("frame");
      document.body.insertAdjacentHTML("beforeend", screens[one](true));
      return;
    }
    document.querySelectorAll("[data-screen]").forEach((el) => { el.innerHTML = screens[el.dataset.screen](false); });
    // A shot is as tall as what floats in it: its panel, window or toasts are never cut.
    const fit = () => document.querySelectorAll(".app").forEach((el) => {
      const top = el.getBoundingClientRect().top;
      const low = Math.max(0, ...[...el.querySelectorAll(".pop, .window, .menu")].map((f) => f.getBoundingClientRect().bottom - top));
      const room = el.querySelector(".toasts") ? 88 : 16;   // a toast keeps clear of a panel's foot
      if (low + room > el.offsetHeight) el.style.minHeight = `${Math.ceil(low + room)}px`;
    });
    fit();
    document.fonts?.ready.then(fit);
    document.querySelectorAll("[data-phone]").forEach((el) => {
      el.insertAdjacentHTML("afterbegin", `<iframe title="${el.dataset.phone}, 390 px" width="390" height="${el.dataset.h || 720}" loading="lazy" src="?s=${el.dataset.phone}&t=${theme}"></iframe>`);
    });
    const sw = document.getElementById("theme");
    if (sw) {
      sw.innerHTML = `${ic(theme === "dark" ? "sun" : "moon", "s")}${theme === "dark" ? "Light theme" : "Dark theme"}`;
      sw.addEventListener("click", () => { location.search = theme === "dark" ? "?t=light" : ""; });
    }
  },
};
