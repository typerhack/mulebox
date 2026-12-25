// The logo of every browser, for the stand-in API: MULEBOX_MOCK_LOGO is a letter (none is picked
// without it) or `fails`. The dev server writes it on the page as the real one does.

import type { Plugin } from "vite";

const WHICH = process.env.MULEBOX_MOCK_LOGO ?? "";
let picked = /^[a-e]$/.test(WHICH) ? { logo: WHICH, at: Date.now() / 1000 } : null;

export const logoPicked = () => picked;
export function logoPost(said: { logo?: string }) {
  if (WHICH === "fails" || !said.logo) return "the coordinator does not answer\n";
  return (picked = { logo: said.logo, at: Date.now() / 1000 });
}

export const logoOnPage = (): Plugin => ({
  name: "node-logo", apply: "serve",
  transformIndexHtml: (html) => (picked ? html.replace('<html lang="en">', `<html lang="en" data-node-logo="${picked.logo}" data-node-logo-at="${picked.at}">`) : html),
});
