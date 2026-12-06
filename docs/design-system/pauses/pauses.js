// The "who paused it, and why" mockups of 2026-12-06. Loaded before ../mockups-2026-11-13.js,
// which draws the shared icons and switches the theme. This file holds the three example
// pauses once, draws each option's strip, Machines box, Jobs box, window and menus from them,
// and answers the few clicks. Nothing is saved or sent anywhere.
(function () {
  "use strict";
  // A pause as the coordinator will have it: what it is on (`kind`, `what`), who asked (`by`,
  // an agent that names itself with its session id when it knows it, or a person), the dev
  // machine and the folder the command was run from, the reason in the asker's own words, when
  // it started and when it ends by itself. It is 14:10 on the pages.
  var P = {
    app: { kind: "project", what: "example-app", title: "example-app is paused", by: "Claude Code", agent: true, session: "7f3a91c2", machine: "alice-mac", from: "example-tool",
      why: "drill for a new feature, 3 min", since: "14:02", until: "14:32", left: "22m", spent: 27, effect: "1 job waits for it.", none: "No job waits for it.",
      ask: "Resume example-app now? Claude Code paused it for a drill and may still be at it. Its waiting job starts at once.", done: "Resumed. example-app's jobs start again." },
    node: { kind: "machine", what: "build-2", title: "build-2 is draining", by: "alice", agent: false, session: "", machine: "alice-mac", from: "",
      why: "", since: "13:40", until: "14:40", left: "30m", spent: 50, effect: "Its running job finishes. It takes no new job.",
      ask: "Let build-2 take jobs again now? alice set it to drain and gave no reason.", done: "Resumed. build-2 takes jobs again." },
    job: { kind: "job", what: "example-shop / integration", title: "example-shop / integration is paused", by: "Codex", agent: true, session: "", machine: "alice-mac", from: "example-shop",
      why: "waiting for a fix to its migration", since: "14:05", until: "15:05", left: "55m", spent: 8, effect: "It keeps its place in line.",
      ask: "Resume example-shop / integration now? Codex paused it and may not be ready. It starts when a slot is free.", done: "Resumed. The job starts when a slot is free." }
  };
  var J = {
    api: { project: "example-api", job: "unit", branch: "main", id: "01JD2H2C", os: "Linux", stage: "command", time: "2m 14s of usually 4m", cores: 40, n: "3.2" },
    site: { project: "example-site", job: "build", branch: "chore/deps", id: "01JD2HB8", os: "macOS", stage: "setup", time: "48s of usually 3m", cores: 22, n: "1.8" },
    docs: { project: "example-docs", job: "lint", branch: "main", id: "01JD2HF1", os: "Linux", stage: "command", time: "1m 31s of usually 2m", cores: 12, n: "1.0" },
    app: { project: "example-app", job: "check", branch: "feature/login-form", id: "01JD2G4M", os: "macOS", wait: "6m 10s", pause: "app" },
    shop: { project: "example-shop", job: "integration", branch: "fix/cart-total", id: "01JD2G9T", os: "macOS", wait: "5m 02s", pause: "job" },
    blog: { project: "example-blog", job: "check", branch: "main", id: "01JD2HK7", os: "Linux", wait: "40s" }
  };
  // What the page holds in each scene: every pause at once, or one pause with no job behind it.
  var SCENES = {
    all: { pauses: ["app", "node", "job"], run: ["api", "site"], line: ["app", "shop", "blog"], node: true, note: "3 running, 3 waiting, 2 of them paused" },
    empty: { pauses: ["app"], run: ["api"], line: [], node: false, note: "1 running, none waiting" }
  };
  var PATHS = {
    bot: '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/>',
    user: '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    folder: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
    pause: '<rect x="14" y="3" width="5" height="18" rx="1"/><rect x="5" y="3" width="5" height="18" rx="1"/>',
    play: '<path d="M5 5a2 2 0 0 1 3.008-1.728l11.997 6.998a2 2 0 0 1 .003 3.458l-12 7A2 2 0 0 1 5 19z"/>'
  };
  var theme = /[?&]theme=(light|dark)/.exec(location.search);
  if (theme) document.documentElement.setAttribute("data-theme", theme[1]);
  window.addEventListener("load", function () {   // for the width check of the mockups
    setTimeout(function () { document.documentElement.setAttribute("data-wide", String(document.documentElement.scrollWidth - window.innerWidth)); }, 300);
  });
  var show = /[?&]show=([a-z]+)/.exec(location.search);
  if (show) document.querySelectorAll(".doc > header, .case:not(#" + show[1] + "), .notes, .foot").forEach(function (el) { el.hidden = true; });

  // Icons this set adds are drawn here; the shared file draws the rest from <i data-i>.
  function i(name, cls) {
    if (PATHS[name]) return '<svg class="i ' + (cls || "") + '" viewBox="0 0 24 24" aria-hidden="true">' + PATHS[name] + "</svg>";
    return '<i data-i="' + name + '"' + (cls ? ' class="' + cls + '"' : "") + "></i>";
  }
  function dots(label) { return '<button class="icon-btn bare" type="button" aria-label="' + label + '" title="' + label + '">' + i("ellipsis") + "</button>"; }
  function moves(first, last) {
    return '<span class="moves"><button class="icon-btn" type="button" aria-label="Move up" title="Move up"' + (first ? " disabled" : "") + ">" + i("chevron-up", "s") +
      '</button><button class="icon-btn" type="button" aria-label="Move down" title="Move down"' + (last ? " disabled" : "") + ">" + i("chevron-down", "s") + "</button></span>";
  }

  // Who, from where, until when: the same row everywhere.
  function who(p) {
    return '<span class="who"><span class="sr">' + (p.agent ? "by the agent" : "by") + " </span>" + i(p.agent ? "bot" : "user", "s") + "<b>" + p.by + "</b>" +
      (p.session ? '<code title="Session id">' + p.session + "</code>" : p.agent ? "<span>session not known</span>" : "") + "</span>";
  }
  function from(p) {
    return '<div class="from">' + who(p) + "<span>" + i("laptop", "s") + p.machine + "</span>" + (p.from ? "<span>" + i("folder", "s") + "run from " + p.from + "</span>" : "") +
      '<span class="num">' + i("timer", "s") + "since " + p.since + ", ends by itself at " + p.until + "</span></div>";
  }
  function why(p) { return p.why ? '<q class="p-why">' + p.why + "</q>" : '<span class="p-why none">No reason given.</span>'; }
  function timeRow(p) {
    return '<div class="meter-row"><span>Ends in</span><span class="meter" style="--v:' + p.spent + '%"><i></i></span><span class="num">' + p.left + "</span></div>";
  }
  function resume(key) { return '<span class="rel"><button class="btn" type="button" data-resume="' + key + '">' + i("play", "s") + "Resume</button></span>"; }
  function ask(key) {
    return "<p>" + P[key].ask + '</p><button class="btn" type="button" data-keep>Keep paused</button><button class="btn primary" type="button" data-go="' + key + '">' + i("play", "s") + "Resume now</button>";
  }
  // One pause in full. `o.icon`: its own pause mark (the strip has one for all); `o.meter`: the
  // time as a meter; `o.side`: what stands at its right, Resume unless said.
  function item(key, s, o) {
    var p = P[key], effect = s && !s.line.length && p.none ? p.none : p.effect;
    return (o.icon ? i("pause") : "") + '<div class="p-main"><p><b>' + p.title + ".</b> " + why(p) + "</p>" + from(p) + (o.meter ? timeRow(p) : "") +
      '<p class="p-effect">' + (o.meter ? "" : p.left + " left. ") + effect + "</p></div>" + (o.side === undefined ? '<span class="acts">' + resume(key) + "</span>" : o.side);
  }
  function strip(s) {
    return '<section class="strip calm pause-strip" id="strip" role="status" aria-label="Pauses" tabindex="-1">' + i("pause") + '<ul class="p-lines">' +
      s.pauses.map(function (k) { return '<li class="p-item">' + item(k, s, {}) + "</li>"; }).join("") + "</ul></section>";
  }
  function band(key, s) { return '<div class="band">' + item(key, s, { icon: true, meter: true, side: dots("Pause actions") }) + "</div>"; }

  function card(key) {
    var j = J[key];
    return '<article class="job-card"><span class="st" data-state="running" role="img" aria-label="Running" title="Running">' + i("loader-circle", "l") + '</span><div class="job-main"><a class="job-name" href="#">' +
      j.project + " <span>/</span> " + j.job + '</a><span class="meta"><span class="branch">' + i("git-branch", "s") + "<span>" + j.branch + '</span></span><span class="job-id">' + j.id +
      '</span></span><span class="meta"><span>' + i("laptop", "s") + j.os + "</span><span>" + j.stage + '</span><span class="num">' + j.time + '</span></span><div class="meter-row"><span>Cores</span><span class="meter" style="--v:' +
      j.cores + '%"><i></i></span><span class="num">' + j.n + '</span></div></div><div class="job-side">' + dots("Job actions") + "</div></article>";
  }
  // A waiting job. One a pause holds back says who and why: in full on the row (B), or in one
  // line that leads to the strip (A) or opens the window (C).
  function jobRow(o, key, pos, n) {
    var j = J[key], p = P[j.pause], says = "";
    if (p) {
      var lead = (p.kind === "project" ? "its project is paused by " : "paused by ") + p.by;
      var reason = p.why ? ": <q>" + p.why + "</q>" : ", no reason given";
      if (o === "b") says = '<span class="hold-why">' + lead + (p.session ? " (session " + p.session + ")" : "") + " on " + p.machine + reason + ". Ends by itself at " + p.until + ".</span>";
      else says = '<a class="hold-why" href="#' + (o === "a" ? "strip" : "window") + '">' + i("pause", "s") + "<span>" + lead + "</span>" + reason + "</a>";
    }
    return '<li class="wait-row"><span class="pos" aria-label="Position ' + pos + '">' + pos + '</span><div class="wait-main"><a class="job-name" href="#">' + j.project + " <span>/</span> " + j.job +
      '</a><span class="branch">' + i("git-branch", "s") + "<span>" + j.branch + '</span></span><span class="src">' + i("laptop", "s") + j.os + "</span>" + says +
      '</div><div class="wait-side"><span class="wait-time num">waiting ' + j.wait + "</span>" + moves(pos === 1, pos === n) + dots("Job actions") + "</div></li>";
  }
  function mark(o, label) {   // the pause mark on a lane's head
    var inner = i("pause") + "<span>" + label + "</span>";
    return o === "b" ? '<span class="st" data-state="paused">' + inner + "</span>" : '<a class="st" data-state="paused" href="#' + (o === "a" ? "strip" : "window") + '">' + inner + "</a>";
  }
  function jobs(o, s) {
    var rows = s.line.map(function (k, n) { return jobRow(o, k, n + 1, s.line.length); }).join("");
    var line = '<div><p class="col-h">Waiting in line</p>' + (rows ? '<ol class="waits" aria-label="Waiting for build-1">' + rows + "</ol>" : '<p class="none-waits">No job waits.</p>') + "</div>";
    var lane1 = '<div class="lane"><div class="lane-head"><strong>build-1</strong><span class="lane-note">' + (2 - s.run.length) + ' of 2 slots free</span></div><div class="halves"><div><p class="col-h">Running</p><div class="run-cards">' +
      s.run.map(card).join("") + "</div></div>" + line + "</div></div>";
    var lane2 = s.node ? '<div class="lane"><div class="lane-head"><strong>build-2</strong>' + mark(o, "Draining") + '<span class="lane-note">takes no new job</span></div>' + (o === "b" ? band("node", s) : "") +
      '<div class="halves one"><div><p class="col-h">Running</p><div class="run-cards">' + card("docs") + "</div></div></div></div>" : "";
    var block = o === "b" ? '<div class="paused-block"><p class="col-h">Paused projects</p>' + band("app", s) + "</div>" : "";
    return '<section class="panel"><header class="panel-head strong"><h3>Jobs</h3><span class="panel-note num">' + s.note + '</span></header><div class="panel-body gap">' + block + lane1 + lane2 + "</div></section>";
  }

  // The Machines box, a line a node. A: the pause mark by the name. B: a line under the node
  // that opens in place. C: the mark opens the window.
  function machines(o, s) {
    function row(name, home, slots, free, extra, under) {
      return '<div class="m-slim"><span class="m-id">' + (home ? '<span class="mark" title="Dashboard host">' + i("house", "s") + "</span>" : "") + "<strong>" + name + "</strong>" + (extra || "") +
        '</span><span class="m-ctl"><span class="slots"><span class="slot-boxes">' + slots.map(function (c) { return '<i class="' + c + '"></i>'; }).join("") + '</span><span class="num sm">' + free + "</span></span></span>" + (under || "") + "</div>";
    }
    var p = P.node, tip = "Draining, by " + p.by + " on " + p.machine + ", until " + p.until + ". No reason given.", extra = "", under = "";
    if (s.node && o !== "b") extra = '<a class="st" data-state="paused" href="#' + (o === "a" ? "strip" : "window") + '" aria-label="' + tip + '" title="' + tip + '">' + i("pause", "s") + "</a>";
    if (s.node && o === "b") under = '<button class="h-line" type="button" aria-expanded="false" data-open>' + i("pause", "s") + "<b>Draining</b><span>by " + p.by + ", until " + p.until + "</span>" + i("chevron-down", "s chev") +
      '</button><div class="h-more" hidden><p>' + why(p) + "</p>" + from(p) + '<span class="acts">' + resume("node") + "</span></div>";
    return '<section class="panel m-box"><header class="panel-head"><h3>Machines</h3><span class="panel-note num">3 online</span></header><div class="panel-body"><div class="m-list">' +
      row("build-1", true, s.run.length > 1 ? ["busy", "busy"] : ["busy", ""], (2 - s.run.length) + " of 2 free") +
      (s.node ? row("build-2", false, ["busy", ""], "no new job", extra, under) : row("build-2", false, ["", ""], "2 of 2 free")) + row("mac-1", false, ["", ""], "2 of 2 free") + "</div></div></section>";
  }
  function bar(o, s) {
    return '<div class="app-bar"><b>mulebox</b><nav aria-label="Pages"><span class="on">Queue</span><span>Machines</span><span>Storage</span><span>History</span><span>Statistics</span><span>Usage</span></nav>' +
      (o === "c" ? '<span class="right"><a class="btn p-count" href="#window" title="' + s.pauses.length + ' pauses. Opens the Pauses window">' + i("pause", "s") + 'Pauses<span class="badge num">' + s.pauses.length + "</span></a></span>" : "") + "</div>";
  }
  function page(o, s, narrow) {
    return bar(o, s) + '<div class="gap">' + (o === "a" ? strip(s) : "") + '<div class="top-row"><p class="as-today">CPU, Memory and Disk, as today.</p>' + machines(o, s) + "</div>" + jobs(o, s) + "</div>";
  }
  function windowOf(s) {
    return '<div class="under" aria-hidden="true">' + page("c", s) + '</div><section class="float dialog" id="window" role="dialog" aria-label="Pauses"><header class="float-head"><h3>' + i("pause") + "Pauses</h3>" +
      '<button class="icon-btn bare" type="button" aria-label="Close" title="Close">' + i("x") + '</button></header><div class="float-body"><ul class="p-list">' +
      s.pauses.map(function (k) { return '<li class="p-item">' + item(k, s, { icon: true, meter: true }) + "</li>"; }).join("") +
      '</ul><div class="p-past"><h4>Ended today</h4><ul><li><span><b>example-site</b> paused by Codex on alice-mac, <q>rebuilding its images</q></span><span class="num">11:20 to 11:26, resumed from this page</span></li>' +
      '<li><span><b>build-1</b> draining by alice on alice-mac, no reason given</span><span class="num">09:05 to 10:05, ended by itself</span></li></ul></div></div>' +
      '<footer class="float-foot"><p>Every pause ends by itself. A resume from here is recorded with the pause.</p><button class="btn" type="button">Close</button></footer></section>';
  }

  var each = function (sel, fn) { document.querySelectorAll(sel).forEach(fn); };
  each("[data-page]", function (el) { el.innerHTML = page(el.getAttribute("data-page"), SCENES[el.getAttribute("data-scene")]); });
  each("[data-window]", function (el) { el.innerHTML = windowOf(SCENES[el.getAttribute("data-window")]); });
  each("[data-part]", function (el) {   // one part alone, for the Resume figures and the index
    var part = el.getAttribute("data-part"), key = el.getAttribute("data-key") || "app", s = SCENES.all;
    if (part === "strip") el.innerHTML = strip(s);
    if (part === "item") el.innerHTML = '<div class="p-item">' + item(key, s, { icon: true }) + "</div>";
    if (part === "asked") el.innerHTML = '<div class="p-item">' + item(key, s, { icon: true, side: '<span class="acts"><span class="rel">' + ask(key) + "</span></span>" }) + "</div>";
    if (part === "band") el.innerHTML = band(key, s);
    if (part === "who") el.innerHTML = from(P[key]);
    if (part === "box") el.innerHTML = machines(el.getAttribute("data-o"), s);
  });
  // Option B's three-dots menus, drawn open.
  function menu(kind) {
    var p = P.app;
    if (kind === "ask") return '<div class="menu"><div class="menu-ask"><p>' + p.ask + '</p><span class="rel">' + ask("app") + "</span></div></div>";
    var first = '<button class="menu-item" type="button" role="menuitem" data-resume-item>' + i("play") + "<b>Resume " + p.what + "</b><small>" +
      (kind === "row" ? "Ends the project's pause by " + p.by + "; this job starts" : "Its waiting job starts at once") + "</small></button>";
    var rest = kind === "row" ? '<button class="menu-item" type="button" role="menuitem">' + i("chevrons-up") + "<b>Move to the front</b><small>First in line once it is resumed</small></button>" +
      '<button class="menu-item" type="button" role="menuitem">' + i("ban") + "<b>Cancel job</b><small>Take it out of the line</small></button>"
      : '<button class="menu-item" type="button" role="menuitem">' + i("copy") + "<b>Copy the session id</b><small>" + p.session + ", to find the agent that asked</small></button>";
    return '<div class="menu" role="menu" aria-label="Pause actions">' + first + rest + "</div>";
  }
  each("[data-menu]", function (el) { el.innerHTML = menu(el.getAttribute("data-menu")); });
  each("i[data-i]", function (el) { if (PATHS[el.getAttribute("data-i")]) el.outerHTML = i(el.getAttribute("data-i"), el.className); });

  each("[data-opened] [data-open]", function (el) { el.setAttribute("aria-expanded", "true"); el.nextElementSibling.hidden = false; });

  // Resume is asked twice: the first press puts "Keep paused" where the pointer is.
  var was = new WeakMap();
  document.addEventListener("click", function (event) {
    var t = event.target, first = t.closest("[data-resume]"), item = t.closest("[data-resume-item]"), keep = t.closest("[data-keep]"), go = t.closest("[data-go]"), open = t.closest("[data-open]"), host;
    if (first) { host = first.closest(".rel"); was.set(host, host.innerHTML); host.innerHTML = ask(first.getAttribute("data-resume")); host.querySelector("[data-keep]").focus(); }
    else if (item) { host = item.closest("[data-menu]"); was.set(host, host.innerHTML); host.innerHTML = menu("ask"); }
    else if (keep) { host = keep.closest("[data-menu]") || keep.closest(".rel"); if (was.has(host)) host.innerHTML = was.get(host); }
    else if (go) go.closest(".rel").innerHTML = '<output role="status">' + P[go.getAttribute("data-go")].done + " Recorded as resumed from this page.</output>";
    else if (open) { var on = open.getAttribute("aria-expanded") !== "true"; open.setAttribute("aria-expanded", String(on)); open.nextElementSibling.hidden = !on; }
  });
})();
