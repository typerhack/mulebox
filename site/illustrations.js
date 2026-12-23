// Reuse the opening scene's SVG definitions and 2:1 projection.
import { lidLogo, repeat, terminal } from './machines.js';

export function scene(name, width, height, drawing) {
  return `<svg class="vignette ${name}" viewBox="0 0 ${width} ${height}" aria-hidden="true"
    fill="none" stroke="var(--text-1)" stroke-linecap="round" stroke-linejoin="round">
    <rect width="100%" height="100%" mask="url(#edge)" fill="url(#dots)" stroke="none"/>
    ${drawing}
  </svg>`;
}

export const drawer = scene('drawer', 400, 220, `
  <path stroke="none" fill="var(--border)" d="M55 139 204 65 350 138 201 212Z"/>
  <path fill="var(--surface-3)" d="M68 92 204 24 332 88V132L196 200 68 136Z"/>
  <path fill="var(--surface-2)" d="M68 92 204 24 332 88 196 156Z"/>
  <path fill="var(--surface-3)" d="M81 92 204 31 319 88 196 149Z"/>
  <path d="M204 31v40L121 112M204 71l75 37"/>
  ${terminal('mulebox setup build-1', 'translate(101 -22) scale(.62)', 2)}
  <path fill="var(--surface-2)" d="M68 92 196 156V200L68 136Z"/>
  <path fill="var(--surface-1)" d="M196 156 332 88V132L196 200Z"/>
  <path fill="var(--surface-1)" d="M61 95 193 161 201 157 69 91 61 95V139L193 205 201 201V157M193 161v44"/>
  <g transform="matrix(1 .5 0 1 98 131)">
    <path fill="var(--surface-3)" d="M0 6 7 0H55V9L48 15H0Z"/>
    <path fill="var(--accent)" d="M0 6H48V15H0Z"/>
    <path d="M48 6 55 0"/>
  </g>
  <path stroke="var(--accent)" stroke-width="3" d="M94 54 78 50m26-9L91 27m30 6-3-16"/>
`);

export const mini = scene('mini', 400, 220, `
  <path stroke="none" fill="var(--border)" d="M66 146 190 84 314 146 190 208Z"/>
  <path fill="var(--text-1)" d="M95 138 190 91 285 138V148L190 195 95 148Z"/>
  <path fill="var(--surface-2)" d="M68 98V135Q68 141 78 146L180 197Q190 202 200 197L302 146Q312 141 312 135V98Z"/>
  <path fill="var(--surface-3)" stroke="none" d="M190 154V199L302 145Q311 141 311 135V99Z"/>
  <path fill="var(--surface-1)" d="M78 90 180 39Q190 34 200 39L302 90Q322 100 302 110L200 161Q190 166 180 161L78 110Q58 100 78 90Z"/>
  <g transform="matrix(1 .5 0 1 87 132)" fill="var(--text-1)">
    <rect width="14" height="4" rx="2"/><rect x="22" width="14" height="4" rx="2"/>
    <circle cx="53" cy="2" r="3"/><circle cx="81" cy="2" r="3" fill="var(--meter-fill)" stroke="none"/>
  </g>
  <g transform="matrix(1 -.5 0 1 290 62)">
    <rect x="-5" y="-3" width="66" height="116" rx="10" fill="var(--surface-3)"/>
    <rect width="66" height="116" rx="10" fill="var(--text-1)"/>
    <rect x="4" y="4" width="58" height="108" rx="7" fill="var(--surface-1)"/>
    <path stroke-width="4" d="M27 10h12m-14 96h16"/>
    <circle cx="33" cy="56" r="19" fill="var(--accent)" stroke="none"/>
    <path stroke="var(--accent-ink)" stroke-width="4" d="M24 56l6 6 12-13"/>
  </g>
  <path stroke="var(--accent)" stroke-width="3" d="M271 46l-15-7m24-5-8-15m22 7 2-13"/>
`);

// Packing tape continues across the lid and down the near face.
const parcel = `<path fill="var(--surface-2)" d="M-32 0 0-16 32 0V32L0 48-32 32Z"/>
  <path fill="var(--surface-1)" d="M-32 0 0-16 32 0 0 16Z"/>
  <path fill="var(--surface-3)" d="M0 16 32 0V32L0 48Z"/>
  <path fill="var(--accent)" d="M-21 5.5 11-10.5 21-5.5-11 10.5V42.5L-21 37.5Z"/>
  <path d="M-21 5.5l10 5"/>`;

export const mule = cargo => `
  <g fill="var(--surface-3)">
    <path d="M231 125l10 22-7 32 14 1-1-7 7-26-4-21M288 133l-6 29 22 28 10-5-20-27 11-27"/>
    <path d="M221 108Q199 95 190 120T170 140Q197 154 201 127T224 118Z" fill="var(--text-1)"/>
  </g>
  <path fill="var(--text-1)" d="M280 106l10-9-5-3 11-5-5-4 11-4-5-4 19-7 15 17-32 35Z"/>
  <path fill="var(--surface-2)" d="M315 78Q296 86 286 103L240 99Q201 95 215 138L209 151 181 168
    188 178 222 160 237 139Q256 154 278 149L271 177 271 198H285L284 178 295 149Q308 144 311 128L328 99Z"/>
  <path fill="var(--text-1)" d="M190 162l7 12-13 7-5-12ZM271 191h14l5 9h-20ZM235 172l12 1 5 8h-19ZM298 183l9-7 11 8-13 7Z"/>
  <path fill="var(--accent)" d="M225 104l56 5-4 30-56-6Z"/>
  <g transform="translate(249 79) rotate(7)">
    ${parcel}
    ${cargo}
  </g>
  <path fill="var(--surface-2)" d="M321 78Q300 61 303 27Q320 31 329 66Q334 34 352 23Q354 54 336 78Z"/>
  <path stroke="var(--accent)" stroke-width="4" d="M311 41l10 24m23-27-10 27"/>
  <path fill="var(--surface-2)" d="M308 91Q302 71 323 69Q340 65 347 86L365 102Q374 121 355 126L319 111Q308 107 308 91Z"/>
  <path fill="var(--text-1)" d="M309 81l-8-14 12 4-2-9 19 8-11 4 2 6Z"/>
  <path fill="var(--surface-1)" d="M338 119Q334 102 355 93L369 103Q383 123 359 127Z"/>
  <path stroke-width="3" d="M322 91q4-8 10-2m29 18 2 2"/>
  <path d="M344 117q8 4 12-3"/>`;

export const courier = scene('courier', 540, 220, `
  ${terminal('mulebox passed check', 'translate(0 12) scale(.48)', 2.6)}
  <g stroke-width="2.3" transform="translate(460 106) scale(.67)">
    <use href="#node"/><use href="#node" y="-42"/>
  </g>
  <path stroke="var(--graph-line)" stroke-width="3" stroke-dasharray="5 8"
    d="M144 134l79 40 46-23 70 35 77-39"/>
  <path fill="var(--border)" stroke="none" d="M167 181 238 146 349 172 272 210Z"/>
  ${mule(`<g transform="translate(0 -24) scale(.75)">${parcel}</g>`)}
`);

export const passing = scene('passing', 500, 250, `
  <path fill="var(--border)" stroke="none" d="M46 148 136 103 226 148 136 193Z
    M257 220 328 185 439 211 362 249Z"/>
  <g transform="translate(136 66) scale(2.5)" stroke-width=".55">
    ${parcel}
  </g>
  <g transform="matrix(1 -.5 0 1 146 115)">
    <rect width="60" height="32" rx="2" fill="var(--surface-1)"/>
    <text x="30" y="22" text-anchor="middle" stroke="none" fill="var(--text-1)">9 min</text>
  </g>
  <path stroke="var(--accent)" stroke-width="3" stroke-dasharray="6 8"
    d="M12 168 133 228Q149 236 165 228L212 204"/>
  <path stroke="var(--accent)" stroke-width="3" d="M215 194l14 1-7 12m8-19 14 1-7 12"/>
  <path stroke="var(--text-2)" stroke-width="2" d="M235 134h39m-54 11h38m-22 11h15"/>
  <g transform="translate(90 39)" stroke-width="1.4">
    ${mule(`<g transform="matrix(1 -.5 0 1 0 16)">
      <text x="16" y="21" text-anchor="middle" stroke="none" fill="var(--text-1)">5s</text>
    </g>`)}
  </g>
  <path stroke="var(--accent)" stroke-width="3" d="M447 99l11-12m-1 23 18-6m-9 20h15"/>
`);

export const relay = scene('relay', 360, 226, `
  <path fill="var(--border)" stroke="none" d="M8 176 72 144H352L288 216H72Z"/>
  <path fill="var(--surface-3)" d="M58 145V18H260L286 44V174H58Z"/>
  <path fill="var(--surface-0)" d="M83 145V47H246V145Z"/>
  <path fill="var(--surface-1)" d="M12 178 58 145H348L302 178Z"/>
  <path fill="var(--surface-2)" d="M12 178H302V205H12Z"/>
  <path fill="var(--surface-3)" d="M302 178 348 145V172L302 205Z"/>
  ${repeat(14, i => `<circle cx="${27+i*20}" cy="191" r="6" fill="var(--surface-1)"/>`)}
  <path fill="var(--surface-1)" d="M33 178V42L58 18H260L235 42V178H213V68H58V178Z"/>
  <path fill="var(--surface-2)" d="M33 42H235V178H213V68H58V178H33Z"/>
  <path fill="var(--surface-3)" d="M235 42 260 18V153L235 178Z"/>
  <text x="134" y="60" text-anchor="middle" stroke="none" fill="var(--text-1)">VPS</text>
  <path stroke="var(--accent)" stroke-width="3" d="M42 91h7m-7 8h7m250 -15h42l-10-10m10 10-10 10"/>
  <g transform="translate(-30 2) scale(.86)" stroke-width="1.6">
    ${mule(`<g transform="matrix(1 -.5 0 1 5 19)">
      <path stroke-width="3" d="M4 9V5a6 6 0 0 1 12 0v4"/>
      <rect y="8" width="20" height="16" rx="2" fill="var(--accent)"/>
      <path stroke="var(--accent-ink)" stroke-width="3" d="M10 14v4"/>
    </g>`)}
  </g>
`);

export const agentFace = `<g stroke="var(--accent-ink)" stroke-width="2">
  <rect x="13" y="15" width="28" height="20" rx="5"/>
  <path d="M27 15V9m-5 14v5m10-5v5M9 23v5m36-5v5"/>
</g>`;

// The agent sends the first job, and the mule follows the route to the node.
export const operator = scene('operator', 560, 430, `
  <path fill="var(--border)" stroke="none" d="M35 370 126 324 299 358 185 415Z
    M321 233 431 178 541 233 431 288Z"/>
  <path stroke="var(--accent)" stroke-width="3" stroke-dasharray="7 10"
    d="M233 357l57 29 184-92-43-22"/>
  <path stroke="var(--accent)" stroke-width="4" d="M367 333l16 6-5 16"/>
  <use href="#node" x="431" y="194"/>
  <use href="#node" x="431" y="152"/>
  ${lidLogo(431, 152, 48)}
  <path stroke="var(--accent)" stroke-width="3" d="M405 81l-12-17m38 10V50m26 31 12-17"/>
  <g transform="translate(36 36) scale(2)">
    <path fill="var(--accent)" d="M0 0H54V44H41V55L28 44H0Z"/>
    ${agentFace}
  </g>
  <path stroke="var(--accent)" stroke-width="3" d="M118 159q4 13 20 16l-7-10m7 10-11 5"/>
  <g transform="translate(-232 92) scale(1.52)">
    ${mule('')}
  </g>
`);

// The coordinator keeps the queue and history even after a worker takes a job.
export const coordinator = scene('dispatch', 560, 266, `
  <path fill="var(--border)" stroke="none" d="M6 182 112 129 218 182 112 235Z
    M375 186 463 142 551 186 463 230Z"/>
  <path stroke="var(--graph-line)" stroke-width="3" stroke-dasharray="6 8"
    d="M166 197l81 41 62-31 49 24 75-37"/>
  <use href="#node" x="112" y="138"/>
  <use href="#node" x="112" y="96"/>
  <g transform="translate(35 15)">
    <rect width="154" height="102" rx="5" fill="var(--surface-1)"/>
    <path d="M0 51H154" stroke="var(--border-strong)"/>
    <g stroke="var(--accent)" stroke-width="2">
      <path d="M14 19h3m6 0h16m-25 7h3m6 0h16m-25 7h3m6 0h16"/>
      <circle cx="26" cy="76" r="12"/>
      <path d="M26 69v8l5 3"/>
    </g>
    <g fill="var(--text-1)" stroke="none">
      <text x="55" y="31">Queue</text>
      <text x="55" y="81">History</text>
    </g>
  </g>
  <g transform="translate(463 149) scale(.8)">
    <use href="#node"/><use href="#node" y="-42"/>
  </g>
  <g fill="var(--text-1)" stroke="none" text-anchor="middle">
    <text x="112" y="251">Coordinator</text>
    <text x="463" y="251">Worker node</text>
  </g>
  <path stroke="var(--accent)" stroke-width="3" d="M199 59h78l-10-10m10 10-10 10"/>
  <g transform="translate(90 51) scale(.76)" stroke-width="1.4">${mule('')}</g>
`);
