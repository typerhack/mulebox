// The page before its script: what the build puts into index.html, and the compressed copies.

import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { brotliDecompressSync, gunzipSync } from "node:zlib";
import { expect, it } from "vitest";

import { loadingPage } from "../../../dev/loadingPage";
import { precompress } from "../../../dev/precompress";

it("says that it loads, and holds nothing the page's security policy refuses", () => {
  expect(readFileSync("index.html", "utf-8")).toContain('<div id="root"><!--loading--></div>');
  const page = document.createElement("div");
  page.innerHTML = loadingPage();
  expect(page.querySelector("[role=status]")?.textContent).toBe("Loading");
  expect(page.textContent).toContain("Loading the dashboard");
  expect([...page.querySelectorAll("section")].map((box) => box.getAttribute("aria-label")))
    .toEqual(["CPU", "Memory", "Disk", "Machines", "Jobs"]);
  expect(page.querySelectorAll("script, style, [style], a, button")).toHaveLength(0);
});

it("puts a compressed copy beside each text file and leaves the others", () => {
  const folder = mkdtempSync(join(tmpdir(), "mulebox-build-"));
  try {
    mkdirSync(join(folder, "assets"));
    const script = "const jobs = 1;\n".repeat(200);
    writeFileSync(join(folder, "assets", "index-abc.js"), script);
    for (const name of ["theme.js", "a.woff2", "index.html"]) writeFileSync(join(folder, name), "x");
    expect(precompress(folder)).toEqual([join("assets", "index-abc.js"), "theme.js"]);
    const copy = (end: string) => readFileSync(join(folder, "assets", `index-abc.js${end}`));
    expect(brotliDecompressSync(copy(".br")).toString()).toBe(script);
    expect(gunzipSync(copy(".gz")).toString()).toBe(script);
  } finally { rmSync(folder, { recursive: true }); }
});
