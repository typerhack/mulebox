// The `relay` scene for `npm run dev` (MULEBOX_MOCK_SCENE=relay, M27.21): transfers through the
// relay in every state design-system/m27/transfer-progress.html draws. Waiting rows: a snapshot
// moving with a resume, one with no byte for 34 s, a connection dropped, a delta just started, one
// all sent; a finished job whose kept files are being fetched (its page shows the route reversed).
// relayTick moves the moving ones as the node's counts would.

import { job, type MockJob } from "./fixtures.ts";

const now = () => Date.now() / 1000;
const MB = 1e6;
type More = Record<string, unknown>;
const DEVICE = "alice-laptop";

const sending = (done: number, total: number, more: More = {}) => ({
  kind: "upload", device: DEVICE, bytes: done, total, bytes_s: 96_000, started_at: now() - 240,
  updated_at: now(), resumes: 0, state: "moving", quiet_s: 0, ...more });
const away = (id: string, transfer: More | null, more: More = {}) =>
  job(id, { state: "uploading", section: "queued", can_run_on: ["build-1"], needs: ["isolated", "walled"],
            via_relay: DEVICE, client_os: "macOS", ...(transfer ? { transfer } : {}), ...more });

export function relayScene() {
  const running = [
    job("A41F9C", { state: "running", worker: "build-1", started_at: now() - 134, elapsed_s: 134, usual_s: 240,
                    section: "running", doing: { stage: "command", cpu_pct: 320 } }),
  ];
  const queued: MockJob[] = [
    away("R00001", sending(12.4 * MB, 40.2 * MB, { resumes: 1 }), { branch: "fix/login-form" }),
    away("R00002", sending(21.6 * MB, 40.2 * MB, { bytes_s: null, quiet_s: 34, updated_at: now() - 34 }),
         { project: "example-api", job: "test", branch: "fix/timeouts" }),
    away("R00003", sending(8.1 * MB, 40.2 * MB, { bytes_s: null, state: "dropped", quiet_s: 95, updated_at: now() - 95 }),
         { project: "example-worker", branch: "chore/deps" }),
    away("R00004", { ...sending(0.2 * MB, 3.4 * MB), kind: "delta", bytes_s: null }, { job: "lint", branch: "fix/login-form" }),
    away("R00005", { ...sending(40.2 * MB, 40.2 * MB), state: "done" }, { state: "queued", job: "build" }),
    job("W00006", { section: "queued", can_run_on: ["build-1"], needs: [], project: "example-site", branch: "main" }),
  ];
  const recent: MockJob[] = [
    job("F1E7C2", { state: "finished", outcome: "passed", shown_state: "passed", worker: "build-1", section: "recent",
                    started_at: now() - 900, finished_at: now() - 600, elapsed_s: 300, duration_s: 300, exit_code: 0,
                    via_relay: DEVICE, job: "e2e", branch: "fix/login-form",
                    transfer: { ...sending(3.1 * MB, 9.8 * MB), kind: "download", bytes_s: 7_200 } }),
  ];
  return { running, queued, recent, machines: { "build-1": { slots: 1, state: "busy" } } };
}

// The moving ones go on: the node's count every 2 s at their speed, until the whole is there.
export function relayTick(queue: { queued: MockJob[]; recent: MockJob[] }) {
  for (const row of [...queue.queued, ...queue.recent]) {
    const t = row.transfer as { bytes: number; total: number; bytes_s: number | null; state: string; updated_at: number } | undefined;
    if (!t || t.state !== "moving" || !t.bytes_s) continue;
    t.bytes = Math.min(t.total, t.bytes + t.bytes_s * 2);
    t.updated_at = now();
    if (t.bytes >= t.total) t.state = "done";
  }
}
