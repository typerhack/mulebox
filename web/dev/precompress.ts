// Writes a compressed copy beside every text file of the build (M33.19): `.br` for a browser that
// takes Brotli (over HTTPS or on localhost, so through the SSH tunnel) and `.gz` for the rest. The
// dashboard's server sends a file's copy by itself where the browser takes it (aiohttp's
// FileResponse), so a node compresses nothing while it serves. Fonts and PNGs are compressed already.

import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { brotliCompressSync, gzipSync } from "node:zlib";

import type { Plugin } from "vitest/config";

const TEXT = /\.(?:js|css|svg)$/;

export function precompress(folder: string): string[] {
  const names = readdirSync(folder, { recursive: true, encoding: "utf8" }).filter((name) => TEXT.test(name)).sort();
  for (const name of names) {
    const path = join(folder, name), body = readFileSync(path);
    writeFileSync(`${path}.br`, brotliCompressSync(body));  // its default is the strongest level, 11
    writeFileSync(`${path}.gz`, gzipSync(body, { level: 9 }));
  }
  return names;
}

export function precompressPlugin(): Plugin {
  let out = "";
  return {
    name: "mulebox-precompress", apply: "build",
    configResolved: (config) => { out = join(config.root, config.build.outDir); },
    closeBundle: () => { precompress(out); },
  };
}
