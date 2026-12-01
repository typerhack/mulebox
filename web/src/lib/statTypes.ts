// The shapes of `/api/stats` (docs/interfaces-m1.md, stats_ok), re-exported by types.ts.

export interface StatRow {
  key: string;
  seconds: number;
  runs: number;
  running: number;
  running_seconds: number;
  unknown: number;
}

export interface StatDay {
  from: number;
  runs: number;
  kinds?: Record<string, number>;
}

export interface Stats {
  from?: number;
  first_started_at?: number | null;
  total: StatRow;
  by: Record<string, StatRow[]>;
  days?: StatDay[];
  choices?: Record<string, string[]>;
}
