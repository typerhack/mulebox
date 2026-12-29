// Several relays in the dev server's remote-access scenes (M36.4), as the gateway would keep them:
//   remote-several: three on the node: main on for a time, studio always connected, spare off and a backup.
//   remote-several-lost: the same with studio stopped on its VPS while it is on.
//   remote-several-broken: the same, where the node cannot read the files of the third.
//   remote-decoy: the decoys on the VPSes of main and studio were used, once and many times; spare had one and lost it (decoysUsed, decoysOff).
//   remote-decoy-off: main does not take its decoy, and spare lost its own.
//   remote-plain: the page came over plain HTTP, so no home token is typed on it.
// `away-several` is a dev machine's own page with two of them (relaySwitch.ts, away.ts).

type Body = Record<string, any>;  // eslint-disable-line @typescript-eslint/no-explicit-any
const now = () => Date.now() / 1000;
const HOUR = 3600, DAY = 86400;
const WHICH = process.env.MULEBOX_MOCK_SCENE ?? "";
const DECOY = WHICH === "remote-decoy", OFF = WHICH === "remote-decoy-off";
export const SEVERAL = WHICH.includes("several") || DECOY || OFF;
const line = (up: boolean, more: Body = {}) => ({ connected: up, connected_since: up ? now() - 3 * HOUR : null, last_error: null, last_error_kind: null, relay_until: null, ...more });
const off = () => ({ on: false, until: null, always: false, since: null, set_by: null });

const LOST = WHICH === "remote-several-lost";
const BROKEN = WHICH === "remote-several-broken";
export const relays: Body[] = SEVERAL ? [
  { id: "first", name: "main", named: true, host: "m.example.com", away: { on: true, always: false, since: now() - DAY, until: now() + 9 * HOUR, set_by: "alice-laptop at home" }, service: line(true) },
  { id: "3f1c9a5b7d2e4860", name: "studio", named: true, host: "relay.example.net", away: { on: true, always: true, since: now() - 9 * DAY, until: null, set_by: "the owner on the dashboard" },
    service: LOST ? line(false, { last_error: "the relay is off, or no longer knows this node", last_error_kind: "remote.relay_off" }) : line(true) },
  { id: "b82d0c6e19f4a735", name: "relay.example.org", named: false, host: "relay.example.org", away: off(), service: line(!BROKEN),
    broken: BROKEN ? "the gateway's store: relays/b82d0c6e19f4a735/always.json: expected value at line 1 column 1" : null },
] : [];
for (const one of relays) one.url = `wss://${one.host}`;
let used: Body[] = DECOY ? [
  { relay: "first", name: "main", host: "m.example.com", count: 1, through: 1, first: now() - 300, last: now() - 300, from: "192.0.2.44" },
  { relay: "3f1c9a5b7d2e4860", name: "studio", host: "relay.example.net", count: 148, through: 148, first: now() - DAY, last: now() - 2 * HOUR, from: "2001:db8:4f3a:19c2:7d11:80ff:fe21:67ab" }] : [];
export const decoysUsed = () => used;
relays.forEach((one, n) => {
  const uses = used.find((row) => row.relay === one.id);
  one.decoy = (DECOY || OFF) && n === 2 ? { lost: true } : OFF && n === 0 ? { listed: false, refused: true, total: 0 }
    : DECOY ? { listed: true, total: uses?.count, last: uses?.last } : null;
});
export const decoysOff = () => relays.filter((one) => one.decoy?.lost || one.decoy?.refused)
  .map((one) => ({ relay: one.id, name: one.name, host: one.host, why: one.decoy.lost ? "lost" : "refused" }));
const USES: Record<string, string[]> = SEVERAL
  ? { "alice-laptop": ["first", "3f1c9a5b7d2e4860"], "alice-desktop": ["first"], "alice-mini": ["3f1c9a5b7d2e4860", "b82d0c6e19f4a735"], "office-1": ["first", "b82d0c6e19f4a735"], "office-2": ["3f1c9a5b7d2e4860"] } : {};

// The rows with who uses each, and the machines with what each uses, in the body of `GET /api/remote`.
export function withRelays(state: Body): Body {
  if (!state.features.includes("relays-v1") || !state.relay) return state;
  if (!SEVERAL && !relays.length) {
    relays.push({ id: "first", name: state.relay.slice(6), named: false, host: state.relay.slice(6) });
  }
  if (relays.length === 1) Object.assign(relays[0], { away: state.away, service: state.service });
  const trusted = (list: Body[]) => list.filter((one) => one.state === "trusted");
  const uses = (one: Body) => USES[one.name] ?? ["first"];
  const users = (id: string, list: Body[], role: string) => trusted(list).filter((one) => uses(one).includes(id)).map((one) => ({ name: one.name, role, backup: uses(one)[0] !== id }));
  const marked = (list: Body[]) => list.map((one) => ({ ...one, relays: uses(one), relays_heard: one.name === "alice-mini" ? uses(one).slice(0, 1) : uses(one) }));
  return { ...state, devices: marked(state.devices), nodes: marked(state.nodes),
           relays: relays.map((one) => ({ ...one, users: [...users(one.id, state.nodes, "node"), ...users(one.id, state.devices, "device")] })) };
}

// With several on, the header counts them.
export function countRoute(): Body | null {
  const on = relays.filter((one) => one.away.on);
  if (relays.length < 2 || on.length < 2) return null;
  const up = on.filter((one) => one.service.connected);
  return { state: up.length ? "away" : "unreachable", until: null, count: on.length, lost: on.length - up.length };
}

// What is said of one relay by its id; undefined leaves it to the scenes with one.
export function relayPost(path: string, said: Body, needsCode: (code: unknown) => Body | null): Body | null | undefined {
  const found = relays.find((one) => one.id === said.relay);
  if (path.endsWith("/decoy-seen")) {
    used = used.filter((one) => one.relay !== said.relay);
    return null;
  }
  if (path.endsWith("/decoy") && found) {
    const refused = needsCode(said.code);
    if (!refused) found.decoy = { listed: true, total: 0 };
    return refused;
  }
  if (path.endsWith("/relay-name") && found) {
    Object.assign(found, { name: said.name ?? found.host, named: Boolean(said.name) });
    return null;
  }
  if (path.endsWith("/relay-remove") && found) {
    relays.splice(relays.indexOf(found), 1);
    for (const name of Object.keys(USES)) USES[name] = USES[name].filter((id) => id !== found.id);
    return null;
  }
  if (path.endsWith("/device-relays")) {
    const added = said.set.some((id: string) => !USES[said.name].includes(id) && relays.find((one) => one.id === id)?.away.on);
    const refused = added ? needsCode(said.code) : null;
    if (!refused) USES[said.name] = said.set;
    return refused;
  }
  if (said.add && relays.length) {
    const refused = needsCode(said.code);
    if (refused) return refused;
    const host = said.url.replace(/^wss:\/\//, "");
    relays.push({ id: Date.now().toString(16).padStart(16, "0"), name: said.name ?? host, named: Boolean(said.name), host,
                  away: { on: true, always: Boolean(said.always), since: now(), until: said.always ? null : now() + said.seconds, set_by: "the owner on the dashboard" }, service: line(true) });
    return null;
  }
  if (!found || relays.length < 2) return undefined;
  if (path.endsWith("/away-off")) {
    Object.assign(found, { away: off(), service: line(false) });
    return null;
  }
  if (path.endsWith("/on")) {
    const refused = needsCode(said.code);
    if (!refused) Object.assign(found, { away: { on: true, always: Boolean(said.always), since: now(), until: said.always ? null : now() + said.seconds, set_by: "the owner on the dashboard" }, service: line(true) });
    return refused;
  }
  return undefined;
}
