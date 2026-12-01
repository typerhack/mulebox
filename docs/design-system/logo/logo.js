// The logo and favicon mockups of 2026-12-01. Loaded after logo-marks.js (the shapes) and
// before ../mockups-2026-11-13.js, which switches the theme. Draws every mark the pages ask
// for with data-mark or data-fav, each option's detail from the table below, and context.html.
(function () {
  "use strict";
  var MARKS = {};
  window.LOGO_MARKS.forEach(function (m) { MARKS[m.key] = m; });
  // What Fable suggests, and what each option gains and costs.
  var NOTES = {
    a: { good: "The most character: it is a face, and nobody else has it. The two eyes are a node's two slots, one busy.",
         cost: "It is a mascot, on a page built as an instrument. Without its name beside it, it can be read as a cat or a rabbit.",
         small: "At 16 px the ears and the two eyes hold; the teal eye is a 3 px square." },
    b: { pick: "Fable suggests: the mark and the favicon",
         good: "It is the first letter of the name and the idea of the product in one shape: something carries a load. Three stems and a block, all on whole pixels, so it is as sharp at 16 px as at 180.",
         cost: "The plainest of the four. Read fast, it is an m with a bar over it.",
         small: "At 16 px: stems of 2 px, a block of 6 by 4 px, 2 px of air between them." },
    c: { good: "The closest to the Gauge system: the dashboard's own meter, bent into a mule's shoe, with the nail holes as its ticks.",
         cost: "The shoe is only seen from about 48 px up. Smaller, it is a round gauge, which many monitoring tools use.",
         small: "At 16 px the nail holes are left out; the favicon is drawn larger, and the ring and the 4 px block inside hold." },
    d: { good: "The only one that shows a mule, drawn with the round strokes of the dashboard's icons, so it sits among them.",
         cost: "The weakest at 16 px: an animal needs more lines than a tab icon has room for. Its favicon is a redrawn, heavier version with one ear and no tail.",
         small: "At 16 px the load and the legs hold; the head is a few pixels and takes a second look." }
  };
  var ICONS = {
    list: '<path d="M3 5h.01"/><path d="M3 12h.01"/><path d="M3 19h.01"/><path d="M8 5h13"/><path d="M8 12h13"/><path d="M8 19h13"/>',
    server: '<rect width="20" height="8" x="2" y="2" rx="2" ry="2"/><rect width="20" height="8" x="2" y="14" rx="2" ry="2"/><line x1="6" x2="6.01" y1="6" y2="6"/><line x1="6" x2="6.01" y1="18" y2="18"/>',
    drive: '<line x1="22" x2="2" y1="12" y2="12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" x2="6.01" y1="16" y2="16"/><line x1="10" x2="10.01" y1="16" y2="16"/>',
    history: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    chart: '<path d="M3 3v16a2 2 0 0 0 2 2h16"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    cpu: '<rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/>',
    radio: '<path d="M16.247 7.761a6 6 0 0 1 0 8.478"/><path d="M19.075 4.933a10 10 0 0 1 0 14.134"/><path d="M4.925 19.067a10 10 0 0 1 0-14.134"/><path d="M7.753 16.239a6 6 0 0 1 0-8.478"/><circle cx="12" cy="12" r="2"/>',
    x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>'
  };
  function icon(name, cls) { return '<svg class="i ' + (cls || "") + '" viewBox="0 0 24 24" aria-hidden="true">' + ICONS[name] + "</svg>"; }
  function svg(key, part, size) {
    var px = size ? ' width="' + size + '" height="' + size + '"' : "";
    return '<svg class="lg" viewBox="0 0 32 32"' + px + ' role="img" aria-label="mulebox mark, option ' + key.toUpperCase() + '">' + MARKS[key][part] + "</svg>";
  }
  function lockup(key, cls) { return '<span class="lockup ' + (cls || "") + '">' + svg(key, "mark") + '<span class="word">mulebox</span></span>'; }

  function detail(m) {
    var n = NOTES[m.key], up = m.key.toUpperCase();
    function ctx(theme) {
      return '<figure class="ctx"><iframe src="context.html?opt=' + m.key + "&theme=" + theme + '" title="Option ' + up + " in a browser, " + theme + ' theme" loading="lazy"></iframe>' +
        "<figcaption>The favicon at 16, 32 and 48 px, a browser's tabs and the dashboard's header, " + theme + " theme.</figcaption></figure>";
    }
    return '<section class="case" id="option-' + m.key + '"><h2><span>' + up + ". " + m.name + "</span>" + (n.pick ? '<span class="pick-tag">' + n.pick + "</span>" : "") + "</h2><p>" + m.idea + "</p>" +
      '<div class="sheet"><figure><div class="plate mark">' + svg(m.key, "mark") + "</div><figcaption>The mark alone.</figcaption></figure>" +
      '<figure><div class="plate">' + lockup(m.key) + "</div><figcaption>With the name, in the dashboard's own type.</figcaption></figure>" +
      '<figure><div class="plate"><span class="touch">' + svg(m.key, "mark") + "</span></div><figcaption>App icon, 180 px.</figcaption></figure></div>" +
      '<div class="ctxs">' + ctx("dark") + ctx("light") + "</div>" +
      '<p class="why"><b>For it.</b> ' + n.good + " <b>Against it.</b> " + n.cost + " <b>Small.</b> " + n.small + "</p>" +
      '<p class="files">Files: <code>option-' + m.key + ".svg</code> (the mark), <code>option-" + m.key + "-favicon.svg</code> (the favicon" +
      (m.mark === m.favicon ? ", the same drawing" : ", a simpler drawing") + ").</p></section>";
  }

  function context(root) {
    var q = location.search, key = (/[?&]opt=([a-d])/.exec(q) || [0, "b"])[1], theme = (/[?&]theme=(light|dark)/.exec(q) || [0, "dark"])[1];
    document.documentElement.setAttribute("data-theme", theme);
    var views = [["list", "Queue"], ["server", "Machines"], ["drive", "Storage"], ["history", "History"], ["chart", "Statistics"], ["cpu", "Usage"]];
    root.innerHTML = '<div class="cx-sizes">' + [16, 32, 48].map(function (s) { return "<span>" + svg(key, "favicon", s) + s + "</span>"; }).join("") +
      "<p>The favicon on a tab bar</p></div>" +
      '<div class="btabs"><div class="tab on">' + svg(key, "favicon", 16) + "<span>mulebox</span>" + icon("x", "s") + "</div>" +
      '<div class="tab"><i class="other"></i><span>example-app: pull requests</span>' + icon("x", "s") + "</div></div>" +
      '<div class="addr"><span>build-1:8080</span></div>' +
      '<div class="head"><span class="brand">' + svg(key, "mark") + '<span>mulebox</span></span><span class="ver">1.56.0</span><nav aria-label="Views">' +
      views.map(function (v, n) { return '<a href="#"' + (n ? "" : ' aria-current="page"') + ">" + icon(v[0]) + "<span>" + v[1] + "</span></a>"; }).join("") +
      '</nav><div class="side"><span>' + icon("radio") + "Live</span></div></div>";
  }

  var cx = document.querySelector("[data-context]");
  if (cx) { context(cx); return; }
  var theme = /[?&]theme=(light|dark)/.exec(location.search);
  if (theme) document.documentElement.setAttribute("data-theme", theme[1]);
  var details = document.querySelector("[data-details]");
  if (details) details.innerHTML = window.LOGO_MARKS.map(detail).join("");
  document.querySelectorAll("[data-mark]").forEach(function (el) { el.outerHTML = svg(el.getAttribute("data-mark"), "mark"); });
  document.querySelectorAll("[data-fav]").forEach(function (el) { el.outerHTML = svg(el.getAttribute("data-fav"), "favicon", el.getAttribute("data-size")); });
  document.querySelectorAll("[data-lockup]").forEach(function (el) { el.outerHTML = lockup(el.getAttribute("data-lockup"), "small"); });
  // The theme switch reaches the page; each framed context keeps the theme its caption names.
})();
