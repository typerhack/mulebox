// The README's banner, docs/images/hero-light.svg and hero-dark.svg: `npm run hero` in site/.
// GitHub shows an SVG with no stylesheet of ours, so the colors of tokens.css are written in.
import { readFileSync, writeFileSync } from 'node:fs';
import { mule } from './illustrations.js';
import { machines, terminal } from './machines.js';

const css = readFileSync('../docs/design-system/tokens.css', 'utf8');
const definitions = machines.match(/<defs>[\s\S]*<\/defs>/)[0];

// Every top-level block of a selector, later ones over earlier ones as in the page.
function tokens(selector) {
  const blocks = css.split('\n' + selector + ' {').slice(1).map(part => part.slice(0, part.indexOf('\n}')));
  if (!blocks.length) throw Error('No ' + selector + ' in tokens.css');
  return Object.fromEntries(blocks.flatMap(block =>
    [...block.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(m => [m[1], m[2]])));
}

const drawing = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 290" role="img"
  aria-label="A mule carries a parcel from a dev machine running mulebox check to a node"
  font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="15"
  fill="none" stroke="var(--text-1)" stroke-linecap="round" stroke-linejoin="round">
  ${definitions}
  <rect width="100%" height="100%" mask="url(#edge)" fill="url(#dots)" stroke="none"/>
  <path fill="var(--border)" stroke="none" d="M96 226 246 151 344 200 194 275ZM866 214 986 154 1106 214 986 274Z"/>
  <path stroke="var(--graph-line)" stroke-width="3" stroke-dasharray="5 8"
    d="M322 211 372 236 452 196 522 231 602 191 692 236 772 196 822 221 882 191"/>
  ${terminal('mulebox check', 'translate(66 4) scale(.8)', 2.2)}
  <g stroke-width="1.9" transform="translate(986 82) scale(.95)">
    <use href="#node" y="84"/><use href="#node" y="42"/><use href="#node"/>
    <use href="#lid-mark" transform="matrix(1 .5 -1 .5 0 -24) scale(1.5)"/>
  </g>
  <g stroke-width="2" transform="translate(262 -12) scale(1.32)">
    <path fill="var(--border)" stroke="none" d="M167 181 238 146 349 172 272 210Z"/>
    ${mule('')}
  </g>
</svg>
`;

const light = tokens(':root');
for (const [theme, values] of [['light', light],
  ['dark', {...light, ...tokens(':root[data-theme="dark"]')}]]) {
  const svg = drawing.replace(/var\((--[\w-]+)\)/g, (_, name) => {
    if (!values[name]) throw Error('No ' + name + ' in tokens.css');
    return values[name];
  });
  writeFileSync(`../docs/images/hero-${theme}.svg`, svg.replace(/^\s+/gm, ''));
}
