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
  saved?: Saved;
  images?: ImageStats;
}

// `images`: what each source of Docker images gave, in the order they are asked (coordinator/image_tries.py, M33.20).
export interface ImageSource {
  source: string;
  place: number | null;   // in the list shown; null for one only projects have, or that left the lists
  projects: string[];
  left: boolean;
  asked: number;
  served: number;
  bytes: number;          // at least, of the served images whose size is known
  unsized: number;        // served, size not known
  speed: number | null;   // bytes a second
  waited_s: number;       // on tries that failed
  passed_on: { absent: number; lost: number; refused: number; failed: number };
}
export interface ImageStats { since: number | null; hub_alone: boolean; sources: ImageSource[]; unserved: number }

// `saved`: time saved apart from job minutes (coordinator/time_saved.py, M34.6).
export interface SavedCi {
  project: string;
  job: string;
  asked: number;
  yes: number;
  seconds: number;
  no_length: number;
  usual_s: number | null;
}

export interface SavedRelated {
  project: string;
  narrows: string | null;
  runs: number;
  seconds: number;
  estimate_s: number;
  estimated_s: number;
  no_estimate: number;
  usual_s: number | null;
}

export interface Saved {
  ci: { asked: number; yes: number; seconds: number; no_length: number; by: SavedCi[] };
  related: { runs: number; seconds: number; estimate_s: number; estimated_s: number; no_estimate: number; since: number | null; by: SavedRelated[] };
  since: number | null;
}
