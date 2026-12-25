import { readFileSync } from 'node:fs';

export const repo = 'https://github.com/typerhack/mulebox';
export const base = 'https://typerhack.github.io/mulebox/';
const groups = {
  'Introduction': {
    overview: ['Overview', 'book-open'],
    'getting-started': ['Getting started', 'rocket'],
    setup: ['Installation', 'download'],
    'how-it-works': ['How it works', 'workflow'],
  },
  'Guides': {
    features: ['Features', 'layers'],
    dashboard: ['Dashboard', 'panels-top-left'],
    'desktop-bar': ['Desktop icon', 'monitor'],
    'desktop-bar-linux': ['Icon on Linux', 'app-window'],
    agents: ['Coding agents', 'bot'],
    'github-runners': ['GitHub runners', 'hourglass'],
    away: ['Remote access', 'globe'],
    relay: ['Relay setup', 'network'],
  },
  'Reference': {
    commands: ['Commands', 'terminal'],
    install: ['Node configuration', 'settings'],
    errors: ['Error codes', 'circle-alert'],
    troubleshooting: ['Troubleshooting', 'wrench'],
  },
  'Contributing': {
    development: ['Development', 'code-xml'],
    building: ['Building', 'hammer'],
    releasing: ['Releases', 'package'],
  },
};

export const pages = Object.assign({}, ...Object.values(groups));
export const url = key => key + '.html';
export const files = ['index.html', ...Object.keys(pages).map(url)];
export const address = file => file === 'index.html' ? base : base + file;

function escapeHtml(text) {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;');
}

export function metadata(file, title, description) {
  const name = escapeHtml(title);
  const summary = escapeHtml(description);
  return `<title>${name}</title>
  <meta name="description" content="${summary}">
  <link rel="canonical" href="${address(file)}">
  <meta property="og:type" content="${file === 'index.html' ? 'website' : 'article'}">
  <meta property="og:site_name" content="mulebox">
  <meta property="og:title" content="${name}">
  <meta property="og:description" content="${summary}">
  <meta property="og:url" content="${address(file)}">
  <meta property="og:image" content="${base}og.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="mulebox moves builds and tests from a laptop to a build node over SSH.">
  <meta name="twitter:card" content="summary_large_image">`;
}

export function icon(name) {
  return readFileSync('node_modules/lucide-static/icons/' + name + '.svg', 'utf8')
    .replace('<svg', '<svg aria-hidden="true"');
}

function sidebar(current) {
  return Object.entries(groups).map(([group, entries]) =>
    `<section><strong>${group}</strong>${Object.entries(entries).map(([key, [label, symbol]]) =>
      `<a href="${url(key)}" ${key === current ? 'aria-current="page"' : ''}>
        ${icon(symbol)}${label}</a>`).join('')}</section>`).join('');
}

export const flow = `<figure class="flow" aria-label="How a check reaches a node">
  <div>${icon('laptop')}<strong>Dev machine</strong><code>mulebox check</code></div>
  <span>${icon('arrow-right')}</span>
  <div>${icon('list-ordered')}<strong>Shared queue</strong><small>Coordinator</small></div>
  <span>${icon('arrow-right')}</span>
  <div>${icon('server')}<strong>Build node</strong><small>Linux or macOS</small></div>
</figure>`;

export const themeToggle = `<button type="button" id="theme-toggle" hidden>
  ${icon('monitor')}${icon('sun')}${icon('moon')}
</button>`;

export const footerLogo = `<a href="index.html" aria-label="mulebox home">
  <img width="24" height="24" src="logo.svg" alt="">
</a>`;

export const assets = `<meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <script src="theme.js"></script>
  <link rel="icon" href="logo.svg">
  <link rel="stylesheet" href="tokens.css">
  <link rel="stylesheet" href="fonts.css">
  <link rel="stylesheet" href="style.css">`;

export function layout(key, article, headings, version, description) {
  const title = pages[key][0];
  const next = Object.keys(pages)[Object.keys(pages).indexOf(key) + 1];
  return `<!doctype html>
<html lang="en">
<head>
  ${assets}
  ${metadata(url(key), title + ' · mulebox documentation', description)}
  <script src="docs.js" defer></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header><div class="bar">
  <a class="brand" href="index.html"><img width="32" height="32" src="logo.svg" alt="">mulebox <span>Docs</span></a>
  <button id="search" aria-label="Search documentation">${icon('search')}<span>Search docs</span><kbd>/</kbd></button>
  <div class="utilities">
    <a class="repo" href="${repo}">GitHub ${icon('arrow-up-right')}</a>
    ${themeToggle}
  </div>
  <button id="menu" aria-expanded="false" aria-controls="guides" aria-label="Navigation">${icon('menu')}</button>
</div></header>
<div class="columns">
  <nav id="guides" aria-label="Documentation">${sidebar(key)}
    <a href="${repo}/blob/main/docs/phases.md">${icon('map')}Roadmap</a>
    <small>mulebox v${version}</small>
  </nav>
  <main id="main">
    <article>${article}</article>
    <footer>${footerLogo}
    <a href="${repo}/blob/main/docs/${key}.md">View source ${icon('arrow-up-right')}</a>
    ${next ? `<a href="${url(next)}">${pages[next][0]} ${icon('arrow-right')}</a>` : ''}</footer>
  </main>
  <nav class="toc" aria-label="On this page">
    ${headings.length ? '<strong>On this page</strong>' : ''}
    ${headings.map(h => `<a class="${h.localName}" href="#${h.id}">${h.innerHTML}</a>`).join('')}
  </nav>
</div>
<dialog aria-label="Search documentation">
  <form method="dialog">${icon('search')}<input type="search" placeholder="Search docs" aria-label="Search docs" autofocus>
  <button aria-label="Close search">${icon('x')}</button></form>
  <div id="results" aria-live="polite"></div>
</dialog>
<template id="copy">${icon('copy')}</template>
<template id="copied">${icon('check')}</template>
</body></html>`;
}
