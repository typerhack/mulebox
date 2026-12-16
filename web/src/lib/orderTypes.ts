// The order of the line as the API gives it (docs/interfaces-m1.md, `queue_rules`; design.md,
// Order of the line, Order modes and the quick lane): why a waiting row stands where it does,
// and the rules with their mode.

export interface OrderPart {
  rule: "project" | "branch" | "github" | "workflow" | "waited" | string;
  name?: string;
  minutes?: number;
  over?: number;
  level: number;
}

export interface Order {
  by_hand?: boolean;
  // Who put it there (coordinator/line_why.py, moved_by): an agent by name, the dashboard, a
  // person by hand, or mulebox itself for an upgrade; `boost` when the row is boosted.
  moved?: { side: string; job_id?: string | null; in_line?: boolean;
            by?: "agent" | "dashboard" | "hand" | "system"; agent?: string; boost?: boolean } | null;
  level?: number;
  levels?: OrderPart[];
  turn?: number | null;
  usual_s?: number | null;
  counted_as_s?: number | null;
  // With the quick lane in force (M16.11): whether the row is quick or was passed once, and
  // what it is judged on.
  quick?: boolean;
  passed?: boolean;
  runs?: number;
  limit_s?: number;
  longest_s?: number;
  workflow_unknown?: boolean;
}

export type Mode = "arrival" | "quick" | "custom";

// The order rules of the line (`GET|POST /api/queue/rules`). The mode and the quick lane's
// fields are absent from a coordinator before M16.11.
export interface Rules {
  projects: Record<string, number>;
  branches: Record<string, number>;
  workflows: Record<string, number>;
  github: number;
  aging_min: number;
  shortest_first: boolean;
  fair_turns: boolean;
  mode?: Mode;
  quick_lane?: boolean;
  quick_limit_s?: number;
  quick_place?: boolean;
}

// A known project's use: when its latest job or GitHub run started, and how many it had in the
// last seven days.
export interface ProjectActivity { name: string; last_run: number | null; runs_7d: number }

// What a waiting job would be judged on by the quick lane, whatever the limit.
export interface QuickFacts { runs: number; longest_s: number | null; can: boolean }

export interface RulesBody {
  rules: Rules;
  defaults: Rules;
  in_force?: Rules;                      // the rules as the mode applies them (M16.11)
  modes?: Mode[];                        // the modes this coordinator knows; absent before M16.11
  quick_limit?: { min: number; max: number };
  quick_now?: { min_runs: number; waiting: QuickFacts[] };  // the dashboard's own, for the count
  levels: { min: number; max: number; words: Record<string, number> };
  projects: string[];
  project_activity?: ProjectActivity[];  // absent from a coordinator before 1.17.7
  retired?: string[];                    // projects retired now (M33.4): their levels stay, not listed
  now?: number;
}
