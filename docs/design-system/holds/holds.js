// The "holds on the dashboard" mockups of 2026-12-01 (M14.16). Loaded before
// ../mockups-2026-11-13.js, which draws the icons and switches the theme. This file holds the
// example hold once, draws each option's Jobs box, Machines box, strip and menus from it, and
// answers the few clicks. Nothing is saved or sent anywhere.
(function () {
  "use strict";
  // A hold as the coordinator has it (coordinator/node_hold.py): a row of kind `hold`, pinned
  // to `node`, `client` the dev machine that asked, `hold_slots` (0: the whole node), and once
  // held `until` = started + `--for`. The reasons are the coordinator's own sentences.
  var HOLD = { id: "01JD2H7Q", node: "build-1", client: "dev-1", forText: "2h", since: "14:10", until: "16:10", left: "1h 18m", spent: 35, waited: "3m 20s" };
  var WHY_HOLD = "it takes build-1 once it is free and nothing ahead in line could start there";
  var WHY_BEHIND = "a hold of build-1 is ahead of it in line (" + HOLD.id + "): nothing behind it starts there until it ends";
  function whyHeld(what) { return "build-1 is held (" + what + ") by dev-1 until 16:10 at most (" + HOLD.id + ")"; }
  var QUIET = "No word from dev-1 for 1m 10s. The hold ends in 50 s unless it answers.";

  var J = {
    app: { project: "example-app", job: "check", branch: "feature/login-form", id: "01JD2G4M", os: "macOS", stage: "command", time: "2m 14s of usually 4m", cores: 40, n: "3.2", wait: "1m 05s" },
    shop: { project: "example-shop", job: "integration", branch: "fix/cart-total", id: "01JD2G9T", os: "Linux", stage: "setup", time: "48s of usually 3m", cores: 22, n: "1.8", wait: "2m 40s" },
    api: { project: "example-api", job: "unit", branch: "main", id: "01JD2H2C", os: "Linux", wait: "4m 02s" },
    site: { project: "example-site", job: "build", branch: "chore/deps", id: "01JD2HB8", os: "macOS", wait: "1m 12s" }
  };
  // What build-1 (2 slots) runs and who waits, in each scene.
  var SCENES = {
    waiting: { run: ["app", "shop"], line: ["api", "HOLD", "site"], what: "the whole node", slots: ["busy", "busy"], free: 0, note: "2 running, 3 waiting" },
    held: { run: ["HOLD"], line: ["api", "site"], what: "the whole node", slots: ["held", "held"], free: 0, note: "held, 2 waiting" },
    quiet: { run: ["HOLD"], line: ["api", "site"], what: "the whole node", slots: ["held", "held"], free: 0, note: "held, 2 waiting", quiet: true },
    slots: { run: ["HOLD", "app"], line: ["api"], what: "1 slot", slots: ["held", "busy"], free: 0, note: "1 held, 1 running, 1 waiting" }
  };
  var theme = /[?&]theme=(light|dark)/.exec(location.search);
  if (theme) document.documentElement.setAttribute("data-theme", theme[1]);
  window.addEventListener("load", function () {   // for the width check of the mockups
    setTimeout(function () { document.documentElement.setAttribute("data-wide", String(document.documentElement.scrollWidth - window.innerWidth)); }, 300);
  });
  var show = /[?&]show=([a-z]+)/.exec(location.search);
  if (show) document.querySelectorAll(".doc > header, .case:not(#" + show[1] + "), .notes, .foot").forEach(function (el) { el.hidden = true; });

  function i(name, cls) { return '<i data-i="' + name + '"' + (cls ? ' class="' + cls + '"' : "") + "></i>"; }
  function dots(label) { return '<button class="icon-btn bare" type="button" aria-label="' + label + '" title="' + label + '">' + i("ellipsis") + "</button>"; }
  function moves(first, last) {
    return '<span class="moves"><button class="icon-btn" type="button" aria-label="Move up" title="Move up"' + (first ? " disabled" : "") + ">" + i("chevron-up", "s") +
      '</button><button class="icon-btn" type="button" aria-label="Move down" title="Move down"' + (last ? " disabled" : "") + ">" + i("chevron-down", "s") + "</button></span>";
  }
  function release(label, cls) {
    return '<span class="rel"><button class="btn ' + (cls || "") + '" type="button" data-release>' + i("undo-2", "s") + (label || "Release") + "</button></span>";
  }
  function quiet() { return '<p class="quiet">' + i("triangle-alert", "s") + "<span>" + QUIET + "</span></p>"; }
  function timeRow(s) {
    return '<div class="meter-row"><span>Time</span><span class="meter"' + (s.quiet ? " data-quiet" : "") + ' style="--v:' + HOLD.spent + '%"><i></i></span><span class="num">' + HOLD.left + " left</span></div>";
  }

  function card(key) {
    var j = J[key];
    return '<article class="job-card"><span class="st" data-state="running" role="img" aria-label="Running" title="Running">' + i("loader-circle", "l") + '</span><div class="job-main"><a class="job-name" href="#">' +
      j.project + " <span>/</span> " + j.job + '</a><span class="meta"><span class="branch">' + i("git-branch", "s") + "<span>" + j.branch + '</span></span><span class="job-id">' + j.id +
      '</span></span><span class="meta"><span>' + i("laptop", "s") + j.os + "</span><span>" + j.stage + '</span><span class="num">' + j.time + '</span></span><div class="meter-row"><span>Cores</span><span class="meter" style="--v:' +
      j.cores + '%"><i></i></span><span class="num">' + j.n + '</span></div></div><div class="job-side">' + dots("Job actions") + "</div></article>";
  }
  // Option A: the held node as a card among the running ones.
  function holdCard(s) {
    return '<article class="job-card hold-card"><span class="st" data-state="held" role="img" aria-label="Held" title="Held">' + i("hand", "l") + '</span><div class="job-main"><span class="hold-name"><b>Held by dev-1</b></span>' +
      '<span class="meta"><span>' + s.what + '</span><span class="job-id">' + HOLD.id + '</span></span><span class="meta"><span>' + i("laptop", "s") + 'dev-1</span><span class="num">since ' + HOLD.since +
      '</span><span class="num">until ' + HOLD.until + " at most</span></span>" + timeRow(s) + (s.quiet ? quiet() : '<p class="hold-note">' + (s.what === "1 slot" ? "The other slot keeps running jobs." : "Nothing starts on build-1 meanwhile.") + "</p>") +
      '</div><div class="job-side">' + dots("Hold actions") + "</div></article>";
  }
  function waitRow(pos, main, side, cls) {
    return '<li class="wait-row ' + (cls || "") + '"><span class="pos" aria-label="Position ' + pos + '">' + pos + '</span><div class="wait-main">' + main + '</div><div class="wait-side">' + side + "</div></li>";
  }
  function jobRow(o, s, key, pos, n, behind) {
    var j = J[key], why = "";
    var full = behind ? WHY_BEHIND : s.run[0] === "HOLD" ? whyHeld(s.what) : "";
    if (full && s.what === "1 slot") full = "";
    if (full && o === "a") why = '<span class="hold-why">' + full + "</span>";
    if (full && o === "b") why = '<span class="hold-why short">' + i("hand", "s") + (behind ? "behind the hold" : "waits for the hold") + "</span>";
    if (full && o === "c") why = behind ? '<span class="hold-why short">' + i("hand", "s") + "behind the hold</span>" : '<a class="hold-why short" href="#strip">' + i("hand", "s") + "held by dev-1</a>";
    return waitRow(pos, '<a class="job-name" href="#">' + j.project + " <span>/</span> " + j.job + '</a><span class="branch">' + i("git-branch", "s") + "<span>" + j.branch + '</span></span><span class="src">' + i("laptop", "s") + j.os + "</span>" + why,
      '<span class="wait-time num">waiting ' + j.wait + "</span>" + moves(pos === 1, pos === n) + dots("Job actions"), behind && o === "b" ? "below" : "");
  }
  // The hold while it waits its turn: a row like the others (A), a line across the list (B),
  // or one short row (C).
  function holdRow(o, s, pos, n) {
    var side = '<span class="wait-time num">waiting ' + HOLD.waited + "</span>" + moves(pos === 1, pos === n) + dots("Hold actions");
    if (o === "b") return waitRow(pos, "<p>" + '<span class="hold-name">' + i("hand", "s") + "<b>dev-1 takes build-1 here</b></span> <span>" + s.what + ", for " + HOLD.forText + " at most. Jobs below wait until the hold ends.</span></p>", side, "barrier");
    return waitRow(pos, '<span class="hold-name">' + i("hand", "s") + "<b>Hold for dev-1</b></span><span class=\"src\">" + s.what + '</span><span class="src">' + i("timer", "s") + "for " + HOLD.forText + " at most</span>" +
      (o === "a" ? '<span class="hold-why">' + WHY_HOLD + "</span>" : ""), side);
  }
  function band(s) {
    return '<div class="band">' + i("hand", "l") + "<div><p><b>dev-1 holds " + (s.what === "1 slot" ? "1 slot of build-1" : "build-1, the whole node") + "</b> <span>since " + HOLD.since + ", until " + HOLD.until +
      " at most. " + (s.what === "1 slot" ? "The other slot keeps running jobs." : "Nothing starts here meanwhile.") + "</span></p>" + timeRow(s) + (s.quiet ? quiet() : "") + "</div>" + release() + "</div>";
  }

  document.querySelectorAll("[data-jobs]").forEach(function (box) {
    var o = box.getAttribute("data-jobs"), s = SCENES[box.getAttribute("data-scene")];
    var held = s.run[0] === "HOLD", passed = false;
    var cards = s.run.map(function (k) { return k === "HOLD" ? (o === "a" ? holdCard(s) : "") : card(k); }).join("");
    var rows = s.line.map(function (k, n) {
      if (k === "HOLD") { passed = true; return holdRow(o, s, n + 1, s.line.length); }
      return jobRow(o, s, k, n + 1, s.line.length, passed);
    }).join("");
    var state = held ? '<span class="st" data-state="held">' + i("hand") + "<span>Held</span></span>" : "";
    if (held && o === "c") state = '<a class="st" data-state="held" href="#strip">' + i("hand") + "<span>Held</span></a>";
    var line = '<div><p class="col-h">Waiting in line</p><ol class="waits" aria-label="Waiting for build-1">' + rows + "</ol></div>";
    box.innerHTML = '<section class="panel"><header class="panel-head strong"><h3>Jobs</h3><span class="panel-note num">' + s.note + '</span></header><div class="panel-body gap">' +
      '<div class="lane-head"><strong>build-1</strong>' + state + '<span class="lane-note">' + (held ? s.what + " held" : "0 of 2 slots free") + "</span></div>" + (held && o === "b" ? band(s) : "") +
      (cards ? '<div class="halves"><div><p class="col-h">' + (o === "a" && held && s.run.length === 1 ? "Held" : "Running") + '</p><div class="run-cards">' + cards + "</div></div>" + line + "</div>" : '<div class="halves one">' + line + "</div>") +
      "</div></section>";
  });

  // The Machines box, a line a node. A: as today. B: held slots hatched. C: the state icon.
  document.querySelectorAll("[data-box]").forEach(function (box) {
    var o = box.getAttribute("data-box"), s = SCENES[box.getAttribute("data-scene")], held = s.run[0] === "HOLD";
    function row(name, mark, slots, free, state) {
      return '<div class="m-slim"><span class="m-id">' + (mark ? '<span class="mark" title="Dashboard host">' + i("house", "s") + "</span>" : "") + "<strong>" + name + "</strong>" + state + '</span><span class="m-ctl"><span class="slots"><span class="slot-boxes">' +
        slots.map(function (c) { return '<i class="' + c + '"></i>'; }).join("") + '</span><span class="num sm">' + free + " of " + slots.length + " free</span></span></span></div>";
    }
    var mine = s.slots.map(function (c) { return c === "held" && o !== "b" ? "busy" : c; });
    var st = held && o !== "a" ? '<span class="st" data-state="held" role="img" aria-label="Held by dev-1 until 16:10" title="Held by dev-1 until 16:10 at most">' + i("hand", "s") + "</span>" : "";
    box.innerHTML = '<section class="panel m-box"><header class="panel-head"><h3>Machines</h3><span class="panel-note num">3 online</span></header><div class="panel-body"><div class="m-list">' +
      row("build-1", true, mine, s.free, st) + row("build-2", false, ["busy", ""], 1, "") + row("mac-1", false, ["", ""], 2, "") + "</div>" +
      (o === "b" && held ? '<p class="key"><span><span class="slot-boxes"><i class="busy"></i></span>runs a job</span><span><span class="slot-boxes"><i class="held"></i></span>held</span><span><span class="slot-boxes"><i></i></span>free</span></p>' : "") +
      "</div></section>";
  });

  // Option C: the strip above the panels, on every page.
  document.querySelectorAll("[data-strip]").forEach(function (box) {
    var s = SCENES[box.getAttribute("data-scene")];
    box.innerHTML = '<section class="strip hold-strip ' + (s.quiet ? "warn" : "calm") + '" id="strip" role="status" aria-label="Held nodes" tabindex="-1">' + i(s.quiet ? "triangle-alert" : "hand") +
      '<div class="strip-lines"><div class="strip-line"><p><b>dev-1 holds ' + (s.what === "1 slot" ? "1 slot of build-1" : "build-1, the whole node,") + " until " + HOLD.until + " at most.</b> <span>" +
      (s.quiet ? QUIET : s.what === "1 slot" ? "The other slot keeps running jobs. " + HOLD.left + " left." : s.line.length + " jobs wait for it and start when it ends. " + HOLD.left + " left.") +
      '</span></p><span class="acts">' + release() + "</span></div></div></section>";
  });

  // The three-dots menu of a hold, drawn open.
  document.querySelectorAll("[data-menu]").forEach(function (box) {
    var waiting = box.getAttribute("data-menu") === "waiting";
    box.innerHTML = '<div class="menu" role="menu" aria-label="Hold actions"><button class="menu-item" type="button" role="menuitem" data-release-item="' + (waiting ? "waiting" : "held") + '">' + i("undo-2") +
      "<b>Release</b><small>" + (waiting ? "Take the hold out of the line before it starts" : "Give build-1 back now; waiting jobs start") + "</small></button>" +
      (waiting ? '<button class="menu-item" type="button" role="menuitem">' + i("chevrons-up") + "<b>Move to the front</b><small>The hold takes build-1 before any waiting job</small></button>" : "") +
      '<button class="menu-item" type="button" role="menuitem">' + i("copy") + "<b>Copy its id</b><small>" + HOLD.id + ", for mulebox release or status</small></button></div>";
  });
  var UNDO = '<svg class="i s" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11"/></svg>';
  function ask(inMenu, waiting) {
    var words = waiting ? "Take dev-1's hold out of the line?" : "Give build-1 back now? Whatever dev-1 runs there loses the node, and the 2 waiting jobs start.";
    var buttons = '<button class="btn" type="button" data-keep>Keep hold</button><button class="btn danger" type="button" data-go>' + UNDO + "Release now</button>";
    return inMenu ? '<div class="menu"><div class="menu-ask"><p>' + words + '</p><span class="rel">' + buttons + "</span></div></div>" : buttons;
  }
  document.querySelectorAll("[data-ask]").forEach(function (box) {
    var inMenu = box.getAttribute("data-ask") === "menu";
    box.innerHTML = inMenu ? ask(true, false) : '<span class="rel">' + ask(false, false) + "</span>";
  });
  // Release is asked twice: the first press puts "Keep hold" where the pointer is.
  var was = new WeakMap();
  document.addEventListener("click", function (event) {
    var first = event.target.closest("[data-release]"), item = event.target.closest("[data-release-item]");
    var keep = event.target.closest("[data-keep]"), go = event.target.closest("[data-go]"), host;
    if (first) { host = first.closest(".rel"); was.set(host, host.innerHTML); host.innerHTML = ask(false, false); host.firstChild.focus(); }
    else if (item) { host = item.closest("[data-menu]"); was.set(host, host.innerHTML); host.innerHTML = ask(true, item.getAttribute("data-release-item") === "waiting"); }
    else if (keep) {
      host = keep.closest("[data-menu]") || keep.closest(".rel");
      if (was.has(host)) host.innerHTML = was.get(host);
    } else if (go) go.closest(".rel").innerHTML = '<output role="status">Released. build-1 takes jobs again.</output>';
  });
})();
