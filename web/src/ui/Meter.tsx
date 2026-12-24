// A load meter with its label and its number (design-system.md, Meter styles). The style,
// Gauge or Rainbow, is the stylesheet's; this only sets the share. A meter turns warning from
// 80% and danger from 92%, with the icon beside its number, so colour never says it alone.
// `mark` draws an ink tick across the bar at a share of it: a value to hold the bar against,
// such as a running job's peak so far (design-system.md, The ink tick). `flat` keeps one solid
// fill in both meter styles, for a share that is not load; `estimate` fills it soft with an
// outline, for a figure that is not counted (a running job's progress by its stages). `partial`
// hatches the track, for a figure known to be only part of the truth (cores Docker used elsewhere).

import { OctagonAlert, TriangleAlert } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";

import { cx } from "./cx";

export const WARN_FROM = 80, DANGER_FROM = 92;
export const levelOf = (value: number) => (value >= DANGER_FROM ? "danger" : value >= WARN_FROM ? "warn" : null);
const share = (value: number) => ({ "--v": `${Math.max(0, Math.min(100, value)).toFixed(1)}%` }) as CSSProperties;

type Level = "warn" | "danger" | null;
// `level` sets the colour itself, for a meter whose warning is not its fullness (a download).
interface BarProps { value: number | null; label: string; levels?: boolean; level?: Level; mark?: number | null;
                   flat?: boolean; estimate?: boolean; partial?: boolean; className?: string }

// The bar alone, for a table cell or a card.
export function MeterBar({ value, label, levels = true, level, mark, flat, estimate, partial, className }: BarProps) {
  const shown = value ?? 0;
  const bar = (
    <div className={cx("meter", (flat || estimate) && "meter-flat", estimate && "meter-est", partial && "meter-part", className)} role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={Math.round(shown)} data-level={(level !== undefined ? level : levels && levelOf(shown)) || undefined} style={share(shown)}>
      <i />
    </div>
  );
  if (mark === null || mark === undefined) return bar;
  const at = { "--at": `${Math.max(0, Math.min(100, mark)).toFixed(1)}%` } as CSSProperties;
  return <div className="meter-marked">{bar}<i aria-hidden className="meter-tick" style={at} /></div>;
}

interface Props extends BarProps {
  name: ReactNode;    // the label on the left
  text: ReactNode;    // the number on the right
}

export function Meter({ name, text, value, label, levels = true, mark, flat, estimate, partial, className }: Props) {
  const level = levels && value !== null ? levelOf(value) : null;
  return (
    <div className={cx("meter-row", className)}>
      <span className="truncate text-sm text-ink-2">{name}</span>
      <MeterBar value={value} label={label} levels={levels} mark={mark} flat={flat} estimate={estimate} partial={partial} />
      <span className="num inline-flex items-center justify-end gap-1 text-sm font-medium">
        {level === "danger" && <OctagonAlert aria-hidden className="status-icon size-icon-s text-danger" />}
        {level === "warn" && <TriangleAlert aria-hidden className="status-icon size-icon-s text-warning" />}
        {text}
      </span>
    </div>
  );
}
