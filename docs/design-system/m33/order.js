/* M33.2 with M16.11: the Order window's three options and the queue side. Screens for order.html. */
Object.assign(ICONS, {
  "rabbit": "<path d='M13 16a3 3 0 0 1 2.24 5'/><path d='M18 12h.01'/><path d='M18 21h-8a4 4 0 0 1-4-4 7 7 0 0 1 7-7h.2L9.6 6.4a1 1 0 1 1 2.8-2.8L15.8 7h.2c3.3 0 6 2.7 6 6v1a2 2 0 0 1-2 2h-1a3 3 0 0 0-3 3'/><path d='M20 8.54V4a2 2 0 1 0-4 0v3'/><path d='M7.612 12.524a3 3 0 1 0-1.6 4.3'/>",
  "step-forward": "<path d='M10.029 4.285A2 2 0 0 0 7 6v12a2 2 0 0 0 3.029 1.715l9.997-5.998a2 2 0 0 0 .003-3.432z'/><path d='M3 4v16'/>",
  "minus": "<path d='M5 12h14'/>",
});

/* ---------- The order choice (M16.11) ---------- */
const CHOICES = [
  ["Arrival", "First come, first served, as on a new install."],
  ["Quick jobs first", "A job that always ends fast passes a long one once, and one at a time runs beside full slots."],
  ["Custom", "Your own mix of the switches below."],
];
const stepper = `<span class="stepper" role="group" aria-label="Quick means under, in seconds"><button type="button" class="ib" aria-label="Less">${ic("minus", "s")}</button><span class="mono num">60 s</span><button type="button" class="ib" aria-label="More">${ic("plus", "s")}</button></span>`;
const quickSet = `<div class="quick-set"><div class="row"><span class="grow b">Quick means under</span>${stepper}</div>
  <p class="sm t2">The longest of a job's last 20 runs, and at least 3 runs. A job with no history is never quick.</p>
  <p class="bit t1">${ic("rabbit", "s")}<span><b class="b">2 of the 5</b> jobs waiting now are quick</span></p></div>`;
/* form "rows": one under the other, a sentence each. "cols": side by side, a sentence each.
   "seg": the radio marks on one line, only the chosen one's sentence under them. */
function choice(pick, form) {
  if (form === "seg") {
    return `<div class="stack"><div>${seg(CHOICES.map(([name]) => name), pick)}</div><p class="sm t2">${CHOICES.find(([name]) => name === pick)[1]}</p>${pick === "Quick jobs first" ? quickSet : ""}</div>`;
  }
  return `<ul class="choice ${form}" role="radiogroup" aria-label="Order of the line">${CHOICES.map(([name, says]) =>
    `<li role="radio" aria-checked="${name === pick}" class="${name === pick ? "on" : ""}"><span class="ring"></span><span><b>${name}</b><small>${says}</small></span>${
      form === "rows" && name === pick && name === "Quick jobs first" ? quickSet : ""}</li>`).join("")}</ul>`;
}

/* ---------- The switches: today's ladder, with the quick lane as one of them ---------- */
const always = `<span class="bit" title="Always on">${ic("lock", "s")}Always</span>`;
const rules = (on, ro) => [
  ["hand", "By hand", "A job you move with the arrows stays where you put it.", always],
  ["rabbit", "Quick lane", "A job that always ends under the limit passes a long one once, and one at a time runs beside full slots.", swr(on.quick, "Quick lane", ro)],
  ["flag", "Levels", "A job's levels add up: its project, branch, workflow, GitHub runs, then time waited. The higher sum goes first.", `<span class="sm t2 num">5 set</span>`],
  ["repeat", "Fair turns", "Among jobs of one level, projects take turns, so one project's burst does not hold up the rest.", swr(on.fair, "Fair turns", ro)],
  ["timer", "Shortest first", "Among jobs of one level and turn, the one that usually takes less time goes first.", swr(false, "Shortest first", ro)],
  ["clock", "Arrival", "First come, first served. With nothing set above, this alone orders the line.", always],
];
function swr(on, label, ro) { return `<span role="switch" aria-checked="${on}" aria-label="${label}" ${ro ? 'aria-disabled="true"' : ""} class="switch ${on ? "on" : ""} ${ro ? "ro" : ""}"></span>`; }
const aging = (slim, ro) => `<div class="under">${ic("hourglass")}<span><b class="b">Aging</b>${slim ? ` <span class="sm t2">one level per 30 min in line</span>`
  : `<small>Every 30 min in line adds one level, so nothing waits forever.</small>`}</span>${swr(true, "Aging", ro)}</div>`;
const ladder = (slim, on = { quick: true, fair: false }, ro = false) => `<ol class="ladder ${slim ? "slim" : ""}">${rules(on, ro).map(([icon, name, hint, control], i) =>
  `<li><span class="rank num">${i + 1}</span>${ic(icon)}<span><b class="b">${name}</b>${slim ? "" : `<small>${hint}</small>`}</span>${control}${i === 2 ? aging(slim, ro) : ""}</li>`).join("")}</ol>`;
const fold = (pick) => `<div class="fold"><span class="grow sm"><b class="b">Switches</b> <span class="t2">as ${pick} sets them: by hand, ${pick === "Arrival" ? "" : "quick lane, "}levels with aging, arrival</span></span><button type="button" class="link sm" title="Changing a switch moves the choice to Custom">Change</button></div>`;
const moved = `<p class="bit t1 moved">${ic("undo-2", "s")}<span>Moved from Quick jobs first when you turned Fair turns on. <button type="button" class="link">Undo</button></span></p>`;

/* ---------- Levels, as in the first round ---------- */
const KIND = { project: "folder", branch: "git-branch", workflow: "workflow", github: "workflow" };
const lv = (kind, name, note, level, { mono, flag = "", icon = true } = {}) =>
  `<li class="lv"><span class="who">${icon ? ic(KIND[kind], "s t2") : ""}<span class="${mono ? "mono" : ""}">${name}</span>${note ? `<small class="num">${note}</small>` : ""}${flag}</span>${levels(level)}</li>`;
const SET = [["project", "example-api", "1 waiting", "High"], ["project", "example-old", "last job 23 days ago", "Low"],
  ["branch", "main", "", "High", { mono: true }], ["branch", "release/*", "", "Low", { mono: true }], ["workflow", "Nightly build", "workflow", "Low"]];
const ACTIVE = [["project", "example-app", "2 waiting", "Normal"], ["project", "example-web", "1 waiting", "Normal"], ["project", "example-docs", "1 waiting", "Normal"],
  ["project", "example-mobile", "last job 2 days ago", "Normal"]];
const DRILLS = [["project", "drill-a", "last job 31 days ago", "Normal"], ["project", "drill-b", "last job 31 days ago", "Normal"], ["project", "drill-compose", "last job 44 days ago", "Normal"]];
const hit = (name, q) => `<span>${name.replace(q, `<mark>${q}</mark>`)}</span>`;
const hits = DRILLS.map(([k, n, note, l]) => [k, hit(n, "dri"), note, l]);
const rows = (list, opts) => `<ul class="rows">${list.map(([kind, name, note, level, o]) => lv(kind, name, note, level, { ...o, ...opts })).join("")}</ul>`;
const foot = (dirty) => `<div class="pop-f"><p class="sm ${dirty ? "b" : "t2"} grow">${dirty ? "Unsaved changes" : "A change applies to the line once you save it."}</p>${
  dirty ? btn("Discard", { tone: "ghost" }) : btn("Reset to defaults")}${btn("Save", { tone: "primary", attrs: dirty ? "" : "disabled" })}</div>`;
const head = (pick) => `<div class="pop-h"><div class="grow"><h3>Order of the line</h3><p class="sm t2">${pick}. Each waiting row says why it stands where it does.</p></div>${ib("x", "Close")}</div>`;
const pop = (pick, body, cls, dirty) => `<div class="pop ${cls}" role="dialog" aria-label="Order of the line">${head(pick)}<div class="pop-b">${body}</div>${foot(dirty)}</div>`;

/* A: tabs. The choice is the first tab, as radio marks on one line. */
const A_TABS = [["Order"], ["Projects", 2], ["Branches", 2], ["GitHub", 1]];
function popA(state, cls = "") {
  if (state === "custom") {
    return pop("Custom", `${tabs(A_TABS, "Order")}${choice("Custom", "seg")}${moved}<div class="stack s1"><h4 class="sub-h">Switches, strongest first</h4>${ladder(true, { quick: true, fair: true })}</div>`, cls, true);
  }
  if (state === "search") {
    return pop("Quick jobs first", `${tabs(A_TABS, "Projects")}<div class="row">${field("Find a project", "dri", true)}</div>
      <div class="stack s1"><h4 class="sub-h">3 of 14 projects</h4>${rows(hits, { icon: false })}</div>`, cls);
  }
  if (state === "projects") {
    return pop("Quick jobs first", `${tabs(A_TABS, "Projects")}<div class="row">${field("Find a project")}</div>
      <div class="stack s1"><h4 class="sub-h">Set</h4>${rows(SET.slice(0, 2), { icon: false })}</div>
      <div class="stack s1"><h4 class="sub-h">Not set, active in the last 7 days</h4>${rows(ACTIVE, { icon: false })}</div>
      <p class="sm"><button type="button" class="link">Show 8 more, not run in 7 days</button></p>`, cls);
  }
  return pop("Quick jobs first", `${tabs(A_TABS, "Order")}${choice("Quick jobs first", "seg")}${fold("Quick jobs first")}
    <p class="sm t2">Levels count in every choice: 5 are set, on the other tabs.</p>`, cls);
}

/* B: a window. The choice across its top, a sentence each; the switches always in sight. */
function windowB(pick, search) {
  const custom = pick === "Custom";
  return `<div class="window" role="dialog" aria-label="Order of the line" style="top: var(--space-7)">${head(pick)}
    <div class="band">${choice(pick, "cols")}${custom ? "" : quickSet}</div>
    <div class="panes">
      <div><div><h4 class="sub-h">Switches, strongest first</h4><p class="sm t2">${custom ? "Yours to set. Each rule only breaks the ties of the one above it."
        : `As ${pick} sets them. Changing one moves the choice to Custom.`}</p></div>${ladder(false, { quick: true, fair: false }, !custom)}</div>
      <div><h4 class="sub-h">Levels, in every choice</h4><div class="row">${field("Find a project, branch, workflow or waiting job", search ? "dri" : "", search)}${seg(["Set 5", "All"], search ? "All" : "Set 5")}</div>
        ${rows(search ? hits : SET)}
        ${search ? `<div class="row sm t2">${ic("git-branch", "s")}<span class="grow">No branch or workflow is named "dri".</span>${btn("Add as a branch pattern", { icon: "plus", small: true })}</div>`
          : `<p class="sm t2">Everything else is Normal: 12 projects, and every GitHub run. Find one above, or see <button type="button" class="link">All</button>.</p>`}</div>
    </div>${foot(false)}</div>`;
}

/* C: only what is set. The choice as three rows, a sentence each; the switches one folded line. */
function popC(state, cls = "") {
  const custom = state === "custom", added = state === "added", search = state === "search";
  const pick = custom ? "Custom" : "Quick jobs first";
  const set = `<ul class="rows boxed">${SET.map(([k, n, , l, o]) => lv(k, n, "", l, o)).join("")}${
    added ? lv("project", "drill-compose", "", "High", { flag: `<span class="unsaved">Unsaved</span>` }) : ""}</ul>`;
  const found = search ? `<div class="found" role="listbox"><h5>Projects</h5>
      <div>${ic("folder", "s t2")}${hit("drill-a", "dri")}<small>31 days ago</small></div><div>${ic("folder", "s t2")}${hit("drill-b", "dri")}<small>31 days ago</small></div>
      <div class="on">${ic("folder", "s t2")}${hit("drill-compose", "dri")}<small>44 days ago</small></div>
      <h5>Or a new pattern</h5><div>${ic("git-branch", "s t2")}<span>Branches named <code>dri</code></span></div><div>${ic("workflow", "s t2")}<span>The workflow "dri"</span></div></div>` : "";
  const top = search || added ? `<div class="fold"><span class="grow sm"><b class="b">Quick jobs first</b> <span class="t2">under 60 s, with its switches</span></span>${ic("chevron-down", "s t2")}</div>`
    : `${choice(pick, "rows")}${custom ? `${moved}<div class="stack s1"><h4 class="sub-h">Switches, strongest first</h4>${ladder(true, { quick: true, fair: true })}</div>` : fold(pick)}`;
  const body = `${top}
    <div class="stack s1"><h4 class="sub-h">Levels set, ${added ? 6 : 5}</h4>${set}</div>
    <div class="stack s1"><h4 class="sub-h">Give a level to</h4><div class="row">${field("A project, branch, workflow or waiting job", search ? "dri" : "", search)}</div>${found}
      ${found ? "" : `<p class="sm t2">Everything else is Normal: 12 projects, and every GitHub run. Levels count in every choice.</p>`}</div>`;
  return pop(pick, body, cls, custom || added);
}

/* ---------- The queue side ---------- */
const WAITING = [
  ["example-web", "lint", "main", "4s", ["rabbit", "quick lane: usually 12s, runs beside others"]],
  ["example-app", "typecheck", "feature/login", "2s", ["rabbit", "quick lane: usually 38s, runs beside others"]],
  ["example-api", "e2e", "main", "14m 20s", ["step-forward", "a quick job took a slot ahead of it once; the next free slot is its"]],
  ["example-docs", "build", "main", "9m 05s", ["clock", "arrival"], ["timer", "not quick: took 9m once in its last 20 runs"]],
  ["example-mobile", "check", "fix/typos", "6m 41s", ["clock", "arrival"], ["circle-dashed", "no usual length yet"]],
];
const waitRow = ([p, j, b, w, why, more], i, plain) => `<li class="wait-row"><span class="pos num">${i + 1}</span><div class="wait-main">${jobName(p, j)}${branch(b)}${
  plain ? "" : `<span class="why"><span class="reason">${ic(why[0], "s")}<span>${why[1]}</span></span>${more ? `<span class="reason second">${ic(more[0], "s")}<span>${more[1]}</span></span>` : ""}</span>`}</div>
  <div class="wait-side"><span class="wait-time lead">waiting <span class="num">${w}</span></span>${moves(i === 0)}${dots(`${p} / ${j}`)}</div></li>`;
const beside = `<div class="beside">${ic("loader-circle", "status c-running")}<div class="wait-main">${jobName("example-app", "scan")}${branch("main")}
  <span class="why"><span class="reason">${ic("rabbit", "s")}<span>in the quick place, beside 4 full slots</span></span></span></div><span class="wait-time"><span class="num">3s</span> of usually <span class="num">5s</span></span></div>`;
const slots = (busy, quick, words) => `<span class="slots">${[0, 1, 2, 3].map((i) => `<i class="${i < busy ? "busy" : ""}"></i>`).join("")}${
  words ? "" : `<i class="qp ${quick ? "busy" : ""}" title="The quick place: ${quick ? "busy" : "free"}"></i>`}</span>`;
function lane(open, { plain, n = 5 } = {}) {
  return `<section class="panel"><div class="panel-b s3">${tabs([["Now", 10], ["Recent", 12], ["Passed", 9], ["Failed", 3]], "Now")}
    <div class="lane-top"><strong>build-1</strong>${plain ? "" : `<span class="bit">${ic("loader-circle", "s status c-running")}Running 4, and 1 in the quick place</span>`}<span class="note">5 waiting</span>
      <span class="anchor">${btn("Order", { icon: "list-ordered", small: true, attrs: `aria-expanded="${Boolean(open)}"` })}${open || ""}</span></div>
    ${plain ? "" : beside}
    <div class="wait-box"><ol class="wait" aria-label="Waiting on build-1">${WAITING.slice(0, n).map((r, i) => waitRow(r, i, plain)).join("")}</ol></div></div></section>`;
}
const machineRow = (words) => `<section class="panel" aria-label="Machines"><header class="panel-h"><h2>${ic("server")}Machines</h2><span class="note num">1 of 1 online, 0 slots free</span></header>
  <div class="panel-b"><div class="machine"><div class="row"><span class="row tight"><b class="b">build-1</b>${ic("house", "s")}</span>
    <span class="row tight end sm">${ic("loader-circle", "s status c-running")}Running${ib("pause", "Pause build-1")}${ib("settings-2", "Settings of build-1")}</span></div>
    ${meter("CPU", 88)}${meter("Mem", 61)}
    <div class="row sm t2"><span class="row tight">${slots(4, true, words)}4 of 4 slots busy${words ? `<span class="bit">${ic("rabbit", "s")}quick place busy</span>` : ", quick place busy"}</span></div></div></div></section>`;

const still = (html, cap, cls = "") => `<figure class="${cls}">${html}<figcaption>${cap}</figcaption></figure>`;
const phone = (p) => app({ phone: true, top: false, body: `<div class="lane-top"><strong>build-1</strong><span class="note">5 waiting</span>${btn("Order", { icon: "list-ordered", small: true, attrs: 'aria-expanded="true"' })}</div>`, over: p });
Mock.start({
  "a": (p) => (p ? phone(popA("order", "still")) : app({ body: lane(popA("order")), minH: 24 })),
  "a-states": () => still(popA("projects", "still"), "<b>Projects.</b> What is set, then this week's; the rest behind the search.")
    + still(popA("search", "still"), "<b>Searching.</b> \"dri\" finds the drills; the groups give way to the matches.")
    + still(popA("custom", "still"), "<b>A switch changed.</b> Fair turns turned on: the choice moved to Custom and the ladder stays open."),
  "b": (p) => (p ? app({ phone: true, top: false, over: windowB("Quick jobs first", false) }) : app({ body: lane(""), over: `<div class="scrim"></div>${windowB("Quick jobs first", false)}`, minH: 20 })),
  "b-search": () => app({ body: lane(""), over: `<div class="scrim"></div>${windowB("Custom", true)}`, minH: 20 }),
  "c": (p) => (p ? phone(popC("rest", "still")) : app({ body: lane(popC("rest")), minH: 29 })),
  "c-states": () => still(popC("custom", "still"), "<b>A switch changed.</b> Fair turns turned on: the choice moved to Custom, the ladder opened, one press undoes it.")
    + still(popC("search", "still"), "<b>Searching.</b> The choice folds to one line while the field is in use; any project the node has seen, or the text as a new pattern.")
    + still(popC("added", "still"), "<b>Picked.</b> The row joins the list at High, unsaved until Save."),
  "q": (p) => (p ? app({ phone: true, top: false, body: lane("") }) : lane("")),
  "q-machine": () => still(machineRow(false), "<b>A narrow box after the slots.</b> The quick place is drawn as what it is: one more place, smaller than a slot. Filled while a quick job runs in it.")
    + still(machineRow(true), "<b>Words only.</b> The four boxes stay as today; the quick place is said beside them."),
});
/* Under Quick jobs first the Machines box of the shots has the quick place too. */
document.querySelectorAll(".top-row .slots").forEach((el) => el.insertAdjacentHTML("beforeend", `<i class="qp" title="The quick place: free"></i>`));
