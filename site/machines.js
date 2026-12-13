import { readFileSync } from 'node:fs';
import { parseHTML } from 'linkedom';

const logo = parseHTML(readFileSync('logo.svg', 'utf8')).document.querySelector('path');

// Isometric faces share a 2:1 projection. Draw repeated details at build time.
export const repeat = (n, draw) => Array.from({length: n}, (_, i) => draw(i)).join('');

const server = `<g id="node">
  <path fill="var(--surface-2)" d="M-100 0v35L0 85l100-50V0Z"/>
  <path fill="var(--surface-3)" d="M0 50v35l100-50V0Z"/>
  <path fill="var(--surface-1)" d="M-100 0 0-50 100 0 0 50Z"/>
  <g transform="matrix(1 .5 0 1 -100 0)">
    <rect x="9" y="10" width="47" height="15" rx="2" fill="var(--text-1)"/>
    <path stroke="var(--surface-1)" d="M15 15h24m-24 5h17"/>
    <circle cx="72" cy="18" r="3" fill="var(--meter-fill)" stroke="none"/>
    <circle cx="86" cy="18" r="4" fill="var(--surface-1)"/>
  </g>
  <g transform="matrix(1 -.5 0 1 0 50)">
    ${repeat(15, i => `<path d="M${12+i*4} 10v15"/>`)}
    <rect x="80" y="13" width="10" height="10" fill="var(--text-1)"/>
  </g>
</g>`;

const keyboard = repeat(5, row =>
  `<g transform="translate(0 ${row*13})">
    ${repeat(13, i => row === 4 && i > 3 && i < 9 ? '' :
      `<rect x="${i*12}" width="${row === 4 && i === 3 ? 69 : 9}" height="9" rx="1"/>`)}
  </g>`);

const laptop = `<g id="dev-laptop">
  <path d="M38 260v9l114 57 180-90v-9" fill="var(--surface-3)"/>
  <path d="M152 317v9m110-63 16-8m5-2 6-3" />
  <path d="M38 260 218 170 332 227 152 317Z" fill="var(--surface-2)"/>
  <g transform="matrix(1 -.5 .86 .43 61 257)">
    <g stroke="none" fill="var(--text-1)">${keyboard}</g>
    <rect x="49" y="70" width="58" height="34" rx="3" fill="var(--surface-3)"/>
  </g>
  <path d="M38 260 18 142 198 52l5 3 20 118-180 90Z" fill="var(--surface-3)"/>
  <g transform="matrix(1 -.5 .17 1 23 145)">
    <rect width="180" height="118" rx="4" fill="var(--text-1)"/>
    <rect x="6" y="6" width="168" height="106" rx="2" stroke="none" fill="var(--surface-0)"/>
    <g stroke="none" fill="var(--text-2)">
      ${repeat(3, i => `<circle cx="${16+i*7}" cy="15" r="2"/>`)}
    </g>
    <path d="M16 65h102m-102 9h70" stroke="var(--border-strong)" stroke-width="3"/>
    <path d="M16 92h146" stroke="var(--meter-track)" stroke-width="6"/>
    <path d="M16 92h110" stroke="var(--meter-fill)" stroke-width="6"/>
  </g>
</g>`;

export function terminal(command, transform, weight = 1) {
  const split = command.length > 15 ? command.lastIndexOf(' ') : -1;
  const lines = split < 0 ? command :
    command.slice(0, split) + ` <tspan x="15" dy="17">${command.slice(split+1)}</tspan>`;
  return `<g transform="${transform}" stroke-width="${weight}">
    <use href="#dev-laptop"/>
    <text transform="matrix(1 -.5 .17 1 23 145)" x="15" y="36"
      stroke="none" fill="var(--text-1)">$ ${lines}</text>
  </g>`;
}

export const lidLogo = (x, y, size) =>
  `<use href="#lid-mark"
    transform="matrix(1 .5 -1 .5 ${x} ${y-size/2}) scale(${size/32})"/>`;

export const machines = `<svg class="machines" viewBox="0 0 580 360" aria-hidden="true"
  xmlns="http://www.w3.org/2000/svg" stroke="var(--text-1)" stroke-linejoin="round" fill="none">
  <defs>
    <g id="lid-mark" stroke="none" fill="var(--accent)">${logo.outerHTML}</g>
    ${server}
    ${laptop}
    <pattern id="dots" width="24" height="12" patternUnits="userSpaceOnUse">
      <path stroke="var(--border-strong)" stroke-linecap="round" d="M6 3h0m12 6h0"/>
    </pattern>
    <radialGradient id="fade"><stop offset=".65" stop-color="white"/>
      <stop offset="1" stop-color="white" stop-opacity="0"/></radialGradient>
    <mask id="edge"><rect width="100%" height="100%" fill="url(#fade)"/></mask>
  </defs>
  <rect width="100%" height="100%" mask="url(#edge)" fill="url(#dots)" stroke="none"/>
  <path fill="var(--border)" stroke="none" d="M27 276 214 182 337 243 150 337Z
    M322 204 438 146 542 198 426 256Z"/>
  <use href="#node" x="438" y="162"/>
  <use href="#node" x="438" y="120"/>
  <use href="#node" x="438" y="78"/>
  ${lidLogo(438, 78, 48)}
  <path d="M523 180v15l34 17-165 82-96-48" stroke="var(--graph-line)" stroke-width="3"/>
  ${repeat(3, i => `<g transform="translate(${420+i*35} ${280-i*17.5})">
    <path fill="var(--accent)" d="M-11-6 0-12 11-6V6L0 12-11 6Z"/>
    <path fill="var(--surface-1)" d="M-11-6 0-12 11-6 0 0Z"/>
    <path d="M0 0v12"/>
  </g>`)}
  <text x="468" y="305" stroke="none" fill="var(--text-2)">SSH</text>
  ${terminal('mulebox check', 'translate(0 0)')}
</svg>`;
