// Puts the loading page (src/features/loading/LoadingPage.tsx) into index.html's #root, at build
// time and in the dev server.

import { renderToStaticMarkup } from "react-dom/server";
import type { Plugin } from "vitest/config";

import { LoadingPage } from "../src/features/loading/LoadingPage.tsx";
import { loginMarks } from "./loginMarks.ts";

export const loadingPage = (): string => renderToStaticMarkup(<LoadingPage marks={loginMarks()} />);

export function loadingPagePlugin(): Plugin {
  return { name: "mulebox-loading-page", transformIndexHtml: (html) => html.replace("<!--loading-->", () => loadingPage()) };
}
