// What projects keep fresh for `npm run dev` (M16.23): the moment of docs/design-system/m16/data-fresh.html
// (a failure, a copy too old, one switched off, a fetch going), and what dashboard/fresh_data_api.py does.

const now = () => Date.now() / 1000;
const H = 3600, D = 24 * H, MB = 1e6;
const TRIVY = 'trivy image --download-db-only --timeout 1h --cache-dir "$MULEBOX_DATA_DIR"';
type Row = { project: string; name: string; asked: boolean; fetching_since: number | null; copy_at: number | null; failed: object | null; every_s: number; due_at: number | null; [key: string]: unknown };

function row(project: string, name: string, fetch: string, every_s: number, max_age_s: number, age: number | null, more: object = {}): Row {
  const copy_at = age === null ? null : now() - age;
  return { project, name, fetch, every_s, max_age_s, copy_at, size: age === null ? null : 612 * MB, took_s: age === null ? null : 220,
           due_at: copy_at === null ? now() : copy_at + every_s, used_at: now() - 720, failed: null, fetching_since: null, asked: false, ...more };
}
const CLAM = 'docker run --rm -v "$MULEBOX_DATA_DIR:/data" clamav/clamav:1.4 freshclam --datadir=/data';
const ROWS: Record<string, Row[]> = {
  "build-1": [
    row("example-app", "trivy", TRIVY, 6 * H, 3 * D, 2.2 * H),
    row("example-app", "clamav", CLAM, D, 4 * D, 31 * H, { size: 238 * MB, due_at: now() + 2100, failed: { at: now() - 1500, tries: 3, why: "curl: (28) Operation timed out after 300 s" } }),
    row("example-org__api", "trivy", TRIVY, 6 * H, D, 33 * H, { due_at: now() + 3900, failed: { at: now() - 600, tries: 6, why: "FATAL: failed to download vulnerability DB: connection reset by peer" } }),
    row("example-org__api", "sentence-model", 'curl -fsSL https://models.example.com/sentence-v3.tar.gz | tar -xz -C "$MULEBOX_DATA_DIR"', 7 * D, 14 * D, 9 * D, { size: 1300 * MB, took_s: 668 }),
    row("docs-site", "geoip", 'curl -fsS https://data.example.com/geoip.mmdb -o "$MULEBOX_DATA_DIR/geoip.mmdb"', D, 4 * D, null),
  ],
  "build-2": [
    row("example-app", "trivy", TRIVY, 6 * H, 3 * D, 6.1 * H, { fetching_since: now() - 130 }),
    row("example-app", "clamav", CLAM, D, 4 * D, 24.3 * H, { size: 238 * MB }),
  ],
};
let off: [string, string][] = [["example-org__api", "sentence-model"]];
const empty = process.env.MULEBOX_MOCK_SCENE !== "fresh";

export const freshOf = (node: string): Row[] => (empty ? [] : ROWS[node] ?? ROWS["build-1"].slice(0, 1));
export const dataOff = () => (empty ? [] : off);

export function freshChange(given: Record<string, string>, changed: () => void): { off: [string, string][] } | [number, string] {
  const { action, node, project, name } = given;
  if (action === "fetch") {
    const found = (ROWS[node] ?? []).find((one) => one.project === project && one.name === name);
    if (!found) return [404, `${node} keeps no '${name}' of ${project}`];
    setTimeout(() => { found.fetching_since = now(); changed(); }, 4000);
    setTimeout(() => { Object.assign(found, { fetching_since: null, failed: null, copy_at: now(), due_at: now() + found.every_s }); changed(); }, 12000);
    return { off };
  }
  off = off.filter(([p, n]) => p !== project || n !== name);
  if (action === "off") off = [...off, [project, name]];
  setTimeout(changed, 0);
  return { off };
}
