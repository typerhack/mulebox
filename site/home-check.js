import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { parseHTML } from 'linkedom';

const read = file => readFileSync('dist/' + file, 'utf8');
const { document } = parseHTML(read('index.html'));
const find = selector => document.querySelector(selector);
const viewer = find('.viewer');
const canvas = find('.canvas');
const [previous, next, zoom, close] = viewer.querySelectorAll('button');
let focused;
let copied;

// Supply the browser APIs that linkedom lacks, as in search-check.js.
viewer.showModal = () => { viewer.open = true; };
viewer.close = () => { viewer.open = false; viewer.onclose(); };
canvas.scrollTo = () => {};
for (const node of document.querySelectorAll('.tour a, .views button, .viewer button')) {
  node.scrollIntoView = () => {};
  node.focus = () => { focused = node; };
}
Object.defineProperty(document, 'activeElement', { get: () => focused });
const navigator = { clipboard: { writeText: text => { copied = text; } } };
runInNewContext(read('interactions.js'), { document, navigator, setTimeout() {}, clearTimeout() {} });
assert.equal(document.querySelectorAll('.prompt').length, 1);
assert.equal(find('.hero .actions a:first-child.primary').getAttribute('href'), '#agent');
assert.equal(find('.hero .actions a:last-child').getAttribute('href'), 'getting-started.html');
assert.ok(find('.hero + #agent #prompt'));
await find('#agent #copy-prompt').onclick();
assert.equal(copied, parseHTML(read('setup.html')).document
  .querySelector('#let-your-coding-agent-install-it ~ pre code').textContent.trimEnd());

for (const agent of [...document.querySelectorAll('.switch button')].reverse()) {
  agent.onclick();
  assert.equal(find('.switch [aria-pressed="true"]').textContent, agent.textContent);
  for (const label of document.querySelectorAll('.exchange > div > strong')) {
    assert.equal(label.textContent, agent.textContent);
  }
  assert.match(find('#intro').textContent, agent.textContent === 'Claude Code' ? /installed.*skill/ : /read.*guide/);
}
const [back, forward] = document.querySelectorAll('.previews > button');
forward.onclick();
assert.equal(find('.views [aria-pressed="true"]').textContent, 'Job');
back.onclick();
assert.equal(find('.views [aria-pressed="true"]').textContent, 'Queue');
const key = (key, shiftKey = false) => ({ key, shiftKey, preventDefault() {} });
find('#preview-queue').onkeydown(key('ArrowLeft'));
assert.equal(focused, find('#preview-phone'));
assert.equal(find('.tour figure:not([hidden])').id, 'view-phone');
const opener = find('#view-phone a');
opener.onclick(key('Enter'));
assert.ok(viewer.open);
function checkPhoto(id) {
  assert.equal(find('.canvas img').src, find('#view-' + id + ' img').src);
  assert.equal(find('#caption').textContent, find('#view-' + id + ' figcaption').textContent);
}
checkPhoto('phone');
next.onclick();
checkPhoto('queue');
zoom.onclick();
assert.ok(canvas.classList.contains('large'));
viewer.onkeydown(key('ArrowRight'));
assert.ok(!canvas.classList.contains('large'));
checkPhoto('job');
previous.onclick();
checkPhoto('queue');
canvas.ontouchstart({ touches: [{ clientX: 200, clientY: 100 }] });
canvas.ontouchend({ changedTouches: [{ clientX: 50, clientY: 100 }] });
checkPhoto('job');
close.focus();
viewer.onkeydown(key('Tab'));
assert.equal(focused, previous);
viewer.onkeydown(key('Tab', true));
assert.equal(focused, close);
close.onclick();
assert.equal(focused, opener);
// The lightbox returns to the original view, even after browsing other slides.
forward.onclick();
assert.equal(find('.tour figure:not([hidden])').id, 'view-queue');
find('#preview-order').onclick();
assert.equal(find('.tour figure:not([hidden]) img').getAttribute('src'), 'images/order-light.png');

// Follow the system until a choice is made, then carry it between home and docs.
const saved = new Map();
const localStorage = {
  getItem: key => saved.get(key),
  setItem: (key, value) => saved.set(key, value),
};
function loadTheme(doc, dark = false) {
  const system = { matches: dark, addEventListener(_, handler) { this.change = handler; } };
  runInNewContext(read('theme.js'), {
    document: doc, window: doc.defaultView, Event: doc.defaultView.Event,
    localStorage, matchMedia: () => system,
  });
  const choice = saved.get('mulebox-theme');
  const expected = !choice || choice === 'system' ? (dark ? 'dark' : 'light') : choice;
  assert.equal(doc.documentElement.dataset.theme, expected);
  doc.dispatchEvent(new doc.defaultView.Event('DOMContentLoaded'));
  assert.equal(doc.getElementById('theme-toggle').dataset.choice, choice || 'system');
  return system;
}
const system = loadTheme(document);
function checkQueue(theme) {
  assert.equal(document.documentElement.dataset.theme, theme);
  const src = 'images/queue-' + theme + '.png';
  assert.equal(find('#preview-queue img').src, src);
  assert.equal(find('#view-queue img').src, src);
  assert.equal(find('#view-queue a').href, src);
}
checkQueue('light');
find('#view-queue a').onclick(key('Enter'));
system.matches = true;
system.change();
checkQueue('dark');
assert.equal(find('#view-order img').src, 'images/order-light.png');
checkPhoto('queue');
close.onclick();
function choose(doc, choice) {
  const button = doc.getElementById('theme-toggle');
  assert.equal(button.localName, 'button');
  assert.equal(button.hidden, false);
  button.click();
  assert.equal(button.dataset.choice, choice);
  assert.equal(button.getAttribute('aria-label'), button.title);
  assert.ok(button.title.includes('Current theme is ' + choice));
}
choose(document, 'light');
checkQueue('light');
assert.equal(saved.get('mulebox-theme'), 'light');
const docs = parseHTML(read('overview.html')).document;
const preference = loadTheme(docs, true);
preference.matches = false;
assert.equal(docs.querySelector('article img').src, 'images/queue-light.png');
assert.equal(docs.querySelector('article img').closest('a').href, 'dashboard.html');
choose(docs, 'dark');
assert.equal(saved.get('mulebox-theme'), 'dark');
assert.equal(docs.querySelector('article img').src, 'images/queue-dark.png');
const home = parseHTML(read('index.html')).document;
loadTheme(home);
assert.equal(home.documentElement.dataset.theme, 'dark');
const diagram = parseHTML(read('how-it-works.html')).document;
loadTheme(diagram);
assert.equal(diagram.querySelector('article img').src, 'images/architecture-dark.svg');
choose(docs, 'system');
assert.equal(docs.documentElement.dataset.theme, 'light');
preference.matches = true;
preference.change();
assert.equal(docs.documentElement.dataset.theme, 'dark');
const dashboard = parseHTML(read('dashboard.html')).document;
loadTheme(dashboard);
assert.equal(dashboard.querySelector('article img').closest('a').href, 'images/queue-light.png');
assert.equal(dashboard.querySelectorAll('img[src*="sign-in-"][data-dark]').length, 0);
