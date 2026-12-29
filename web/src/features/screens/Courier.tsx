// The drawing of every screen that stands where a page cannot (M36.7, the owner's pick, "The courier":
// docs/design-system/m36/errors.html): the mule with its load, and what it met. Its colours are the
// tokens, as attributes, which the page's security policy allows; it runs nothing, so the build can
// also draw it into the pages the server answers with (dev/screenPages.tsx).
// Its ids are the page's own names: one screen is shown at a time.

import type { ReactNode } from "react";

export type Scene = "missing" | "unavailable" | "tries" | "broken" | "off" | "updating";
type Pose = "walks" | "stands" | "pushes";

const POSE: Record<Pose, { legs: string; body: string; hooves: string; load: string }> = {
  walks: {
    legs: "M231 125l10 22-7 32 14 1-1-7 7-26-4-21M288 133l-6 29 22 28 10-5-20-27 11-27",
    body: "M315 78Q296 86 286 103L240 99Q201 95 215 138L209 151 181 168 188 178 222 160 237 139Q256 154 278 149L271 177 271 198H285L284 178 295 149Q308 144 311 128L328 99Z",
    hooves: "M190 162l7 12-13 7-5-12ZM271 191h14l5 9h-20ZM235 172l12 1 5 8h-19ZM298 183l9-7 11 8-13 7Z",
    load: "translate(249 79) rotate(7)",
  },
  stands: {
    legs: "M231 125l10 22-7 32 14 1-1-7 7-26-4-21M288 133l6 25 2 24h13l-2-26-2-25",
    body: "M315 78Q296 86 286 103L240 99Q201 95 215 138L207 157 205 187 219 187 221 160 237 139Q256 154 278 149L271 177 271 198H285L284 178 295 149Q308 144 311 128L328 99Z",
    hooves: "M205 180h14l5 9h-20ZM271 191h14l5 9h-20ZM235 172l12 1 5 8h-19ZM296 175h13l5 9h-18Z",
    load: "translate(249 79) rotate(7)",
  },
  pushes: {
    legs: "M231 125l10 22-7 32 14 1-1-7 7-26-4-21M288 133l-6 29 22 28 10-5-20-27 11-27",
    body: "M315 78Q296 86 286 103L240 99Q201 95 215 138L209 151 181 168 188 178 222 160 237 139Q256 154 278 149L290 164 320 159 325 171 285 181 266 149Q308 144 311 128L328 99Z",
    hooves: "M190 162l7 12-13 7-5-12ZM316 159l10-4 6 15-11 3ZM235 172l12 1 5 8h-19ZM298 183l9-7 11 8-13 7Z",
    load: "translate(249 76) rotate(-5)",
  },
};

function Mule({ pose }: { pose: Pose }) {
  const { legs, body, hooves, load } = POSE[pose], stands = pose === "stands";
  return (
    <g fill="none" stroke="var(--text-1)" strokeLinecap="round" strokeLinejoin="round">
      <rect width="600" height="240" mask="url(#screen-edge)" fill="url(#screen-dots)" stroke="none" />
      <path stroke="var(--graph-line)" strokeWidth="3" strokeDasharray="5 8" d="M18 170 105 126 165 156 199 139 315 197 361 174 396 191" />
      <g transform="translate(-35 0)" strokeWidth="2">
        <path fill="var(--border)" stroke="none" d="M167 181 238 146 349 172 272 210Z" />
        <g fill="var(--surface-3)">
          <path d={legs} />
          <path d="M221 108Q199 95 190 120T170 140Q197 154 201 127T224 118Z" fill="var(--text-1)" />
        </g>
        <path fill="var(--text-1)" d="M280 106l10-9-5-3 11-5-5-4 11-4-5-4 19-7 15 17-32 35Z" />
        <path fill="var(--surface-2)" d={body} />
        <path fill="var(--text-1)" d={hooves} />
        <path fill="var(--accent)" d="M225 104l56 5-4 30-56-6Z" />
        <g transform={load}>
          <path fill="var(--surface-2)" d="M-32 0 0-16 32 0V32L0 48-32 32Z" />
          <path fill="var(--surface-1)" d="M-32 0 0-16 32 0 0 16Z" />
          <path fill="var(--surface-3)" d="M0 16 32 0V32L0 48Z" />
          <path fill="var(--accent)" d="M-21 5.5 11-10.5 21-5.5-11 10.5V42.5L-21 37.5Z" />
          <path d="M-21 5.5l10 5" />
        </g>
        <g transform={stands ? "rotate(14 315 90)" : undefined}>
          <path fill="var(--surface-2)" d="M321 78Q300 61 303 27Q320 31 329 66Q334 34 352 23Q354 54 336 78Z" />
          <path stroke="var(--accent)" strokeWidth="4" d="M311 41l10 24m23-27-10 27" />
          <path fill="var(--surface-2)" d="M308 91Q302 71 323 69Q340 65 347 86L365 102Q374 121 355 126L319 111Q308 107 308 91Z" />
          <path fill="var(--text-1)" d="M309 81l-8-14 12 4-2-9 19 8-11 4 2 6Z" />
          <path fill="var(--surface-1)" d="M338 119Q334 102 355 93L369 103Q383 123 359 127Z" />
          <path strokeWidth="3" d={`M322 91${stands ? "q4 7 10-2" : "q4-8 10-2"}m29 18 2 2`} />
          <path d="M344 117q8 4 12-3" />
        </g>
      </g>
      <path fill="var(--border)" stroke="none" d="M395 183l42-21 46 23-42 21Z" />
    </g>
  );
}

// What stands at the end of the trail: a signpost, a clock, an hourglass, a broken box, a barrier, a lift.
const MET: Record<Scene, { pose: Pose; at: ReactNode }> = {
  missing: { pose: "walks", at: <>
    <path d="M0 0v-87" /><path fill="var(--surface-1)" d="M-28-78h46l12 11-12 11h-46Z" /><path fill="var(--surface-3)" d="M24-50h-44l-12 11 12 11h44Z" /></> },
  unavailable: { pose: "walks", at: <>
    <circle cy="-36" r="35" fill="var(--surface-1)" /><path d="M0-63v5m27 22h-5m-44 0h-5M0-9v-5" /><path stroke="var(--accent)" strokeWidth="4" d="M0-52v16l14 7" /></> },
  tries: { pose: "walks", at: <>
    <path fill="var(--surface-1)" d="M-23-68Q-23-45-5-36V-32Q-23-23-23 0H23Q23-23 5-32V-36Q23-45 23-68Z" />
    <path fill="var(--accent)" stroke="none" d="M-16-56H16L0-38ZM-17-5 0-18 17-5Z" /><path strokeWidth="5" d="M-27-69h54M-27 0h54" /></> },
  broken: { pose: "walks", at: <>
    <path fill="var(--surface-2)" d="M-34-48 0-65 34-48V-14L0 3-34-14Z" /><path fill="var(--surface-1)" d="M-34-48 0-31 34-48 0-65Z" />
    <path d="M0-31V3M16-39l-6 12 10-1-5 16" /><path stroke="var(--accent)" d="M-24-68l-8-10M0-75v-13m22 21 9-10" /></> },
  off: { pose: "stands", at: <>
    <path fill="var(--surface-3)" d="M-36 0v-62h9V0Zm63 0v-62h9V0Z" /><path d="M-45 0h27m36 0h27" /><path fill="var(--surface-1)" d="M-51-59H51v26H-51Z" />
    <path fill="var(--accent)" d="M-48-33l16-26h16l-16 26Zm33 0 16-26h16L1-33Zm33 0 16-26h16L34-33Z" /><circle cy="-69" r="9" fill="var(--accent)" />
    <path d="M0-85v-7m-12 12-5-5m29 5 5-5" /></> },
  updating: { pose: "pushes", at: <>
    <path fill="var(--surface-2)" d="M-35-53 0-70 35-53V-14L0 3-35-14Z" /><path fill="var(--surface-3)" d="M0 3V-36L35-53V-14Z" />
    <path fill="var(--surface-1)" d="M-35-53 0-70 35-53 0-36Z" /><path fill="var(--accent)" d="M-23-47 12-64 23-59-12-42V-27L-23-32Z" />
    <path stroke="var(--accent)" strokeWidth="5" d="M0-84v-37m-14 14 14-14 14 14" /></> },
};

export function Courier({ scene }: { scene: Scene }) {
  const { pose, at } = MET[scene];
  return (
    <svg className="screen-scene" data-scene={scene} aria-hidden="true" viewBox="0 0 600 240">
      <defs>
        <pattern id="screen-dots" width="24" height="12" patternUnits="userSpaceOnUse">
          <path stroke="var(--border-strong)" strokeLinecap="round" d="M6 3h.1m12 6h.1" />
        </pattern>
        <radialGradient id="screen-fade">
          <stop offset=".4" stopColor="var(--surface-1)" /><stop offset="1" stopColor="var(--surface-1)" stopOpacity="0" />
        </radialGradient>
        <mask id="screen-edge"><rect width="600" height="240" fill="url(#screen-fade)" /></mask>
      </defs>
      <Mule pose={pose} />
      <g transform="translate(439 184)" fill="none" stroke="var(--text-1)" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round">{at}</g>
    </svg>
  );
}
