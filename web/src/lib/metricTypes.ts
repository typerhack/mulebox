// A node's resource samples for the graphs (docs/interfaces-m2.md, /api/metrics), apart from
// types.ts so that file stays small.

export interface Disk {
  roots: string[];
  total: number;
  used: number;
  free: number;
}

export interface Sample {
  t: number;
  cpu?: number[] | null;
  memory?: { total: number; available: number; used: number } | null;
  swap?: { total: number; used: number } | null;
  jobs_memory?: number | null;
  docker_disk?: number | null;
  self?: { cpu: number; rss: number } | null;
  disk?: Disk[] | null;
  docker?: number | null;
  viewers?: number | null;
}

export interface MachineMetrics {
  machine?: string;
  host?: boolean;
  last_seen?: number | null;
  history: Sample[];
}
