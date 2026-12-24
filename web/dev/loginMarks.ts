// The sign-in page's marks (login.html): every logo's drawing, put in at build time from
// lib/logos.ts, as the page runs none of the app. public/theme.js names the viewer's logo on
// <html> and src/login/login.css shows that one; with no script or no choice, the default.

import type { Plugin } from "vitest/config";

import { DEFAULT_LOGO, LOGOS } from "../src/lib/logos.ts";

export const loginMarks = (): string => LOGOS.map(({ key, mark }) =>
  `<svg class="logo${key === DEFAULT_LOGO ? " logo-default" : ""}" data-mark="${key}" viewBox="0 0 32 32" aria-hidden="true">${mark.replaceAll("{id}", `mark-${key}`)}</svg>`).join("");

export function loginMarksPlugin(): Plugin {
  return { name: "mulebox-login-marks", transformIndexHtml: (html) => html.replace("<!--marks-->", loginMarks()) };
}
