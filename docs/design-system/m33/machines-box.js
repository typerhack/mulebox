/* M33.17 mockup: the Machines box keeps its size. Uses mock.js's kit (ICONS, ic, ib, btn, panel,
   meter, Mock); the icons the kit lacks are added here, Lucide's own paths. A, B and C differ only
   in the list of the Machines box and in what opens when a person asks what a node offers. */
Object.assign(ICONS, {
  "feather": "<path d='M14.086 18.412A2 2 0 0112.67 19H5v-7.672a2 2 0 01.586-1.414L11.75 3.75a6 6 0 118.49 8.49z'/><path d='M16 8 2 22'/><path d='M17.488 15H9'/>",
  "rabbit": "<path d='M13 16a3 3 0 0 1 2.24 5'/><path d='M18 12h.01'/><path d='M18 21h-8a4 4 0 0 1-4-4 7 7 0 0 1 7-7h.2L9.6 6.4a1 1 0 1 1 2.8-2.8L15.8 7h.2c3.3 0 6 2.7 6 6v1a2 2 0 0 1-2 2h-1a3 3 0 0 0-3 3'/><path d='M20 8.54V4a2 2 0 1 0-4 0v3'/><path d='M7.612 12.524a3 3 0 1 0-1.6 4.3'/>",
  "arrow-up": "<path d='m5 12 7-7 7 7'/><path d='M12 19V5'/>",
  "tags": "<path d='M13.172 2a2 2 0 0 1 1.414.586l6.71 6.71a2.4 2.4 0 0 1 0 3.408l-4.592 4.592a2.4 2.4 0 0 1-3.408 0l-6.71-6.71A2 2 0 0 1 6 9.172V3a1 1 0 0 1 1-1z'/><path d='M2 7v6.172a2 2 0 0 0 .586 1.414l6.71 6.71a2.4 2.4 0 0 0 3.191.193'/><circle cx='10.5' cy='6.5' r='.5' fill='currentColor'/>",
  "circle": "<circle cx='12' cy='12' r='10'/>",
  "circle-pause": "<circle cx='12' cy='12' r='10'/><line x1='10' x2='10' y1='15' y2='9'/><line x1='14' x2='14' y1='15' y2='9'/>",
  "power-off": "<path d='M18.36 6.64A9 9 0 0 1 20.77 15'/><path d='M6.16 6.16a9 9 0 1 0 12.68 12.68'/><path d='M12 2v4'/><path d='m2 2 20 20'/>",
  "stethoscope": "<path d='M11 2v2'/><path d='M5 2v2'/><path d='M5 3H4a2 2 0 0 0-2 2v4a6 6 0 0 0 12 0V5a2 2 0 0 0-2-2h-1'/><path d='M8 15a6 6 0 0 0 12 0v-3'/><circle cx='20' cy='10' r='2'/>",
});

/* What a node offers, under five plain headings: [word, label as typed in .mulebox.yml]. */
const GROUPS = [
  ["Runs", "What a job can be built and tested on.", [["Linux", "linux"], ["macOS", "macos"], ["Docker", "docker"], ["Compose", "compose-v1"], ["Playwright", "playwright"], ["Xcode", "xcode"]]],
  ["Package caches", "Kept on the node, so a job downloads only what is new.", [["npm", "cache-npm"], ["pnpm", "cache-pnpm"], ["pip", "cache-pip"], ["Composer", "cache-composer"], ["CocoaPods", "cache-cocoapods"], ["Swift packages", "cache-spm"]]],
  ["Toolchains", "Installed by the node itself the first time a job pins one.", [["Go", "toolchain-go"], ["Python", "toolchain-python"], ["uv", "toolchain-uv"], ["bun", "toolchain-bun"]]],
  ["Keeping jobs apart", "How far a job is shut off from the node and from other jobs.", [["isolated", "isolated"], ["unisolated", "unisolated"], ["walled", "walled"], ["walled builds", "walled-build"], ["walled Compose", "walled-compose"], ["fresh CI runners", "fresh-v1"]]],
  ["mulebox's own", "Features mulebox asks of a node by itself. Nobody types these.", [["job slices", "job-slices"], ["retiring projects", "project-retire"], ["upgrades from a release", "upgrade-release-v1"]]],
];
const MAC = ["macos", "xcode", "cache-npm", "cache-cocoapods", "cache-spm", "toolchain-bun", "unisolated", "job-slices", "upgrade-release-v1"];
const has = (n, label) => (n.mac ? MAC.includes(label) : label !== "macos" && label !== "xcode");
const held = (n, label) => n.state === "resting" && (label === "docker" || label === "compose-v1");
const offered = (n) => GROUPS.map(([head, note, items]) => [head, note, items.filter(([, label]) => has(n, label))]).filter((g) => g[2].length);
const total = (n) => offered(n).reduce((sum, g) => sum + g[2].length, 0);

const NODES = [
  { name: "build-1", host: true, state: "busy", cpu: 71, mem: 58, slots: 2, used: 2, quick: 0, light: 1, net: ["2.1 MB/s", "84 KB/s"] },
  { name: "build-2", state: "idle", cpu: 18, mem: 22, slots: 2, used: 1, quick: 0, light: 0, net: ["310 KB/s", "12 KB/s"] },
  { name: "mac-1", mac: true, state: "paused", cpu: 3, mem: 31, slots: 1, used: 0, net: ["0 KB/s", "0 KB/s"] },
  { name: "build-3", state: "resting", cpu: 2, mem: 12, slots: 2, used: 0, net: ["4 KB/s", "1 KB/s"] },
  { name: "mac-2", mac: true, state: "offline", slots: 1, used: 0, seen: "2 h ago" },
  { name: "build-4", state: "idle", cpu: 1, mem: 9, slots: 4, used: 0, quick: 0, light: 0, net: ["2 KB/s", "1 KB/s"] },
  { name: "build-5", state: "busy", step: true, cpu: 88, mem: 64, slots: 2, used: 2, quick: 1, light: 0, net: ["5.4 MB/s", "120 KB/s"] },
  { name: "build-6", state: "idle", cpu: 34, mem: 40, slots: 4, used: 2, quick: 0, light: 0, net: ["96 KB/s", "8 KB/s"] },
  { name: "mac-3", mac: true, state: "idle", cpu: 6, mem: 28, slots: 1, used: 0, net: ["1 KB/s", "1 KB/s"] },
  { name: "build-7", state: "busy", cpu: 93, mem: 71, slots: 2, used: 2, quick: 0, light: 0, net: ["820 KB/s", "40 KB/s"] },
  { name: "build-8", state: "idle", cpu: 2, mem: 11, slots: 2, used: 0, quick: 0, light: 0, net: ["1 KB/s", "1 KB/s"] },
  { name: "build-9", state: "idle", cpu: 12, mem: 19, slots: 2, used: 1, quick: 0, light: 0, net: ["44 KB/s", "3 KB/s"] },
];
const LOOK = { busy: ["loader-circle", "c-running", "Busy"], idle: ["circle", "c-queued", "Idle"], paused: ["circle-pause", "c-queued", "Paused"],
  resting: ["bed", "c-danger", "Resting"], offline: ["power-off", "t3", "Offline"] };
const live = (n) => n.state !== "offline";
const word = (n) => (n.state === "idle" && n.used ? "Working" : LOOK[n.state][2]);

/* The pieces every row shares (web/src/features/machines/parts.tsx). */
const stateIcon = (n) => `<span role="img" aria-label="${word(n)}" title="${word(n)}">${ic(LOOK[n.state][0], `s status ${LOOK[n.state][1]}`)}</span>`;
const stateWord = (n) => `<span class="n-state">${ic(LOOK[n.state][0], `s status ${LOOK[n.state][1]}`)}${word(n)}</span>`;
const mark = (icon, tone, label) => `<span role="img" aria-label="${label}" title="${label}">${ic(icon, `s status ${tone}`)}</span>`;
const marks = (n) => `<span class="n-marks">${n.state === "paused" ? mark("pause", "c-ink", "Paused by alice: \"moving its disk\"") : ""}${n.host ? mark("house", "", "Dashboard host") : ""}${
  n.step ? mark("octagon-alert", "c-danger", "Out of step: on another mulebox than the coordinator") : ""}${n.state === "resting" ? mark("stethoscope", "c-danger", "Its Docker check fails") : ""}</span>`;
const pickName = (n, shown, lead = "") => `<button type="button" class="pickn" data-pick="${n.name}" aria-pressed="${shown}" title="Show ${n.name} in CPU, Memory and Disk">${lead}<b>${n.name}</b></button>`;
const ctl = (n) => `${!live(n) ? "" : n.state === "paused" ? ib("play", `Resume ${n.name}`) : ib("pause", `Pause ${n.name}`)}${ib("settings-2", `Settings of ${n.name}`)}`;
const pbox = (icon, busy) => `<i class="pb ${busy ? "busy" : ""}">${ic(icon)}</i>`;
function slots(n, words) {
  const places = live(n) ? [["rabbit", n.quick, "quick"], ["feather", n.light, "light"]].filter((p) => p[1] !== undefined) : [];
  const busy = places.filter((p) => p[1]).map((p) => `${p[2]} place busy`);
  const text = [live(n) ? `${n.slots - n.used} of ${n.slots} slots free` : `${n.slots} ${n.slots === 1 ? "slot" : "slots"}`, ...busy].join(", ");
  return `<span class="n-slots" title="${text}"><span class="boxes" role="img" aria-label="${text}">${Array.from({ length: n.slots }, (_, i) => pbox("cpu", live(n) && i < n.used)).join("")}${
    places.map((p) => pbox(p[0], p[1])).join("")}</span>${words ? `<span class="num">${text}</span>` : ""}</span>`;
}
const net = (n) => (n.net ? `<span class="n-net num" aria-label="Network"><span title="Coming in">${ic("arrow-down", "s")}${n.net[0]}</span><span title="Going out">${ic("arrow-up", "s")}${n.net[1]}</span></span>` : "");
const noData = (n) => `<p class="sm t2">No live data. Last seen ${n.seen}.</p>`;

/* Offers: the line to press, the headings in words, the panel with the labels. */
function offersLine(n) {
  const runs = offered(n)[0][2].map((i) => i[0]);
  return `<button type="button" class="off-line" aria-haspopup="dialog" title="What ${n.name} offers">${ic("tags", "s")}<span class="grow"><b>Offers</b> ${runs.join(", ")} and ${total(n) - runs.length} more</span>${ic("chevron-right", "s")}</button>`;
}
const offersWords = (n, more) => `<div class="og">${offered(n).map(([head, , items]) => `<p><b>${head}</b> ${items.map(([w, label]) => (held(n, label) ? `<s title="Held back until its check passes">${w}</s>` : w)).join(", ")}</p>`).join("")}</div>
  <button type="button" class="off-line">${ic("tags", "s")}<span class="grow">${more}</span>${ic("chevron-right", "s")}</button>`;
const offersBtn = (n) => ib("tags", `What ${n.name} offers`, 'aria-haspopup="dialog"');
const offersPop = (n, cls = "") => `<div class="pop offp ${cls}" role="dialog" aria-label="What ${n.name} offers"><div class="pop-h"><div class="grow"><h3>What ${n.name} offers</h3>
  <p class="sm t2">${total(n)} labels. A job asks for one with <code>needs:</code> in its <code>.mulebox.yml</code>.</p></div>${ib("x", "Close")}</div>
  <div class="pop-b">${offered(n).map(([head, note, items]) => `<section class="offg"><h4>${head}</h4><p>${note}</p><div class="chips">${
    items.map(([w, label]) => `<code class="${held(n, label) ? "off" : ""}" title="${w}${held(n, label) ? ", held back until its check passes" : ""}">${label}</code>`).join("")}</div></section>`).join("")}</div>
  <div class="pop-f">${btn("Copy the labels", { icon: "copy", small: true })}<a class="link sm end" href="#">Every node on the Machines page</a></div></div>`;
function matrix(nodes, cls = "") {
  const cell = (n, label) => (held(n, label) ? `<td title="Held back until its check passes">${ic("bed", "s status c-danger")}</td>` : has(n, label) ? `<td>${ic("check", "s")}</td>` : '<td class="no">-</td>');
  return `<div class="window mxw ${cls}" role="dialog" aria-label="What the machines offer"><div class="pop-h"><div class="grow"><h3>What the machines offer</h3>
    <p class="sm t2">A check where a node offers it, ${ic("bed", "s status c-danger")} where it is held back until the node's check passes.</p></div>${ib("x", "Close")}</div>
    <div class="mx-wrap"><table class="mx"><thead><tr><th scope="col">Offer</th>${nodes.map((n) => `<th scope="col">${n.name}</th>`).join("")}</tr></thead><tbody>${
      GROUPS.map(([head, , items]) => `<tr class="g"><th scope="colgroup" colspan="${nodes.length + 1}">${head}</th></tr>${
        items.map(([w, label]) => `<tr><th scope="row">${w}<code>${label}</code></th>${nodes.map((n) => cell(n, label)).join("")}</tr>`).join("")}`).join("")}</tbody></table></div></div>`;
}

/* The rows: today's full row, the three short lines (A), today's slim line (B), a tile (C). */
const fullRow = (n, shown, offers) => `<li class="full ${shown ? "shown" : ""}"><div class="nb">
  <div class="n-top">${pickName(n, shown)}${marks(n)}<span class="n-ctl">${stateWord(n)}${ctl(n)}</span></div>
  ${live(n) ? meter("CPU", n.cpu) + meter("Mem", n.mem) : noData(n)}<div class="n-bot">${slots(n, true)}${net(n)}</div>${offers ?? offersLine(n)}</div></li>`;
const shortRow = (n, shown) => `<li class="short ${shown ? "shown" : ""}"><div class="nb">
  <div class="n-top">${pickName(n, shown, stateIcon(n))}${marks(n)}<span class="n-ctl">${ctl(n)}${offersBtn(n)}</span></div>
  ${live(n) ? `<div class="m2">${meter("CPU", n.cpu)}${meter("Mem", n.mem)}</div>` : noData(n)}<div class="n-bot">${slots(n, false)}${net(n)}</div></div></li>`;
const slimRow = (n) => `<li class="slim"><div class="nb">${pickName(n, false, stateIcon(n))}${marks(n)}<span class="n-ctl">${slots(n, false)}${ctl(n)}</span></div></li>`;
const tile = (n, shown) => `<button type="button" class="tile" data-pick="${n.name}" aria-pressed="${shown}" title="${n.name}: ${word(n)}. Show it below and in CPU, Memory and Disk">${
  stateIcon(n)}<span class="nm">${n.name}</span>${n.step || n.state === "resting" ? ic("octagon-alert", "s status c-danger") : ""}<span class="num sm t2" title="${live(n) ? `${n.slots - n.used} of ${n.slots} slots free` : "Offline"}">${live(n) ? n.slots - n.used : "-"}/${n.slots}</span></button>`;
const ALONE = "The labels, as typed in .mulebox.yml";
const foot = (n, from) => (n >= from ? `<a class="mb-foot" href="#"><span>All ${n} machines</span>${ic("chevron-right", "s t2")}</a>` : "");
const LISTS = {
  // A: full rows while they fit (one or two nodes), then three short lines for every node.
  a: (nodes, shown) => (nodes.length === 1 ? `<ul class="mb-list">${fullRow(nodes[0], false, offersWords(nodes[0], ALONE))}</ul>`
    : nodes.length === 2 ? `<ul class="mb-list">${nodes.map((n) => fullRow(n, n === shown)).join("")}</ul>`
    : `<ul class="mb-list">${nodes.map((n) => shortRow(n, n === shown)).join("")}</ul>${foot(nodes.length, 6)}`),
  // B: the shown machine's row is open, every other node is one line.
  b: (nodes, shown, open) => (nodes.length === 1 ? LISTS.a(nodes)
    : `<ul class="mb-list">${nodes.map((n) => (n === shown ? fullRow(n, true, open ? offersWords(n, "Close") : undefined) : slimRow(n))).join("")}</ul>${foot(nodes.length, 7)}`),
  // C: a tile per node, and under them the shown node's row, which never moves.
  c: (nodes, shown) => (nodes.length === 1 ? LISTS.a(nodes)
    : `<p class="sum" aria-label="Nodes by state">${Object.keys(LOOK).map((s) => [s, nodes.filter((n) => n.state === s).length]).filter((p) => p[1])
        .map(([s, count]) => `<span title="${LOOK[s][2]}">${ic(LOOK[s][0], `s status ${LOOK[s][1]}`)}<span class="num">${count}</span></span>`).join("")}
        <a class="link end" href="#">Compare what they offer</a></p>
      <div class="tiles">${nodes.map((n) => tile(n, n === shown)).join("")}</div><ul class="detail">${fullRow(shown, false)}</ul>`),
};

/* The top row at its real size: CPU, Memory over Disk, and the option's Machines box. */
let COUNT = Number(new URLSearchParams(location.search).get("n")) || 2, SHOWN = "build-1";
function box(option, count, open) {
  const nodes = NODES.slice(0, count), shown = nodes.find((n) => n.name === SHOWN) ?? nodes[0];
  const free = nodes.filter(live).reduce((sum, n) => sum + n.slots - n.used, 0), on = nodes.filter(live).length;
  return `<section class="panel mbx" aria-label="Machines" data-box="${option}-${count}"><header class="panel-h"><h2>${ic("server")}Machines</h2>
    <span class="note num">${on} of ${count} online, ${free} ${free === 1 ? "slot" : "slots"} free</span></header><div class="panel-b">${LISTS[option](nodes, shown, open)}</div></section>`;
}
function topRow3(option, count, { open, over = "" } = {}) {
  const room = over ? ' style="min-height: calc(var(--space-7) * 15)"' : "";   // what floats is never cut
  const n = NODES.slice(0, count).find((m) => m.name === SHOWN) ?? NODES[0];
  const pts = [40, 44, 39, 52, 61, 58, 49, 43, 47, 55, 63, 70, 66, 59, 51, 46, 42, 40, 45, 53, 49, 41, 38, n.cpu ?? 40].map((v) => (live(n) ? v : 0));
  const line = pts.map((v, i) => `${i ? "L" : "M"}${(i * 100 / (pts.length - 1)).toFixed(1)} ${100 - v}`).join(" ");
  const who = `<span class="sm row tight"><b class="b">${n.name}</b>${n.host ? `${ic("house", "s")}<span class="t2">Dashboard host</span>` : '<a class="link" href="#" data-pick="build-1">Back to host</a>'}</span>`;
  const cpu = panel("CPU", "cpu", live(n) ? `8 cores, ${n.cpu}% now` : `Offline, last seen ${n.seen}`,
    `<div class="graph-box"><svg class="graph" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="Average CPU, last 5 minutes"><path class="area" d="${line} L100 100 L0 100 Z"/><path d="${line}"/></svg></div>
     <div class="cores">${CORES.map((v, i) => meter(i, live(n) ? Math.min(99, Math.round(v * (n.cpu + 20) / 60)) : 0)).join("")}</div>`, { cls: "cpu", head: who });
  const memory = panel("Memory", "memory-stick", "31.3 GB", `${meter("Used", n.mem ?? 0)}<div class="fact"><span>Jobs</span><span class="num">4.8 GB</span></div><div class="fact"><span>Swap</span><span class="num">Off</span></div>`);
  const disk = panel("Disk", "hard-drive", "182.4 GB free", `<p class="sm t2">/home/alice/mulebox</p>${meter("", 62, "297.6 GB of 480.0 GB")}
    <div class="fact"><span>Docker</span><span class="num">38.0 GB</span></div><a class="more-line" href="#"><span>Storage: mulebox holds 68.2 GB</span>${ic("chevron-right", "s t2")}</a>`);
  return `<div class="app"${room}><main class="main"><div class="trow" data-row="${option}-${count}">${cpu}<div class="top-side">${memory}${disk}</div>${box(option, count, open)}</div></main>${over}</div>`;
}
const phone = (option, under = "", open) => `<main class="main ph-col"><div class="top-stub">CPU, Memory and Disk, stacked above as today</div>${box(option, 5, open)}${under}</main>`;
const set = (option) => `<div class="set">${[1, 2, 5, 12].map((c) => `<figure><figcaption>${c} ${c === 1 ? "node" : "nodes"}</figcaption>${box(option, c)}</figure>`).join("")}</div>`;

const SCREENS = {};
for (const o of ["a", "b", "c"]) {
  SCREENS[`${o}-row`] = () => topRow3(o, COUNT);
  SCREENS[`${o}-set`] = () => set(o);
  SCREENS[`${o}-ph`] = () => phone(o);
}
Object.assign(SCREENS, {
  "a-open": () => topRow3("a", 5, { over: offersPop(NODES[3]) }),
  "a-ph-open": () => phone("a", offersPop(NODES[3], "still")),
  "b-open": () => topRow3("b", 5, { open: true }),
  "b-ph-open": () => phone("b", "", true),
  "c-open": () => topRow3("c", 5, { over: `<div class="scrim"></div>${matrix(NODES.slice(0, 5))}` }),
  "c-ph-open": () => phone("c", matrix(NODES.slice(0, 5), "still")),
});
Mock.start(SCREENS);

/* The page's switch and a click on a machine's name: both draw the rows again. */
const redraw = () => document.querySelectorAll("[data-screen]").forEach((el) => { el.innerHTML = SCREENS[el.dataset.screen](false); });
document.querySelectorAll(".nsw button").forEach((b) => {
  b.setAttribute("aria-pressed", String(Number(b.dataset.n) === COUNT));
  b.addEventListener("click", () => { COUNT = Number(b.dataset.n); document.querySelectorAll(".nsw button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); redraw(); });
});
document.addEventListener("click", (event) => {
  const el = event.target.closest("[data-pick]");
  if (!el || document.documentElement.classList.contains("frame")) return;
  event.preventDefault(); SHOWN = el.dataset.pick; redraw();
});
