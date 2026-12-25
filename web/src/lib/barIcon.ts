// mulebox's icon in each machine's desktop bar (M31.6; docs/desktop-bar.md), without React: the shape
// of `GET /api/bar-icon`, what each state is called, and the one command that changes it.

export type IconState = "on" | "until-login" | "for-good" | "none" | "stopped" | "unknown";
export interface IconRow {
  name: string;
  node: boolean;               // a node with a desktop; else a dev machine
  here: boolean;               // the node that serves this page, the only one it can switch
  os: "linux" | "macos" | null;
  state: IconState;
  notify: boolean | null;      // null: a Mac, which has none, or not known
  version: string | null;
  seen_at: number | null;
  notes?: string[];
}
export interface BarIconBody { here: string | null; machines: IconRow[]; show_count: boolean; editable: boolean; now: number }

export const STATE_NAME: Record<IconState, string> = {
  on: "In the bar", "until-login": "Hidden until the next login", "for-good": "Hidden for good",
  none: "Not installed", stopped: "Not running", unknown: "Not known",
};
export const COUNT_NAME = "Show how many jobs are running";
export const COUNT_SAYS = "A small number beside the icon when more than one job runs, on every machine that has the icon. KDE shows it when you point at the icon.";
export const INSTALL = "mulebox tray install";
export const ASK_AGENT = `Install the mulebox icon in this machine's bar (${INSTALL}).`;

// What to run on `row`'s machine, and the words before it.
export function fix(row: IconRow): { says: string; command: string } {
  const { name, state, version } = row;
  if (state === "until-login") return { says: `It comes back by itself at the next login. Sooner, on ${name} run`, command: "mulebox tray show" };
  if (state === "for-good") return { says: `To bring it back, on ${name} run`, command: "mulebox tray show" };
  if (state === "stopped") return { says: `Its program stopped. To start it again, on ${name} run`, command: "mulebox tray show" };
  if (state === "unknown") return { says: `Its mulebox${version ? `, ${version},` : ""} cannot say. Upgrade mulebox on ${name}, then run`, command: INSTALL };
  return state === "on" ? { says: `To hide it, on ${name} run`, command: "mulebox tray hide" } : { says: `On ${name}, run`, command: INSTALL };
}

export const isOn = (row: IconRow) => row.state === "on";

export function barIconWords(body: BarIconBody | null): string {
  if (!body) return "Reading";
  const all = body.machines.length, on = body.machines.filter(isOn).length;
  if (!all) return "No desktop heard yet";
  if (on) return on < all ? `On ${on} of ${all} machines` : all === 1 ? `On ${body.machines[0].name}` : `On all ${all} machines`;
  const some = (...states: IconState[]) => body.machines.some((row) => states.includes(row.state));
  return some("stopped") ? "Not running" : some("until-login", "for-good") ? "Hidden" : some("none") ? "Not installed" : "Not known";
}
