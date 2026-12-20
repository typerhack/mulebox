// What the internet's tests share (features/internet/, features/notices/): a node's report in
// each state, out 14 minutes, checked 12 s ago, and a node that carries it.

import type { Internet, NetState } from "../../lib/internet";
import type { Machine } from "../../lib/types";

export const NOW = Date.now() / 1000;
export const SINCE = NOW - 14 * 60;
const HOSTS: [string, string][] = [["registry-1.docker.io", "docker-hub"], ["pypi.org", "pypi"], ["registry.npmjs.org", "npm"], ["github.com", "github"]];

export function net(state: NetState, more: Partial<Internet> = {}): Internet {
  const down = (index: number) => state === "out" || (state === "partly" && index === 0);
  return { state, since: SINCE, checked_at: NOW - 12, round: 40, every_s: 30, stale: false,
           hosts: HOSTS.map(([host, use], index) => ({ host, use, ok: !down(index), ms: down(index) ? null : 40 + index, error: down(index) ? "no answer" : null, since: SINCE })),
           ...more };
}
export const node = (name: string, internet: Internet | null, more: Partial<Machine> = {}): Machine =>
  ({ name, state: "available", slots: 2, free_slots: 2, capabilities: [], jobs: [], internet, ...more });
