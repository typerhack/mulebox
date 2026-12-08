// The progress mockups of 2026-12-08 (M14.21). Loaded before ../storage/storage.js and
// ../mockups-2026-11-13.js, which draw the other icons and switch the theme. The example jobs
// are here once; each option draws its cards and its job page from them. Nothing is sent.
// Icons: Lucide (ISC), outline.
(function () {
  "use strict";
  var ICONS = {
    "list-checks": "<path d=\"M13 5h8\"/><path d=\"M13 12h8\"/><path d=\"M13 19h8\"/><path d=\"m3 17 2 2 4-4\"/><path d=\"m3 7 2 2 4-4\"/>",
    "cpu": "<path d=\"M12 20v2\"/><path d=\"M12 2v2\"/><path d=\"M17 20v2\"/><path d=\"M17 2v2\"/><path d=\"M2 12h2\"/><path d=\"M2 17h2\"/><path d=\"M2 7h2\"/><path d=\"M20 12h2\"/><path d=\"M20 17h2\"/><path d=\"M20 7h2\"/><path d=\"M7 20v2\"/><path d=\"M7 2v2\"/><rect x=\"4\" y=\"4\" width=\"16\" height=\"16\" rx=\"2\"/><rect x=\"8\" y=\"8\" width=\"8\" height=\"8\" rx=\"1\"/>"
  };
  var asked = /[?&]theme=(light|dark)/.exec(location.search);
  if (asked) document.documentElement.setAttribute("data-theme", asked[1]);

  // `p` is what the coordinator gives (common/progress.py): pct, whether it is the runner's own
  // count, and its source in words. `stages` is the usual length of each, in seconds.
  var STAGES = [["prepare", 8], ["install", 50], ["setup", 12], ["command", 150], ["cleanup", 4]];
  var JOBS = [
    { says: "pytest prints its own count", project: "example-app", job: "check", branch: "feature/login-form", id: "01JCX4M7",
      stage: "command", time: "2m 14s", usual: "4m", cores: "3.2", cpu: 40,
      p: { pct: 45, exact: true, icon: "list-checks", short: "pytest", src: "pytest's own count" } },
    { says: "Playwright prints [120/340]", project: "example-shop", job: "e2e", branch: "fix/cart-total", id: "01JCX4Q9",
      stage: "command", time: "5m 40s", usual: "14m", cores: "2.1", cpu: 26,
      p: { pct: 35, exact: true, icon: "list-checks", short: "Playwright", src: "Playwright's own count, 120 of 340 tests" } },
    { says: "cargo: tests seen against the last pass", project: "example-api", job: "check", branch: "main", id: "01JCX4R2",
      stage: "command", time: "1m 51s", usual: "3m", cores: "5.8", cpu: 72,
      p: { pct: 40, exact: false, icon: "list-checks", short: "tests", src: "estimate: 136 tests so far of the 340 its last pass ran" } },
    { says: "a build: by stage, against past runs", project: "example-site", job: "build", branch: "chore/deps", id: "01JCX4T5",
      stage: "install", time: "48s", usual: "3m 44s", cores: "1.4", cpu: 18,
      p: { pct: 21, exact: false, icon: "layers", short: "stages", src: "estimate: by stage, against the usual length over 5 runs" } },
    { says: "nothing to go by: no figure", project: "example-tool", job: "lint", branch: "feature/first-run", id: "01JCX4V8",
      stage: "command", time: "12s", usual: null, cores: "0.9", cpu: 11, p: null }
  ];
  function i(name, cls) { return '<i data-i="' + name + '"' + (cls ? ' class="' + cls + '"' : "") + "></i>"; }
  function figure(p) { return (p.exact ? "" : "about ") + p.pct + "%"; }
  function src(p) { return '<p class="p-src">' + i(p.icon, "s") + "<span>" + p.src + "</span></p>"; }

  // Option C's bar: the stages done in the soft fill, the current one filling by the figure.
  function stageBar(job, big) {
    var at = STAGES.map(function (s) { return s[0]; }).indexOf(job.stage);
    var inStage = job.p.icon === "layers" ? 42 : job.p.pct;
    var bar = STAGES.map(function (s, n) {
      return '<span class="' + (n < at ? "done" : "") + '" style="flex:' + s[1] + (n === at ? ";--v:" + inStage + "%" : "") + '"><i></i></span>';
    }).join("");
    var keys = STAGES.map(function (s, n) { return '<span class="' + (n === at ? "now" : "") + '" style="flex:' + s[1] + '">' + s[0] + "</span>"; }).join("");
    return '<div class="p-stages' + (big ? " p-bar" : "") + '" role="img" aria-label="' + figure(job.p) + ", in stage " + job.stage + '">' + bar +
      '</div><div class="p-keys" aria-hidden="true">' + keys + "</div>";
  }

  var ADD = {
    a: function (job) {
      if (!job.p) return { rows: "" };
      return { rows: '<div class="meter-row"><span>Done</span><span class="meter' + (job.p.exact ? "" : " est") + '" style="--v:' + job.p.pct +
        '%"><i></i></span><span class="num">' + figure(job.p) + "</span></div>" + src(job.p) };
    },
    b: function (job) {
      if (!job.p) return { rows: "" };
      return { meta: '<span><span class="p-word">' + figure(job.p) + "</span> by " + job.p.short + "</span>" };
    },
    c: function (job) {
      if (!job.p) return { rows: "" };
      return { rows: stageBar(job) + src({ icon: job.p.icon, src: figure(job.p) + ": " + job.p.src }) };
    }
  };

  function card(job, opt) {
    var add = ADD[opt](job);
    var time = job.usual ? job.time + " of usually " + job.usual : job.time + ", first run";
    return '<figure class="p-fig"><figcaption>' + job.says + '</figcaption><article class="job-card">' +
      '<span class="st" data-state="running" role="img" aria-label="Running">' + i("loader-circle", "l") + "</span>" +
      '<div class="job-main"><a class="job-name" href="#page-' + opt + '">' + job.project + " <span>/</span> " + job.job + "</a>" +
      '<span class="meta"><span class="branch">' + i("git-branch", "s") + "<span>" + job.branch + '</span></span><span class="job-id">' + job.id + "</span></span>" +
      '<span class="meta"><span>' + job.stage + "</span>" + (add.meta || "") + '<span class="num">' + time + "</span></span>" +
      '<div class="meter-row"><span>Cores</span><span class="meter" style="--v:' + job.cpu + '%"><i></i></span><span class="num">' + job.cores + "</span></div>" +
      (add.rows || "") + '</div><div class="job-side"><button class="icon-btn bare" type="button" aria-label="Job actions">' + i("ellipsis") + "</button></div></article></figure>";
  }
  document.querySelectorAll("[data-cards]").forEach(function (box) {
    var only = box.getAttribute("data-only");
    box.innerHTML = JOBS.filter(function (job, n) { return !only || only.split(",").indexOf(String(n)) >= 0; })
      .map(function (job) { return card(job, box.getAttribute("data-cards")); }).join("");
  });

  // <div data-page="a">: the cargo job's page, header and what the option adds above Stages.
  document.querySelectorAll("[data-page]").forEach(function (box) {
    var opt = box.getAttribute("data-page"), job = JOBS[2], p = job.p;
    var clause = opt === "b" ? '<span><span class="p-word">' + figure(p) + "</span>, " + p.src + "</span>" : "";
    var panel = opt === "a"
      ? '<section class="panel"><header class="panel-head"><h3>' + i("list-checks", "s") + 'Progress</h3><span class="panel-note">an estimate</span></header><div class="panel-body">' +
        '<p class="p-big"><b>' + figure(p) + '</b><span class="t2">136 of 340 tests</span></p><span class="meter est p-bar" style="--v:' + p.pct + '%"><i></i></span>' +
        '<p class="p-why">cargo prints one line per test. The last pass of this job and command ran 340, so 136 seen is about 40%. A suite that grew or shrank moves the figure; it never says 100% while the job runs.</p></div></section>'
      : opt === "c"
        ? '<section class="panel"><header class="panel-head"><h3>' + i("layers", "s") + 'Progress</h3><span class="panel-note">' + figure(p) + ", an estimate</span></header><div class=\"panel-body\">" +
          stageBar(job, true) + '<p class="p-why">Each part is a stage at its usual length over 5 runs. The current one fills by the tests seen: 136 of the 340 its last pass ran.</p></div></section>'
        : "";
    box.innerHTML = '<div class="jp"><header class="jp-head"><span class="st big" data-state="running">' + i("loader-circle", "l") + "<span>Running</span></span>" +
      "<h1>" + job.project + " <span>/</span> " + job.job + "</h1>" +
      '<p class="meta"><span class="branch">' + i("git-branch", "s") + "<span>" + job.branch + '</span></span><span class="job-id">' + job.id + "</span><span>" + i("server", "s") +
      "build-1</span><span>command</span>" + clause + '<span class="num">' + job.time + " of usually " + job.usual + "</span></p></header>" + panel +
      '<p class="as-today">Stages, Tests and the live log, as today.</p></div>';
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
