// Build: static files into the Python package (mulebox/dashboard/app/), which the dashboard's
// aiohttp server serves under /app/, so a node needs no Node. Dev: `npm run dev`
// against a stand-in API with made-up data (dev/mock.ts), or, with MULEBOX_DASHBOARD set to a
// dashboard's address, against that dashboard through a proxy.

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";

import { defineConfig, type Plugin } from "vitest/config";

import { loadingPagePlugin } from "./dev/loadingPage.tsx";
import { loginMarksPlugin } from "./dev/loginMarks.ts";
import { awayOnPage } from "./dev/away.ts";
import { logoOnPage } from "./dev/logo.ts";
import { mockApi } from "./dev/mock.ts";
import { precompressPlugin } from "./dev/precompress.ts";
import { screenPagesPlugin } from "./dev/screenPages.tsx";

const dashboard = process.env.MULEBOX_DASHBOARD;
const PROXIED = ["/api", "/healthz", "/login", "/logout", "/seen"];

// The sign-in page loads before a session exists, so the server lets its stylesheet, theme.js
// and the fonts through by fixed names (mulebox/dashboard/login.py, PUBLIC_PATHS): `login.css`
// and `fonts/<name>.woff2`. Everything else keeps a hash in its name.
function assetName(info: { names?: string[] }): string {
  const name = info.names?.[0] ?? "";
  if (name === "login.css") return "login.css";
  if (name.endsWith(".woff2")) return "fonts/[name][extname]";
  return "assets/[name]-[hash][extname]";
}

// The tab and home-screen icons carry the release in their address (`icons/e.svg?v=1.57.2`), so
// a browser never reuses an icon it fetched from an earlier release: Chrome remembers an icon that
// failed and stops asking for it, and 1.57.0 shipped four that failed.
const VERSION = readFileSync(new URL("../VERSION", import.meta.url), "utf-8").trim();
function versionedIcons(): Plugin {
  return {
    name: "mulebox-versioned-icons",
    transformIndexHtml: (html) => html.replace(/(icons\/[a-e](?:-180\.png|\.svg))"/g, `$1?v=${VERSION}"`),
  };
}

export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss(), versionedIcons(), loginMarksPlugin(), loadingPagePlugin(), screenPagesPlugin(), precompressPlugin(), ...(dashboard ? [] : [logoOnPage(), awayOnPage(), mockApi()])],
  build: {
    outDir: "../mulebox/dashboard/app",
    emptyOutDir: true,
    // The page's security policy allows images and fonts from this origin only, never data: URLs.
    assetsInlineLimit: 0,
    rollupOptions: {
      input: { index: "index.html", login: "login.html" },
      output: { assetFileNames: assetName },
    },
  },
  server: {
    fs: { allow: [".."] },  // tokens.css is imported from docs/design-system/
    proxy: dashboard ? Object.fromEntries(PROXIED.map((path) => [path, { target: dashboard, changeOrigin: true }])) : undefined,
  },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}", "scripts/*.test.mjs"], setupFiles: ["src/lib/settingsReset.testing.ts"] },
});
