// The sign-in page's logo and tab icon, and the same script on the dashboard's own page.

import { readFileSync } from "node:fs";
import { afterEach, expect, it } from "vitest";

import { loginMarks } from "../../dev/loginMarks";
import { LOGO_KEYS } from "../lib/logos";

const file = (path: string) => readFileSync(path, "utf-8");
const root = document.documentElement;

function load(page: string, logo?: string) {
  if (logo) localStorage.setItem("mulebox-logo", logo);
  document.head.innerHTML = file(page).match(/<link rel="(?:icon|apple-touch-icon)"[^>]*>/g)!.join("")
    .replace(/(icons\/[^"]+)/g, "$1?v=1.2.3");
  window.matchMedia ??= (() => ({ matches: false })) as unknown as typeof window.matchMedia;
  new Function(file("public/theme.js"))();
  return [...document.head.querySelectorAll("link")].map((link) => link.getAttribute("href"));
}

afterEach(() => { localStorage.clear(); delete root.dataset.logo; delete root.dataset.nodeLogo; document.head.innerHTML = ""; });

it.each(["login.html", "index.html"])("%s shows the chosen logo in the tab after a load", (page) => {
  expect(load(page)).toEqual(["/icons/e.svg?v=1.2.3", "/icons/e-180.png?v=1.2.3"]);
  expect(root.dataset.logo).toBeUndefined();
  for (const key of LOGO_KEYS) {
    expect(load(page, key)).toEqual([`/icons/${key}.svg?v=1.2.3`, `/icons/${key}-180.png?v=1.2.3`]);
    expect(root.dataset.logo).toBe(key);
  }
  delete root.dataset.logo;
  expect(load(page, "x")).toEqual(["/icons/e.svg?v=1.2.3", "/icons/e-180.png?v=1.2.3"]);
});

it("shows the node's logo before the first paint and drops this browser's own", () => {
  root.dataset.nodeLogo = "c";
  expect(load("index.html", "a")).toEqual(["/icons/c.svg?v=1.2.3", "/icons/c-180.png?v=1.2.3"]);
  expect([root.dataset.logo, localStorage.getItem("mulebox-logo")]).toEqual(["c", null]);
});

it("carries every mark, one the default, and a rule that shows each", () => {
  const body = document.createElement("div");
  body.innerHTML = loginMarks();
  expect([...body.querySelectorAll("svg")].map((svg) => svg.dataset.mark)).toEqual(LOGO_KEYS);
  expect(body.querySelectorAll(".logo-default")).toHaveLength(1);
  const css = file("src/styles/logo-mark.css");
  for (const key of LOGO_KEYS) expect(css).toContain(`:root[data-logo="${key}"] svg.logo[data-mark="${key}"]`);
});
