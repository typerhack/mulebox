// The second progress mockup of 2026-12-08 (M14.21): option A's meter, its bar split into the
// job's stages where past runs size them. Loaded before ../storage/storage.js and
// ../mockups-2026-11-13.js, which draw the other icons and switch the theme. Nothing is sent.
// Icons: Lucide (ISC), outline.
(function () {
  "use strict";
  var ICONS = {
    "check": "<path d=\"M20 6 9 17l-5-5\"/>",
    "circle": "<circle cx=\"12\" cy=\"12\" r=\"10\"/>",
    "circle-check": "<circle cx=\"12\" cy=\"12\" r=\"10\"/><path d=\"m9 12 2 2 4-4\"/>",
    "list-checks": "<path d=\"M13 5h8\"/><path d=\"M13 12h8\"/><path d=\"M13 19h8\"/><path d=\"m3 17 2 2 4-4\"/><path d=\"m3 7 2 2 4-4\"/>"
  };
  var asked = /[?&]theme=(light|dark)/.exec(location.search);
  if (asked) document.documentElement.setAttribute("data-theme", asked[1]);

  // The usual length of each stage, in seconds, from past runs (coordinator/usual.py).
  var USUAL = [["prepare", 8], ["install", 50], ["setup", 12], ["command", 150], ["cleanup", 4]];
  // A compose job: eight stages, some a few seconds long.
  var COMPOSE = [["prepare", 6], ["pull images", 40], ["build images", 95], ["start services", 9], ["install", 35],
                 ["setup", 4], ["command", 120], ["cleanup", 7]];
  function stagesOf(job) { return job.stages || USUAL; }
  // The time each stage took (done) or has taken (now), in seconds, for the page's examples.
  var TOOK = { prepare: 7, install: 46, setup: 11, "pull images": 38, "build images": 102, "start services": 8 };
  // `inStage`: how far the current stage is, 0 to 100; `pct`: the job's figure, as the
  // coordinator gives it; `exact`: the runner's own count. `parts`: false with too few runs.
  var JOBS = [
    { says: "pytest's own count, 5 past runs", project: "example-app", job: "check", branch: "feature/login-form", id: "01JCX4M7",
      stage: "command", time: "2m 14s", usual: "4m", cores: "3.2", cpu: 40, parts: true,
      p: { pct: 45, inStage: 45, exact: true, icon: "list-checks", src: "command: 45% by pytest's own count" } },
    { says: "Playwright prints [120/340]", project: "example-shop", job: "e2e", branch: "fix/cart-total", id: "01JCX4Q9",
      stage: "command", time: "5m 40s", usual: "14m", cores: "2.1", cpu: 26, parts: true,
      p: { pct: 35, inStage: 35, exact: true, icon: "list-checks", src: "command: 120 of 340 tests, by Playwright's own count" } },
    { says: "cargo: tests seen against the last pass", project: "example-api", job: "check", branch: "main", id: "01JCX4R2",
      stage: "command", time: "1m 51s", usual: "3m", cores: "5.8", cpu: 72, parts: true,
      p: { pct: 40, inStage: 40, exact: false, icon: "list-checks", src: "command: about 40%, 136 tests so far of the 340 its last pass ran" } },
    { says: "a build: by stage, against past runs", project: "example-site", job: "build", branch: "chore/deps", id: "01JCX4T5",
      stage: "install", time: "48s", usual: "3m 44s", cores: "1.4", cpu: 18, parts: true,
      p: { pct: 21, inStage: 70, exact: false, icon: "layers", src: "estimate: in install, against the usual length of each stage over 5 runs" } },
    { says: "pytest's count, a first run: plain bar", project: "example-cli", job: "check", branch: "feature/new", id: "01JCX4U3",
      stage: "command", time: "38s", usual: null, cores: "1.1", cpu: 14, parts: false,
      p: { pct: 62, inStage: 62, exact: true, icon: "list-checks", src: "62% by pytest's own count" } },
    { says: "nothing to go by: no Progress row", project: "example-tool", job: "lint", branch: "feature/first-run", id: "01JCX4V8",
      stage: "command", time: "12s", usual: null, cores: "0.9", cpu: 11, parts: false, p: null },
    { says: "a compose job: eight stages", project: "example-shop", job: "check", branch: "main", id: "01JCX4W1",
      stage: "command", time: "4m 05s", usual: "5m 16s", cores: "3.9", cpu: 48, parts: true, stages: COMPOSE, nowTook: 47,
      p: { pct: 33, inStage: 33, exact: true, icon: "list-checks", src: "command: 33% by pytest's own count" } }
  ];
  function i(name, cls) { return '<i data-i="' + name + '"' + (cls ? ' class="' + cls + '"' : "") + "></i>"; }
  // With the stages known, the number is the whole job: the stages done, and the current one as
  // far as its figure, each at its usual length; always an estimate. Without, the figure alone.
  function whole(job) {
    if (!job.parts) return { pct: job.p.pct, exact: job.p.exact };
    var st = stagesOf(job), total = 0, done = 0, at = st.map(function (s) { return s[0]; }).indexOf(job.stage);
    st.forEach(function (s, n) { total += s[1]; if (n < at) done += s[1]; if (n === at) done += s[1] * job.p.inStage / 100; });
    return { pct: Math.min(99, Math.floor(done * 100 / total)), exact: false };
  }
  function figure(p) { return (p.exact ? "" : "about ") + p.pct + "%"; }

  // The bar: the stages as parts at their usual length, or one plain part with no history.
  function bar(job, big, plain) {
    var p = job.p, w = whole(job), label = "Progress " + figure(w) + (job.parts ? ", in stage " + job.stage : "");
    if (plain || !job.parts) {
      return '<span class="d-parts' + (big ? " big" : "") + '" role="img" aria-label="' + label + '"><span class="' + (w.exact ? "" : "est") +
        '" style="flex:1;--v:' + w.pct + '%"><i></i></span></span>';
    }
    var st = stagesOf(job), at = st.map(function (s) { return s[0]; }).indexOf(job.stage);
    var parts = st.map(function (s, n) {
      var cls = n < at ? "done" : n === at && !p.exact ? "est" : "";
      return '<span class="' + cls + '" data-part="' + n + '" title="' + s[0] + '" style="flex:' + s[1] + (n === at ? ";--v:" + p.inStage + "%" : "") + '"><i></i></span>';
    }).join("");
    return '<span class="d-parts' + (big ? " big" : "") + '" role="img" aria-label="' + label + '">' + parts + "</span>";
  }
  function secs(n) { return n < 60 ? n + "s" : Math.floor(n / 60) + "m " + String(n % 60).padStart(2, "0") + "s"; }
  // Each stage as the page names it: done, now or next, with the time it took and its usual length.
  function rows(job) {
    var st = stagesOf(job), at = st.map(function (s) { return s[0]; }).indexOf(job.stage);
    return st.map(function (s, n) {
      var state = n < at ? "done" : n === at ? "now" : "next";
      var took = state === "done" ? TOOK[s[0]] : state === "now" ? (job.nowTook || 111) : null;
      return { name: s[0], usual: s[1], state: state, took: took };
    });
  }
  var MARK = { done: "circle-check", now: "loader-circle", next: "circle" };
  var NAMING = {
    list: function (job) {
      return '<ol class="d-list"><li class="d-head" aria-hidden="true"><span></span><span>Stage</span><span class="num">Took</span><span class="num">Usually</span></li>' +
        rows(job).map(function (r, n) {
        return '<li class="s-' + r.state + '" tabindex="0" data-part="' + n + '">' + i(MARK[r.state], "s") + '<span class="d-name">' + r.name + '</span><span class="num">' +
          (r.took ? secs(r.took) + (r.state === "now" ? " so far" : "") : "") + '</span><span class="num t3">' + secs(r.usual) + "</span></li>";
      }).join("") + "</ol>";
    },
    chips: function (job) {
      return '<ul class="d-chips">' + rows(job).map(function (r) {
        return '<li class="s-' + r.state + '">' + (r.state === "done" ? i("check", "s") : "") + "<span>" + r.name + "</span>" +
          (r.state === "now" ? '<span class="num">' + secs(r.took) + "</span>" : "") + "</li>";
      }).join("") + "</ul>";
    },
    steps: function (job) {
      return '<ol class="d-steps">' + rows(job).map(function (r) {
        var tip = r.state === "next" ? "usually " + secs(r.usual) : (r.state === "now" ? secs(r.took) + " so far" : "took " + secs(r.took)) + ", usually " + secs(r.usual);
        return '<li class="s-' + r.state + '" tabindex="0" aria-label="' + r.name + ", " + r.state + ", " + tip + '"><span class="dot"></span><span class="d-name">' + r.name +
          '</span><span class="d-tip" role="tooltip">' + tip + "</span></li>";
      }).join("") + "</ol>";
    }
  };

  function card(job) {
    var time = job.usual ? job.time + " of usually " + job.usual : job.time + ", first run";
    var progress = job.p ? '<div class="meter-row"><span>Progress</span>' + bar(job, false, true) + '<span class="num">' + figure(whole(job)) + "</span></div>" +
      '<p class="p-src">' + i(job.p.icon, "s") + "<span>" + job.p.src + "</span></p>" : "";
    return '<figure class="p-fig"><figcaption>' + job.says + '</figcaption><article class="job-card d-card">' +
      '<span class="st" data-state="running" role="img" aria-label="Running">' + i("loader-circle", "l") + "</span>" +
      '<div class="job-main"><a class="job-name" href="#page">' + job.project + " <span>/</span> " + job.job + "</a>" +
      '<span class="meta"><span class="branch">' + i("git-branch", "s") + "<span>" + job.branch + '</span></span><span class="job-id">' + job.id + "</span></span>" +
      '<span class="meta"><span>' + job.stage + '</span><span class="num">' + time + "</span></span>" +
      '<div class="meter-row"><span>Cores</span><span class="meter" style="--v:' + job.cpu + '%"><i></i></span><span class="num">' + job.cores + "</span></div>" +
      progress + '</div><div class="job-side"><button class="icon-btn bare" type="button" aria-label="Job actions">' + i("ellipsis") + "</button></div></article></figure>";
  }
  document.querySelectorAll("[data-d-cards]").forEach(function (box) {
    var only = box.getAttribute("data-only");
    box.innerHTML = JOBS.filter(function (job, n) { return !only || only.split(",").indexOf(String(n)) >= 0; }).map(card).join("");
  });

  // A job's page in each way of naming its stages: header, then the Progress panel.
  document.querySelectorAll("[data-d-page]").forEach(function (box) {
    var how = box.getAttribute("data-d-page"), job = JOBS[Number(box.getAttribute("data-job"))], p = job.p, w = whole(job);
    var at = rows(job).filter(function (r) { return r.state === "done"; }).length + 1, n = stagesOf(job).length;
    var line = how === "steps" ? NAMING.steps(job) + bar(job, true, true) +
      '<details class="d-times"><summary>' + i("clock", "s") + "Stage times</summary>" + NAMING.list(job) + "</details>"
      : bar(job, true) + NAMING[how](job);
    box.innerHTML = '<div class="jp"><header class="jp-head"><span class="st big" data-state="running">' + i("loader-circle", "l") + "<span>Running</span></span>" +
      "<h1>" + job.project + " <span>/</span> " + job.job + "</h1>" +
      '<p class="meta"><span class="branch">' + i("git-branch", "s") + "<span>" + job.branch + '</span></span><span class="job-id">' + job.id + "</span><span>" + i("server", "s") +
      "build-1</span><span>" + job.stage + '</span><span class="num">' + job.time + " of usually " + job.usual + "</span></p></header>" +
      '<section class="panel"><header class="panel-head"><h3>' + i("list-checks", "s") + 'Progress</h3><span class="panel-note">' + (w.exact ? "counted" : "an estimate") + "</span></header><div class=\"panel-body\">" +
      '<p class="p-big"><b>' + figure(w) + '</b><span class="t2">of the whole job; stage ' + at + " of " + n + ", " + p.src + "</span></p>" + line +
      '<p class="p-why">' + (how === "steps" ? "The bar is the whole job: the stages done and the current one's figure, at the usual length of each over 5 runs" : "Each part of the bar is a stage at its usual length over 5 runs. The current stage fills by its own figure; the number adds the stages done to it") +
      ", so it is an estimate. It never says 100% while the job runs.</p></div></section>" +
      '<p class="as-today">Tests and the live log, as today.</p></div>';
  });

  // A row and its part of the bar show together: pointing at or focusing either outlines both.
  document.querySelectorAll(".jp").forEach(function (page) {
    function mark(n, on) {
      page.querySelectorAll('[data-part="' + n + '"]').forEach(function (el) { el.classList.toggle("lit", on); });
    }
    page.querySelectorAll("[data-part]").forEach(function (el) {
      var n = el.getAttribute("data-part");
      ["mouseenter", "focus"].forEach(function (ev) { el.addEventListener(ev, function () { mark(n, true); }); });
      ["mouseleave", "blur"].forEach(function (ev) { el.addEventListener(ev, function () { mark(n, false); }); });
    });
  });

  document.querySelectorAll("i[data-i]").forEach(function (el) {
    var paths = ICONS[el.getAttribute("data-i")];
    if (!paths) return;
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", ("i " + el.className).trim());
    svg.innerHTML = paths;
    el.replaceWith(svg);
  });
})();
