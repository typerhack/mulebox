import { agentFace, scene } from './illustrations.js';
import { lidLogo, repeat, terminal } from './machines.js';

// The agent's reply opens into a shell, with its output wired to the node.
export const conversation = scene('conversation', 432, 296, `
  <path fill="var(--border)" stroke="none" d="M278 212 350 176 422 212 350 248Z"/>
  <path stroke="var(--accent)" stroke-width="3" d="M180 224v26l64 32 106-53"/>
  <use href="#node" transform="translate(350 185) scale(.72)"/>
  <use href="#node" transform="translate(350 155) scale(.72)"/>
  ${lidLogo(350, 155, 42)}
  <g transform="translate(12 18)">
    <path fill="var(--surface-1)" d="M0 0H210V49H35L18 62V49H0Z"/>
    <circle cx="24" cy="18" r="6" fill="var(--surface-3)"/>
    <path d="M13 35a11 9 0 0 1 22 0Z" fill="var(--surface-3)"/>
    <text x="47" y="30" fill="var(--text-1)" stroke="none">Check my changes.</text>
  </g>
  <g transform="translate(40 94)">
    <path fill="var(--surface-1)" d="M0 0H228V145H200V160L181 145H0Z"/>
    <path fill="var(--accent)" d="M0 0H228V48H0Z"/>
    ${agentFace}
    <text x="55" y="30" stroke="none" fill="var(--accent-ink)">Running on build-1</text>
    <rect x="8" y="56" width="212" height="81" rx="3" fill="var(--surface-0)"/>
    <text x="21" y="81" stroke="none" fill="var(--text-1)">$ mulebox check</text>
    <path stroke="var(--border-strong)" stroke-width="3" d="M22 95h108m-108 9h75"/>
    <path stroke="var(--accent)" stroke-width="3" d="M22 120l5 5 9-12"/>
    <text x="46" y="126" stroke="none" fill="var(--accent)">Passed</text>
  </g>
`);

// Keep the databases in the same positions so the port conflict is easy to trace.
const databaseX = i => 312 + i * 96;

function databases(shared) {
  return repeat(2, i => `<g transform="translate(${databaseX(i)} ${79+i*34})">
    ${repeat(3, layer => `<g transform="translate(0 ${18-layer*18})">
      <path fill="var(--surface-2)" d="M-36 0v18a36 16 0 0 0 72 0V0Z"/>
      <ellipse rx="36" ry="16" fill="var(--surface-1)"/>
      <circle cx="-19" cy="22" r="2" fill="var(--text-1)"/>
    </g>`)}
    <path d="M0 52v${shared ? 29 : 16}" stroke-width="3" stroke="var(--accent)"/>
  </g>`);
}

export const localJobs = scene('local', 500, 274, `
  <path stroke="var(--accent)" stroke-width="3" d="M213 185l39 19 84-35.5M312 160l96 34"/>
  ${terminal('docker compose up', 'translate(4 7) scale(.72)')}
  ${databases(true)}
  <circle cx="336" cy="168.5" r="17" fill="var(--surface-1)"/>
  <path stroke-width="4" d="M330 162.5l12 12m0-12-12 12"/>
  <path d="M52 62l-12-12m33 1-6-18m-27 50-18-4" stroke-width="3"/>
`);

export const remoteJobs = scene('remote', 500, 274, `
  <path stroke="var(--accent)" stroke-width="3" d="M213 185l77 38 46-23"/>
  ${terminal('mulebox queue', 'translate(4 7) scale(.72)')}
  <use href="#node" transform="translate(360 165) scale(1.04)"/>
  ${databases(false)}
  ${repeat(2, i => `<g transform="translate(${databaseX(i)} ${147+i*34})">
    <ellipse rx="11" ry="5" fill="var(--accent)"/>
    ${lidLogo(0, -86, 24)}
  </g>`)}
`);
