// The "kept files on the dashboard" mockups of 2026-12-01 (M14.17). Loaded before
// ../mockups-2026-11-13.js, which draws the other icons and switches the theme. This file holds
// the example jobs and their kept files once, draws each option's finished rows, job page and
// other situations from them, and answers the few clicks. Nothing is saved or sent anywhere.
// Icons: Lucide (ISC), outline, the paths of the lucide-react version the dashboard uses.
(function () {
  "use strict";
  var ICONS = {
    "paperclip": "<path d=\"m16 6-8.414 8.586a2 2 0 0 0 2.829 2.829l8.414-8.586a4 4 0 1 0-5.657-5.657l-8.379 8.551a6 6 0 1 0 8.485 8.485l8.379-8.551\"/>",
    "file": "<path d=\"M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z\"/><path d=\"M14 2v5a1 1 0 0 0 1 1h5\"/>",
    "image": "<rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\" ry=\"2\"/><circle cx=\"9\" cy=\"9\" r=\"2\"/><path d=\"m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21\"/>",
    "file-archive": "<path d=\"M13.659 22H18a2 2 0 0 0 2-2V8a2.4 2.4 0 0 0-.706-1.706l-3.588-3.588A2.4 2.4 0 0 0 14 2H6a2 2 0 0 0-2 2v11.5\"/><path d=\"M14 2v5a1 1 0 0 0 1 1h5\"/><path d=\"M8 12v-1\"/><path d=\"M8 18v-2\"/><path d=\"M8 7V6\"/><circle cx=\"8\" cy=\"20\" r=\"2\"/>",
    "link-2": "<path d=\"M9 17H7A5 5 0 0 1 7 7h2\"/><path d=\"M15 7h2a5 5 0 1 1 0 10h-2\"/><line x1=\"8\" x2=\"16\" y1=\"12\" y2=\"12\"/>",
    "calendar-clock": "<path d=\"M16 14v2.2l1.6 1\"/><path d=\"M16 2v3\"/><path d=\"M21 7.338V5a2 2 0 00-2-2H5a2 2 0 00-2 2v14a2 2 0 002 2h2.338\"/><path d=\"M3 9h5.859\"/><path d=\"M8 2v3\"/><circle cx=\"16\" cy=\"16\" r=\"6\"/>",
    "package": "<path d=\"M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z\"/><path d=\"M12 22V12\"/><polyline points=\"3.29 7 12 12 20.71 7\"/><path d=\"m7.5 4.27 9 5.15\"/>",
    "file-text": "<path d=\"M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z\"/><path d=\"M14 2v5a1 1 0 0 0 1 1h5\"/><path d=\"M10 9H8\"/><path d=\"M16 13H8\"/><path d=\"M16 17H8\"/>",
    "folder": "<path d=\"M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z\"/>",
    "circle-dashed": "<path d=\"M10.1 2.182a10 10 0 0 1 3.8 0\"/><path d=\"M13.9 21.818a10 10 0 0 1-3.8 0\"/><path d=\"M17.609 3.721a10 10 0 0 1 2.69 2.7\"/><path d=\"M2.182 13.9a10 10 0 0 1 0-3.8\"/><path d=\"M20.279 17.609a10 10 0 0 1-2.7 2.69\"/><path d=\"M21.818 10.1a10 10 0 0 1 0 3.8\"/><path d=\"M3.721 6.391a10 10 0 0 1 2.7-2.69\"/><path d=\"M6.391 20.279a10 10 0 0 1-2.69-2.7\"/>",
    "external-link": "<path d=\"M15 3h6v6\"/><path d=\"M10 14 21 3\"/><path d=\"M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6\"/>",
    "folder-open": "<path d=\"m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H18a2 2 0 0 1 2 2v2\"/>",
    "file-x": "<path d=\"M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z\"/><path d=\"M14 2v5a1 1 0 0 0 1 1h5\"/><path d=\"m14.5 12.5-5 5\"/><path d=\"m9.5 12.5 5 5\"/>",
    "hard-drive": "<line x1=\"22\" x2=\"2\" y1=\"12\" y2=\"12\"/><path d=\"M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z\"/><line x1=\"6\" x2=\"6.01\" y1=\"16\" y2=\"16\"/><line x1=\"10\" x2=\"10.01\" y1=\"16\" y2=\"16\"/>",
    "list-checks": "<path d=\"M13 5h8\"/><path d=\"M13 12h8\"/><path d=\"M13 19h8\"/><path d=\"m3 17 2 2 4-4\"/><path d=\"m3 7 2 2 4-4\"/>",
    "octagon-alert": "<path d=\"M12 16h.01\"/><path d=\"M12 8v4\"/><path d=\"M15.312 2a2 2 0 0 1 1.414.586l4.688 4.688A2 2 0 0 1 22 8.688v6.624a2 2 0 0 1-.586 1.414l-4.688 4.688a2 2 0 0 1-1.414.586H8.688a2 2 0 0 1-1.414-.586l-4.688-4.688A2 2 0 0 1 2 15.312V8.688a2 2 0 0 1 .586-1.414l4.688-4.688A2 2 0 0 1 8.688 2z\"/>"
  };
  var theme = /[?&]theme=(light|dark)/.exec(location.search);
  if (theme) document.documentElement.setAttribute("data-theme", theme[1]);
  window.addEventListener("load", function () {   // for the width check of the mockups
    setTimeout(function () { document.documentElement.setAttribute("data-wide", String(document.documentElement.scrollWidth - window.innerWidth)); }, 300);
  });
  var show = /[?&]show=([a-z]+)/.exec(location.search);
  if (show) document.querySelectorAll(".doc > header, .case:not(#" + show[1] + "), .notes, .foot").forEach(function (el) { el.hidden = true; });

  // A finished job's row has `keep` (the entries asked for) and `files`: `count`, `bytes`,
  // `left_out` ("path: why", at most 50) and `left_out_count` (coordinator/files.py). The pack
  // stays `files_days` (7) after the job. `per` (files and size an entry) and `tree` are NOT in
  // the row today: options B and C say where they need them.
  var JOBS = {
    e2e: { id: "01JD3K7P", project: "example-app", job: "e2e", branch: "fix/cart-total", os: "macOS", node: "build-1", state: "failed", word: "Failed", ran: "6m 12s", exit: 1, ended: "14:07:31",
      count: 23, size: "187.3 MB", until: "8 Dec, 14:07", left: "6 days left",
      keep: [["playwright-report/", 9, "6.4 MB"], ["test-results/**/*.png", 12, "3.1 MB"], ["test-results/**/trace.zip", 2, "177.8 MB"], ["coverage/lcov.info", 0, ""], ["test-results/latest", 0, ""]],
      out: [["test-results/cart-total-chromium/trace.zip", "past keep_files_max (200.0 MB)", "cap", "test-results/**/trace.zip"], ["coverage/lcov.info", "matches nothing", "none", "coverage/lcov.info"], ["test-results/latest", "is a link, not followed", "link", "test-results/latest"]],
      outSay: "1 past the 200.0 MB cap, 1 entry matched nothing, 1 link" },
    unit: { id: "01JD3K2B", project: "example-api", job: "unit", branch: "main", os: "Linux", node: "build-2", state: "passed", word: "Passed", ran: "1m 48s", exit: 0, ended: "13:52:10",
      count: 2, size: "1.2 MB", until: "8 Dec, 13:52", left: "6 days left", keep: [["coverage/", 2, "1.2 MB"]], out: [] },
    build: { id: "01JD3JX4", project: "example-site", job: "build", branch: "chore/deps", os: "macOS", node: "mac-1", state: "passed", word: "Passed", ran: "2m 03s", exit: 0, ended: "13:40:02" },
    none: { id: "01JD3JQ9", project: "example-shop", job: "integration", branch: "feature/gift-cards", os: "Linux", node: "build-1", state: "failed", word: "Failed", ran: "48s", exit: 2, ended: "13:31:44",
      count: 0, size: "0 B", keep: [["reports/junit.xml", 0, ""], ["screenshots/", 0, ""]], out: [["reports/junit.xml", "matches nothing", "none", "reports/junit.xml"], ["screenshots/", "matches nothing", "none", "screenshots/"]],
      outSay: "both entries matched nothing" },
    gone: { id: "01JCQ8M3", project: "example-app", job: "e2e", branch: "main", state: "failed", word: "Failed", exit: 1, count: 31, size: "164.0 MB", goneOn: "29 Nov", keep: [], out: [], gone: true }
  };
  var LIST = ["e2e", "unit", "build", "none"];
  var OUT_ICON = { cap: "file-x", none: "circle-dashed", link: "link-2" };
  var seq = 0;

  function i(name, cls) { return '<i data-i="' + name + '"' + (cls ? ' class="' + cls + '"' : "") + "></i>"; }
  function files(n) { return n === 1 ? "1 file" : n + " files"; }
  function state(j, big) { return '<span class="st' + (big ? " big" : "") + '" data-state="' + j.state + '">' + i(j.state === "passed" ? "circle-check" : "circle-x", big ? "l" : "") + "<span>" + j.word + "</span></span>"; }
  function sayAll(j) {   // everything about the kept files in one sentence, for a tooltip
    return files(j.count) + " kept, " + j.size + (j.out.length ? "; " + j.out.length + " left out" : "") + ". Here until " + j.until + ".";
  }
  function download(label) { return '<a class="btn" href="#" data-dl>' + i("download", "s") + "<span>" + (label || "Download all (.tar.gz)") + "</span></a>"; }
  function cmd(j) {
    return '<span class="f-cmd">or on the dev machine <code>mulebox fetch ' + j.id + '</code><button class="icon-btn bare" type="button" aria-label="Copy the command" title="Copy">' + i("copy", "s") + "</button></span>";
  }
  function until(j) {
    if (j.gone) return '<p class="f-until">' + i("calendar-clock", "s") + "<span>Its " + files(j.count) + " (" + j.size + ") were removed on " + j.goneOn + ", 7 days after the job ended (files_days).</span></p>";
    return '<p class="f-until">' + i("calendar-clock", "s") + "<span>Here until <b>" + j.until + "</b>, " + j.left + ". Files stay 7 days after a job (files_days).</span></p>";
  }
  function leftList(j, only) {
    return '<ul class="f-left">' + j.out.filter(function (o) { return !only || o[2] === only; }).map(function (o) {
      return '<li data-tone="' + (o[2] === "cap" ? "warn" : "plain") + '">' + i(OUT_ICON[o[2]], "s") + "<span><code>" + o[0] + "</code> " + o[1] + "</span></li>";
    }).join("") + "</ul>";
  }
  function count(j, opt, open, id) {
    if (!j.count) return "";
    var inner = i("paperclip", "s") + '<span class="num">' + j.count + '</span><span class="w">' + (j.count === 1 ? "file" : "files") + "</span>";
    if (opt !== "c") return '<span class="f-count" title="' + sayAll(j) + '">' + inner + "</span>";
    return '<button class="f-count" type="button" aria-expanded="' + open + '" aria-controls="' + id + '" title="Kept files">' + inner + i("chevron-down", "s") + "</button>";
  }

  // Finished rows, as web/src/features/jobs/DoneList.tsx lays them out.
  document.querySelectorAll("[data-rows]").forEach(function (box) {
    var opt = box.getAttribute("data-rows"), open = box.getAttribute("data-open"), only = box.getAttribute("data-only");
    box.innerHTML = LIST.filter(function (k) { return !only || only.split(",").indexOf(k) >= 0; }).map(function (k) {
      var j = JOBS[k], id = "f" + (++seq), isOpen = k === open, why = "", pop = "";
      if (opt === "b" && j.keep && j.out.length) {
        why = '<span class="d-why" data-tone="' + (j.count ? "warn" : "plain") + '">' + i(j.count ? "file-x" : "circle-dashed", "s") + "<span><b>" + (j.count ? j.out.length + " files left out" : "No files kept") + "</b>: " + j.outSay + "</span></span>";
      }
      if (opt === "c" && j.count) {
        pop = '<div class="float f-pop" id="' + id + '" role="dialog" aria-label="Kept files of ' + j.id + '"' + (isOpen ? "" : " hidden") + '><div class="float-body"><p><b>' + files(j.count) + " kept, " + j.size + ".</b>" +
          (j.out.length ? " " + j.out.length + " left out." : "") + "</p>" + until(j) + '</div><footer class="float-foot">' + download() + '<a class="btn ghost" href="#page">' + i("folder-open", "s") + "Browse the files</a></footer></div>";
      }
      return '<li class="d-row">' + state(j) + '<div class="d-main"><a class="job-name" href="#page">' + j.project + " <span>/</span> " + j.job + '</a><span class="branch">' + i("git-branch", "s") + "<span>" + j.branch +
        '</span></span><span class="job-id">' + j.id + '</span><span class="src">' + i("laptop", "s") + j.os + "</span>" + why + '</div><span class="d-end">' + count(j, opt, isOpen, id) + '<span class="num">' + j.node + '</span><span class="num">' + j.ran + "</span></span>" + pop + "</li>";
    }).join("");
  });

  // Option A: one strip under the header.
  function strip(j, open) {
    var id = "f" + (++seq);
    if (j.gone) return '<div class="strip calm f-strip" role="status">' + i("paperclip") + '<div class="strip-lines"><div class="strip-line"><p><b>Its files are gone.</b> <span>' + files(j.count) + " (" + j.size + ") were removed on " + j.goneOn + ", 7 days after the job ended (files_days).</span></p></div></div></div>";
    if (!j.count) return '<div class="strip calm f-strip" role="status">' + i("paperclip") + '<div class="strip-lines"><div class="strip-line"><p><b>No files kept.</b> <span>The job asked for ' + j.keep.length + " entries; none matched a file.</span></p></div>" + leftList(j) + "</div></div>";
    var more = j.out.length ? ' <button class="f-more" type="button" aria-expanded="' + !!open + '" aria-controls="' + id + '">' + j.out.length + " left out" + i("chevron-down", "s") + "</button>" : "";
    return '<div class="strip calm f-strip" role="status">' + i("paperclip") + '<div class="strip-lines"><div class="strip-line"><p><b>' + files(j.count) + " kept, " + j.size + ".</b> <span>Here until " + j.until + ", " + j.left + ".</span>" + more +
      '</p><span class="acts">' + download() + "</span></div>" + cmd(j) + (j.out.length ? '<div id="' + id + '"' + (open ? "" : " hidden") + ">" + leftList(j) + "</div>" : "") + "</div></div>";
  }
  // Option B: a Files panel, an entry of `keep:` a row.
  function panel(j) {
    var head = '<section class="panel"><header class="panel-head"><h3>' + i("paperclip", "s") + 'Files</h3><span class="panel-note num">' + (j.gone ? "removed " + j.goneOn : j.count ? j.count + " kept, " + j.size : "none kept") + '</span></header><div class="panel-body">';
    if (j.gone) return head + until(j) + "</div></section>";
    var rows = j.keep.map(function (e) {
      var outs = j.out.filter(function (o) { return o[3] === e[0]; });
      var was = outs.map(function (o) {
        return '<dd class="was" data-tone="' + (o[2] === "cap" ? "warn" : "plain") + '">' + i(OUT_ICON[o[2]], "s") + "<span>" + (o[0] === e[0] ? "Kept nothing: it " + o[1] + "." : "Left out, " + o[1] + ": <code>" + o[0] + "</code>. Files go in smallest first.") + "</span></dd>";
      }).join("");
      return "<div><dt>" + e[0] + "</dt><dd>" + (e[1] ? '<b class="num">' + e[1] + "</b> " + (e[1] === 1 ? "file" : "files") + ' <span class="t2 num">' + e[2] + "</span>" : '<span class="t2">nothing</span>') + "</dd>" + was + "</div>";
    }).join("");
    return head + '<dl class="f-entries">' + rows + '</dl><div class="f-foot">' + (j.count ? until(j) + '<div class="f-get">' + download() + cmd(j) + "</div>" : '<p class="f-until">' + i("info", "s") + "<span>Nothing to download. The job's log names each entry as it looked for it.</span></p>") + "</div></div></section>";
  }
  // Option C: the files themselves.
  function node(d, icon, name, size, end, dir) {
    return "<li>" + '<div class="f-node' + (dir ? " dir" : "") + '" style="--d:' + d + '">' + i(icon, "s") + '<span class="name">' + name + '</span><span class="size num">' + size + '</span><span class="end">' + (end || "") + "</span></div></li>";
  }
  function get(name) { return '<a class="icon-btn bare" href="#" aria-label="Download ' + name + '" title="Download">' + i("download", "s") + "</a>"; }
  function browser(j) {
    var head = '<section class="panel"><header class="panel-head"><h3>' + i("paperclip", "s") + 'Files</h3><span class="panel-note num">' + (j.gone ? "removed " + j.goneOn : j.count ? j.count + " kept, " + j.size : "none kept") + '</span></header><div class="panel-body">';
    if (j.gone) return head + until(j) + "</div></section>";
    if (!j.count) return head + '<p class="f-until">' + i("info", "s") + "<span>No files kept: none of the " + j.keep.length + ' entries matched a file.</span></p><p class="f-sub">Left out</p>' + leftList(j) + "</div></section>";
    var tree = j.id !== "01JD3K7P" ? node(0, "folder-open", "coverage/", "2 files, 1.2 MB", "", true) + node(1, "file-text", "index.html", "38.2 KB", '<a class="btn" href="#">' + i("external-link", "s") + "<span>Open</span></a>" + get("index.html")) + node(1, "file", "lcov.info", "1.2 MB", get("lcov.info"))
      : node(0, "folder-open", "playwright-report/", "9 files, 6.4 MB", '<a class="btn" href="#">' + i("external-link", "s") + "<span>Open report</span></a>", true) +
        node(1, "file-text", "index.html", "482.1 KB", get("index.html")) + node(1, "folder", "data/", "8 files, 5.9 MB", i("chevron-right", "s"), true) +
        node(0, "folder-open", "test-results/", "14 files, 180.9 MB", "", true) + node(1, "folder-open", "checkout-chromium/", "5 files, 97.4 MB", "", true) +
        '<li><div class="f-shots" style="--d:2">' + ["test-failed-1.png", "test-failed-2.png", "step-3-cart.png", "step-4-pay.png"].map(function (n) {
          return '<button class="f-shot" type="button" title="Open ' + n + '"><i>' + i("image") + "</i><span>" + n + "</span></button>"; }).join("") + "</div></li>" +
        node(2, "file-archive", "trace.zip", "96.2 MB", get("trace.zip")) + node(1, "folder", "login-chromium/", "9 files, 83.5 MB", i("chevron-right", "s"), true);
    return head + '<div class="f-get">' + download() + cmd(j) + "</div>" + '<ul class="f-tree top-gap" aria-label="Kept files">' + tree + "</ul>" +
      (j.out.length ? '<p class="f-sub">Left out (' + j.out.length + ")</p>" + leftList(j) : "") + '<div class="f-foot">' + until(j) + "</div></div></section>";
  }

  function part(opt, j, open) { return opt === "a" ? strip(j, open) : opt === "b" ? panel(j) : browser(j); }
  document.querySelectorAll("[data-page]").forEach(function (box) {
    var opt = box.getAttribute("data-page"), j = JOBS.e2e, files = part(opt, j, true);
    var log = '<section class="panel"><header class="panel-head"><h3>Log</h3><span class="panel-note">ended ' + j.ended + '</span></header><div class="panel-body"><pre class="log">$ pnpm playwright test\n  2 failed\n    [chromium] checkout.spec.ts:41 pays with a gift card\n    [chromium] cart-total.spec.ts:18 rounds the total\n  61 passed (5.4m)\n\nmulebox: the command failed (exit 1)\nmulebox: keep: coverage/lcov.info matches nothing\nmulebox: keep: test-results/latest is a link, not followed\nmulebox: keep: test-results/cart-total-chromium/trace.zip\n         past keep_files_max (200.0 MB)\nmulebox: 23 files kept (187.3 MB), 3 left out\nmulebox: mulebox fetch ' + j.id + "</pre></div></section>";
    box.innerHTML = '<div class="jp"><a class="crumb" href="index.html">' + i("arrow-left") + 'Back to the queue</a><header class="jp-head"><div class="jp-title">' + state(j, true) + "<h1>" + j.project + " <span>/</span> " + j.job +
      '</h1></div><p class="jp-say" role="status">Finished, exit 1, ended ' + j.ended + '</p><p class="meta"><span class="branch">' + i("git-branch", "s") + "<span>" + j.branch + '</span></span><span class="job-id">' + j.id +
      "</span><span>" + i("laptop", "s") + j.os + "</span><span>" + i("server", "s") + j.node + '</span><span class="num">started 14:01:19</span></p></header>' + (opt === "a" ? files : "") +
      '<div class="jp-split"><div class="jp-left"><p class="as-today">Stages and Tests, as today.</p>' + (opt === "b" ? files : "") + "</div>" + log + "</div>" + (opt === "c" ? files : "") + '<p class="as-today">Job details, as today.</p></div>';
  });
  document.querySelectorAll("[data-bits]").forEach(function (box) {
    var opt = box.getAttribute("data-bits");
    box.innerHTML = [["unit", "a pass with nothing left out"], ["none", "asked for, but nothing matched"], ["gone", "after 7 days: the files are gone, the job stays"]].map(function (b) {
      return '<figure class="fig"><figcaption>' + b[1] + "</figcaption>" + part(opt, JOBS[b[0]], false) + "</figure>";
    }).join("");
  });
  document.querySelectorAll("[data-part]").forEach(function (box) { box.innerHTML = part(box.getAttribute("data-part"), JOBS.e2e, false); });

  // A click opens and closes what a button controls; a download answers in words.
  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[aria-controls]"), dl = event.target.closest("[data-dl]");
    if (opener && opener.hasAttribute("aria-expanded")) {
      var open = opener.getAttribute("aria-expanded") !== "true";
      opener.setAttribute("aria-expanded", String(open));
      document.getElementById(opener.getAttribute("aria-controls")).hidden = !open;
    }
    if (dl) { event.preventDefault(); dl.lastChild.textContent = "A real page would download it"; }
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
