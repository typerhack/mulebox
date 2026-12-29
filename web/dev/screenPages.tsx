// Writes each screen a server answers with by itself (src/features/screens/served.tsx) as one HTML file
// that holds all it needs, app/screens/<name>.html: the stylesheet is in it, with the tokens from
// tokens.css. mulebox/dashboard/screens.py sends them and allows that one stylesheet by its hash, as the
// page's security policy takes no other inline style. theme.js, where it is let through, applies the
// viewer's theme; without it the system's. In the dev server they are at /app/screens/<name>.html.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import type { Plugin } from "vitest/config";

import { SERVED } from "../src/features/screens/served.tsx";

const SHEETS = ["../docs/design-system/tokens.css", "src/styles/screen-page.css", "src/styles/screen.css"];
// `web`: this folder, where npm runs everything.
const styles = (web: string) => SHEETS.map((path) => readFileSync(join(web, path), "utf-8")).join("\n")
  .replace(/\/\*[\s\S]*?\*\//g, "").replace(/\s*\n\s*/g, "\n").trim();

export function screenPage(name: string, web = process.cwd()): string {
  const { title, again, screen } = SERVED[name];
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">${again ? `\n<meta http-equiv="refresh" content="${again}">` : ""}
<title>${title} - mulebox</title>
<link rel="icon" href="/app/icons/e.svg" type="image/svg+xml">
<script src="/app/theme.js"></script>
<style>${styles(web)}</style>
</head>
<body>${renderToStaticMarkup(screen)}</body>
</html>
`;
}

const SAMPLE: Record<string, string> = { s: "120", wait: "2m", at: "14:32:10 UTC" };  // for the dev server alone

export function screenPagesPlugin(): Plugin {
  let web = "";
  return {
    name: "mulebox-screen-pages",
    configResolved: (config) => { web = config.root; },
    generateBundle() {
      for (const name of Object.keys(SERVED)) this.emitFile({ type: "asset", fileName: `screens/${name}.html`, source: screenPage(name, web) });
    },
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const name = /^\/app\/screens\/([a-z-]+)\.html/.exec(req.url ?? "")?.[1];
        if (!name || !SERVED[name]) return next();
        res.setHeader("Content-Type", "text/html; charset=utf-8");
        res.end(screenPage(name, web).replace(/\{\{(\w+)\}\}/g, (_, slot: string) => SAMPLE[slot] ?? ""));
      });
    },
  };
}
