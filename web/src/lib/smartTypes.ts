// What the node answered a smart CI run (coordinator/smart_answers.py), apart from types.ts so
// that file stays small.

// A step as the node names it: its name and the second it started (the runner's diary), so the
// page finds it in a log cut to its end, where a name's place among namesakes would shift.
export interface StepRef {
  name: string;
  started_at: number;
}

export interface SmartAnswer {
  passed: boolean;
  why: string;
  job: string;                 // the mulebox job CI asked about, such as check
  job_id: string | null;       // the run the answer rests on
  asked_at: number;
  usual_s: number | null;      // that job's usual length when the node said yes
  passed_at?: number | null;   // a yes: when the run it rests on finished
  took_s?: number | null;      // a yes: how long that run took (M34.8; a node before 1.138 does not say)
  // Only where proven (coordinator/skip_proof.py, M34.8); a node before 1.138 sends neither, and
  // then nothing is claimed.
  asked_in?: StepRef | null;   // the step that asked
  skipped?: StepRef[];         // the steps this answer skipped
}
