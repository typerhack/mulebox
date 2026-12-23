// "Where jobs go", the first part of Nodes in the Settings window (M27.11, the owner's pick: option
// A of docs/design-system/m27/placement.html): a list of nodes per system, tried from the top, with
// the wait between two, then what agents may pick. Every edit waits for the window's Save; one that
// sends more source away from home asks the owner's code under its list. A system whose order the
// owner has not set says how its jobs are shared, and a set one can go back to that.

import { Apple, Bot, Terminal } from "lucide-react";

import { tokenStore } from "../../lib/api";
import { plural } from "../../lib/format";
import { systemName } from "../../lib/placement";
import { useStore } from "../../lib/store";
import type { Machine } from "../../lib/types";
import { AGENTS, dropEdit, editOrder, editPicks, movedMeanwhile, picksOf, stepsOf, usePlacement } from "../../state/placementEdits";
import { useOrderAsks } from "../../state/orderAnswers";
import { Button } from "../../ui/Button";
import { CodeAsk } from "./CodeAsk";
import { NodeOrder } from "./NodeOrder";
import { OrderAskRow } from "./OrderAskRow";
import { PickLevel } from "./PickLevel";

function Meanwhile({ which }: { which: string }) {
  return (
    <div role="alert" className="mir-alone">
      <span><b>Changed meanwhile.</b> Your changes started from what it was, so Save would be refused. Drop them to see it as it is now, then make them again.</span>
      <Button className="flex-none" onClick={() => dropEdit(which)}>Drop my changes</Button>
    </div>
  );
}

export function WherePane({ machines }: { machines: Machine[] }) {
  const state = usePlacement(), asks = useOrderAsks();
  const can = Boolean(useStore(tokenStore)) && !state.busy;
  const { body, problem } = state;
  if (!body) return <p role={problem ? "alert" : "status"} className="text-ink-2">{problem ?? "Loading"}</p>;
  const systems = Object.keys(body.systems);
  const picks = picksOf(state)!;
  const nodes = systems.flatMap((system) => body.systems[system].steps.map((step) => step.node));
  return (
    <div className="grid gap-5">
      {problem && !state.needs && <p role="alert" className="text-sm font-medium">{problem}</p>}
      {systems.map((system) => {
        const steps = stepsOf(state, system), { chosen } = body.systems[system];
        const edited = system in state.orders, reset = state.orders[system]?.steps === null;
        const Icon = system === "macos" ? Apple : Terminal;
        const atHome = steps.filter((step) => !step.far).length;
        return (
          <section key={system} className="grid gap-2" aria-label={`${systemName(system)} jobs`}>
            <h4 className="flex flex-wrap items-center gap-x-2 font-semibold">
              <Icon aria-hidden className="size-icon text-ink-2" />{systemName(system)} jobs
              <small className="text-sm font-normal text-ink-2">{plural(steps.length, "node")}{steps.length > 1 ? ", tried from the top" : ""}</small>
            </h4>
            {asks.filter((ask) => ask.system === system).map((ask) => (
              <div key={ask.at} className="ord-ask"><Bot aria-hidden className="mt-hair size-icon flex-none text-warning" /><OrderAskRow ask={ask} inSettings /></div>
            ))}
            {movedMeanwhile(state, system) && <Meanwhile which={system} />}
            {!reset && <NodeOrder system={system} steps={steps} machines={machines} can={can} onChange={(next) => editOrder(system, next)} />}
            {state.needs === system && <CodeAsk which={system} />}
            {reset ? (
              <p className="text-sm text-ink-2">Your order goes once you save. <button type="button" className="font-medium text-ink-1 underline" onClick={() => dropEdit(system)}>Keep it</button></p>
            ) : chosen && can && steps.length > 1 ? (
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Button onClick={() => editOrder(system, null)}>Remove this order</Button>
                <span className="text-sm text-ink-2">Nodes at home then share the jobs, and nodes in other places come last.</span>
              </div>
            ) : !chosen && !edited && atHome > 1 ? (
              <p className="max-w-read text-sm text-ink-2">You have set no order, so nodes at home share the jobs: the one that holds the branch's folder first, then the one with more room. Move a node to set one.</p>
            ) : null}
          </section>
        );
      })}
      {movedMeanwhile(state, AGENTS) && <Meanwhile which={AGENTS} />}
      <PickLevel value={picks} nodes={nodes} can={can} onChange={editPicks} />
      {state.needs === AGENTS && <CodeAsk which={AGENTS} />}
    </div>
  );
}

// With one node there is no order to set and nothing for an agent to pick: one sentence, on the
// node's own settings, and how the page comes to life.
export function OneNode({ name }: { name: string }) {
  return (
    <div className="mir-alone">
      <Terminal aria-hidden className="mt-hair size-icon flex-none text-ink-2" />
      <span><b>Every job runs on {name}, your only node.</b> With a second one you set here which node jobs try first. Add one at home with <code>mulebox setup &lt;host&gt;</code>.</span>
    </div>
  );
}
