// Applies the chosen theme and meter style before the first paint. A classic script on
// purpose: a module would run after the page is shown and the theme would flash, and the
// page's security policy allows no inline script. `data-mode` is the theme choice (system,
// light or dark), `data-theme` what that gives now, `data-paint` the meter style it gives
// (auto is Rainbow in light and Gauge in dark). It also points the tab and home-screen icons,
// whose links come before this script, at the chosen logo, and names it in `data-logo` for the
// sign-in page, which loads this file too. The logo is the node's, which the server writes on
// <html> as `data-node-logo` once one was picked; until then it is the one this browser kept from
// before 1.192, when each had its own. src/lib/prefs.ts holds the switches.
(function () {
  var mode = null, meters = null, logo = null;
  try {
    mode = localStorage.getItem("mulebox-theme");
    meters = localStorage.getItem("mulebox-meters");
    logo = localStorage.getItem("mulebox-logo");
  } catch (error) { mode = null; }
  if (mode !== "light" && mode !== "dark") mode = "system";
  var light = mode === "light" ||
    (mode === "system" && window.matchMedia("(prefers-color-scheme: light)").matches);
  var root = document.documentElement, picked = root.dataset.nodeLogo;
  if (picked) {
    logo = picked;
    try { localStorage.removeItem("mulebox-logo"); } catch (error) { /* private mode */ }
  }
  root.dataset.mode = mode;
  root.dataset.theme = light ? "light" : "dark";
  root.dataset.paint = meters === "gauge" || meters === "rainbow" ? meters : light ? "rainbow" : "gauge";
  if (/^[a-e]$/.test(logo || "")) {  // only a choice other than the default is kept
    root.dataset.logo = logo;
    var links = document.querySelectorAll('link[rel="icon"], link[rel="apple-touch-icon"]');
    for (var i = 0; i < links.length; i++) {
      var fresh = links[i].cloneNode(false);  // a new link: browsers ignore a changed href
      fresh.setAttribute("href", links[i].getAttribute("href").replace(/[a-e](-180\.png|\.svg)(\?v=[\w.]+)?$/, logo + "$1$2"));
      links[i].parentNode.replaceChild(fresh, links[i]);
    }
  }
})();
