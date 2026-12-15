// "GitHub CI", beside Order on the Jobs box's tab row, opens one window for smart or standard CI
// (M34.7, the owner's pick: option A of docs/design-system/m34/smart-ci.html). The node default
// once, then every project CI asked about or set: what it is and where that comes from, what its
// workflow does, and Default, Smart, Standard. Under them the recent switches with their makers.
// A switch is the same `gate` request `mulebox gate on|off|clear` sends (dashboard/gate_api.py).

import { Bot, CircleCheck, CircleDashed, Copy, ListChecks, Monitor, SquareTerminal, Workflow, type LucideIcon } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { getJson, post, problemText, tokenStore } from "../../lib/api";
import { ago } from "../../lib/format";
import { MODE_WORD, changeText, flowText, following, makerKind, makerText, whereText,
         type GateBody, type GateChange, type GateProject, type Maker, type Mode } from "../../lib/gate";
import { useStore } from "../../lib/store";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { copyText } from "../../ui/Copy";
import { Segmented } from "../../ui/Segmented";
import { Window } from "../../ui/Window";

const MAKER_ICON: Record<string, LucideIcon> = { agent: Bot, dashboard: Monitor, terminal: SquareTerminal };
const SHOWN = 4;

function Who({ by, at, now }: { by?: Maker | null; at?: number; now: number }) {
  const Icon = MAKER_ICON[makerKind(by)];
  return (
    <span className="inline-flex items-center gap-1 text-sm text-ink-2">
      <Icon aria-hidden className="size-icon-s flex-none" /><span>{makerText(by)}{at ? <span className="num">, {ago(at, now)}</span> : null}</span>
    </span>
  );
}

function Row({ p, now, can, onSwitch }: { p: GateProject; now: number; can: boolean; onSwitch: (p: GateProject, to: Mode | "default") => void }) {
  const flow = flowText(p, now);
  const Icon = !flow.asks ? CircleDashed : p.mode === "standard" ? ListChecks : CircleCheck;
  const chosen = p.from === "project" ? p.mode : "default";
  return (
    <li className="gate-row">
      <div className="min-w-0">
        <p className="font-semibold break-words">{p.project}</p>
        <p className="text-sm text-ink-2"><b className="font-semibold text-ink-1">{MODE_WORD[p.mode]}</b>, {whereText(p)}</p>
        {p.own && <Who by={p.own.by} at={p.own.at} now={now} />}
      </div>
      <div className="min-w-0 text-sm">
        <p className="flex items-start gap-1">
          <Icon aria-hidden className={`status-icon mt-hair size-icon-s flex-none ${flow.asks && p.mode === "smart" ? "text-passed" : "text-ink-2"}`} />
          <span><b className="font-semibold">{flow.head}</b> <span className="text-ink-2"><WithCode text={flow.rest} codeClassName="text-xs text-ink-1" /></span></span>
        </p>
        {!flow.asks && (
          <Button className="mt-1" onClick={() => void copyText("mulebox gate status")}><Copy aria-hidden className="size-icon-s" />Copy the command</Button>
        )}
      </div>
      <Segmented small label={`GitHub CI for ${p.project}`} disabled={!can} value={chosen}
        choices={[{ value: "default", label: "Default" }, { value: "smart", label: "Smart" }, { value: "standard", label: "Standard" }]}
        onChange={(to) => onSwitch(p, to as Mode | "default")} />
    </li>
  );
}

function Switches({ changes, now }: { changes: GateChange[]; now: number }) {
  const [all, setAll] = useState(false);
  if (!changes.length) return <p className="text-sm text-ink-2">No switch yet: every project runs as the node default says.</p>;
  const shown = all ? changes : changes.slice(0, SHOWN);
  return (
    <>
      <ul className="grid gap-1">
        {shown.map((c, i) => (
          <li key={`${c.at}-${i}`} className="flex flex-wrap items-center justify-between gap-x-3 text-sm">
            <span><b className="font-semibold">{c.project ?? "Node default"}</b>{" "}
              <span className="text-ink-2">{changeText(c, changes.slice(i + 1).find((o) => o.project === c.project))}</span></span>
            <Who by={c.by} at={c.at} now={now} />
          </li>
        ))}
      </ul>
      {changes.length > SHOWN && (
        <Button className="justify-self-start" onClick={() => setAll(!all)}>{all ? `Show the last ${SHOWN}` : `Show all ${changes.length}`}</Button>
      )}
    </>
  );
}

function GateBodyView({ body, can, onSwitch, problem }: { body: GateBody; can: boolean; problem: string | null;
                                                         onSwitch: (p: GateProject | null, to: Mode | "default") => void }) {
  const now = body.now;
  const count = following(body.projects);
  return (
    <div className="@container grid gap-4">
      {problem && <p role="alert" className="text-sm font-medium">{problem}</p>}
      <div className="gate-default">
        <span className="text-sm text-ink-2">Node default</span>
        <Segmented small label="GitHub CI, the node default" disabled={!can} value={body.default.mode}
          choices={[{ value: "smart", label: "Smart" }, { value: "standard", label: "Standard" }]}
          onChange={(to) => onSwitch(null, to as Mode)} />
        <span className="text-sm text-ink-2">
          {body.default.from === "default" ? "as suggested" : <Who by={body.default.by} at={body.default.at} now={now} />}
          {body.projects.length ? `; ${count} of ${body.projects.length} projects follow it` : ""}
        </span>
      </div>
      {body.projects.length ? (
        <ul className="grid">{body.projects.map((p) => <Row key={p.project} p={p} now={now} can={can} onSwitch={onSwitch} />)}</ul>
      ) : (
        <p className="text-sm text-ink-2">No project's CI has asked the node yet. In a project, <code>mulebox gate status</code> shows the step its workflow needs.</p>
      )}
      <p className="text-sm text-ink-2">A project shows here once its CI asks the node, or once it has a setting of its own.</p>
      <section className="grid gap-2" aria-label="Recent switches">
        <h3 className="text-sm font-semibold">Recent switches</h3>
        <Switches changes={body.changes} now={now} />
      </section>
    </div>
  );
}

export function GateButton() {
  const [open, setOpen] = useState(false);
  const [body, setBody] = useState<GateBody | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const token = useStore(tokenStore);
  const opener = useRef<HTMLButtonElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const asked = useRef(0);  // only the latest read is shown
  const load = useCallback(() => {
    const mine = ++asked.current;
    return getJson<GateBody>("/api/gate").then(
      (found) => { if (mine === asked.current) { setBody(found); setProblem(null); } },
      (failure) => { if (mine === asked.current) setProblem(`Could not read the settings. ${problemText(failure)}`); });
  }, []);
  useEffect(() => { if (open) void load(); }, [open, load]);
  // One switch at a time: the controls wait while one is sent, so answers never cross.
  const onSwitch = async (p: GateProject | null, to: Mode | "default") => {
    if (sending) return;
    setSending(true);
    setProblem(null);
    try {
      await post("/api/gate", p ? { project: p.project, mode: to } : { default: true, mode: to });
      await load();
    } catch (failure) {
      setProblem(`Not switched. ${problemText(failure)}`);
    } finally {
      setSending(false);
      // A project given back to the default with no question of its own leaves the list.
      if (!box.current?.contains(document.activeElement)) box.current?.querySelector<HTMLElement>("[role=radio][tabindex='0']")?.focus();
    }
  };
  return (
    <>
      <Button ref={opener} aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Workflow aria-hidden className="size-icon-s" />GitHub CI
      </Button>
      {open && (
        <Window title="GitHub CI" opener={opener} onClose={() => setOpen(false)}
          note="Smart: a project's CI asks the node whether exactly these files already passed the full job, and skips what did. Standard: every CI job runs.">
          {body ? <div ref={box}><GateBodyView body={body} can={Boolean(token) && !sending} onSwitch={(p, to) => void onSwitch(p, to)} problem={problem} /></div>
            : <p role="status" className="text-ink-2">{problem ?? "Loading"}</p>}
        </Window>
      )}
    </>
  );
}
