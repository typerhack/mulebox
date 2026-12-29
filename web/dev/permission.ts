// The questions of dev machines away from home (M36.5), for `npm run dev`: the scene `ask` is the node's
// dashboard with one question that waits, a permission given from away, codes locked and a machine revoked;
// `ask-more` has two questions and two permissions; `away-ask` is the page a dev machine opens from
// away. Each state of the question's own page is an address: #/ask/ask-00000000000N, N as below.
// Any six digits are a right code but 000000. Every name is an example.

const WHICH = process.env.MULEBOX_MOCK_SCENE ?? "";
const home = WHICH === "ask" || WHICH === "ask-more", from = WHICH === "away-ask";
const now = () => Date.now() / 1000;
type Body = Record<string, any>;  // eslint-disable-line @typescript-eslint/no-explicit-any

const DAY = 86400;
const one = (n: number, more: Body = {}): Body => ({ id: `ask-${String(n).padStart(12, "0")}`, kind: "compose", about: "example-app", device: "alice-laptop",
  state: "waiting", first_asked: now() - 120, last_asked: now() - 120, until: now() + 7 * DAY, job_waits: true, ...(from ? {} : { known: true }), ...more });
const asks: Body[] = [
  one(1), one(2, { job_waits: false, last_asked: now() - 1900 }), one(3, { state: "allowed" }), one(4, { state: "declined", until: now() + 6 * DAY }),
  one(5, { kind: "project", about: "docs-site", ...(from ? {} : { known: false }) }), one(6, { state: "ended" }), one(7, { state: "taken_back" })];
const row = (what: string, about: string | null, more: Body = {}): Body => ({ id: `${what}:${about}`, at: now() - 2400, what, about, device: "alice-laptop",
  fingerprint: "SHA256:7f3a91c2", by: "alice-laptop from away", away: true, ...more });
let news = [row("compose", "example-api"), ...(WHICH === "ask-more" ? [row("project", "docs-site")] : []),
  row("locked", null), row("revoked", null, { device: "alice-old-laptop", fingerprint: "SHA256:9e11b0c4" })];

export function permissionLive(): Body {
  const waiting = asks.filter((ask) => ask.state === "waiting" && (ask.id.endsWith("1") || (WHICH === "ask-more" && ask.id.endsWith("5"))));
  return { permission_asks: home || from ? waiting : [], access_news: home ? news : [] };
}

export function permissionRead(id: string | null): Body | null { return asks.find((ask) => ask.id === id) ?? null; }

export function permissionPost(path: string, said: Body): [number, Body] {
  if (path.endsWith("/seen")) { news = news.filter((n) => !said.ids.includes(n.id)); return [200, { seen: said.ids.length }]; }
  if (path.endsWith("/take")) { news = news.filter((n) => n.what !== said.kind || n.about !== said.project); return [200, { ok: true }]; }
  const ask = permissionRead(said.id);
  if (!ask) return [404, { error: "remote.ask_unknown" }];
  if (ask.state !== "waiting") return [200, ask];
  if (said.answer === "allow" && said.code === "000000") return [409, { error: "remote.code_wrong", message: "that code is wrong; type the one your app shows now" }];
  ask.state = said.answer === "allow" ? "allowed" : "declined";
  return [200, ask];
}
