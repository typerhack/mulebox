// The switches of the line as a ladder, strongest first, so which rule wins is on the page:
// each step only breaks the ties of the one above (docs/design.md, Order of the line, Order
// modes and the quick lane). The Rules category of the Order window. The two steps that are
// always on carry a lock. Under Arrival and Quick jobs first the three switches show what the
// choice sets, out of the accent; moving one takes the choice to Custom, with one press to undo.
// Levels and aging count in every choice.

import { Clock, Flag, Hand, Hourglass, Lock, Rabbit, Repeat, Timer, Undo2, type LucideIcon } from "lucide-react";
import { useId, type ReactNode } from "react";

import { MAX_AGING_MIN, levelsSet } from "../../lib/order";
import { SWITCH_WORDS, inForce, modeName, undoKind, type SwitchName } from "../../lib/orderMode";
import { useStore } from "../../lib/store";
import type { Rules, RulesBody } from "../../lib/types";
import { editRules, flipSwitch, orderStore, undoMove } from "../../state/order";
import { Stepper } from "../../ui/Stepper";
import { Switch } from "../../ui/Switch";
import { QuickSet } from "./QuickSet";

interface Props { body: RulesBody; draft: Rules; readOnly: boolean; labelledBy: string; onLevels?: () => void }

const Always = () => (
  <span title="Always on" className="inline-flex items-center gap-1 text-sm whitespace-nowrap text-ink-2">
    <Lock aria-hidden className="size-icon-s" />Always
  </span>
);

interface StepProps { rank: number; Icon: LucideIcon; name: string; nameId?: string; hint: ReactNode; control?: ReactNode; children?: ReactNode }

const Step = ({ rank, Icon, name, nameId, hint, control, children }: StepProps) => (
  <li>
    <span aria-hidden className="rank num text-right font-mono text-sm text-ink-2">{rank}</span>
    <Icon aria-hidden className="size-icon" />
    <span className="grid min-w-0">
      <b id={nameId} className="font-semibold">{name}</b>
      <small className="text-sm text-ink-2">{hint}</small>
    </span>
    {control ?? <span />}
    {children && <div className="under">{children}</div>}
  </li>
);

// The choice just went to Custom because a switch was moved: said once, with its undo.
function Moved() {
  const { moved, draft } = useStore(orderStore);
  if (!moved || !draft) return null;
  const words = SWITCH_WORDS[moved.name], all = undoKind(draft, moved) === "all";
  return (
    <p role="status" className="flex items-start gap-1 text-sm">
      <Undo2 aria-hidden className="mt-hair size-icon-s flex-none" />
      <span>
        The choice moved from {modeName(moved.from)} to Custom when you turned {words} {moved.on ? "on" : "off"}.{" "}
        <button type="button" className="font-medium text-ink-1 underline" onClick={undoMove}>
          {all ? "Undo" : `Turn ${words} ${moved.on ? "off" : "on"} again`}
        </button>
        {!all && " (what you switched since stays)"}
      </span>
    </p>
  );
}

export function OrderRules({ body, draft, readOnly, labelledBy, onLevels }: Props) {
  const id = useId();
  const aging = draft.aging_min > 0;
  const set = levelsSet(draft);
  const usualAging = body.rules.aging_min || body.defaults.aging_min || 30;
  const modes = Boolean(body.modes && draft.mode);       // a coordinator before M16.11 has only the switches
  const preset = modes && draft.mode !== "custom";       // the choice sets the switches
  const on = inForce(draft);
  const moved = useStore(orderStore).moved;
  const toggle = (name: SwitchName, label: string) => (
    <Switch checked={Boolean(on[name])} labelledBy={`${id}-${label}`} describedBy={preset ? `${id}-note` : undefined}
      disabled={readOnly} quiet={preset} onChange={(next) => flipSwitch(name, next)} />
  );
  const after = modes ? 3 : 2;  // the ranks after the quick lane, which an older node lacks
  return (
    <div className="grid gap-3">
      {(preset || moved) && (
        <div className="grid gap-1">
          {preset && <p id={`${id}-note`} className="text-sm text-ink-2">As {modeName(draft.mode)} sets them. Changing one moves the choice to Custom.</p>}
          <Moved />
        </div>
      )}
      <ol aria-labelledby={labelledBy} className="ladder">
        <Step rank={1} Icon={Hand} name="By hand" control={<Always />}
          hint="A job you move with the arrows stays where you put it." />
        <Step rank={2} Icon={Flag} name="Levels"
          control={onLevels ? <button type="button" className="num text-sm font-medium whitespace-nowrap text-ink-1 underline" onClick={onLevels}>{set ? `${set} set` : "none set"}</button>
            : <span className="num text-sm text-ink-2">{set ? `${set} set` : "none set"}</span>}
          hint="A job's levels add up: its project, branch, workflow, GitHub runs, then time waited. The higher sum goes first.">
          <div className="rule-row border-t border-line pt-2">
            <Hourglass aria-hidden className="mt-hair size-icon self-start" />
            <span className="grid min-w-0">
              <b id={`${id}-aging`} className="font-semibold">Aging</b>
              <small className="text-sm text-ink-2">
                {aging ? `Every ${draft.aging_min} min in line adds one level, so nothing waits forever. It counts once another rule is on.`
                       : "Off: time waited adds no level, so a low job can wait for as long as others come."}
              </small>
            </span>
            <Switch checked={aging} labelledBy={`${id}-aging`} disabled={readOnly}
              onChange={(next) => editRules((rules) => ({ ...rules, aging_min: next ? usualAging : 0 }))} />
            {aging && (
              <span className="wide">
                <span className="inline-flex items-center gap-2 text-sm text-ink-2">
                  <Stepper value={draft.aging_min} min={1} max={MAX_AGING_MIN} step={5} disabled={readOnly}
                    label="Minutes in line for one level" unit="minute"
                    onChange={(minutes) => editRules((rules) => ({ ...rules, aging_min: minutes }))} />
                  <span aria-hidden>min</span>
                </span>
              </span>
            )}
          </div>
        </Step>
        {modes && (
          <Step rank={3} Icon={Rabbit} name="Quick lane" nameId={`${id}-quick`} control={toggle("quick_lane", "quick")}
            hint="Among jobs of one level, a job that always ends under the limit passes a long one once, and one at a time runs beside full slots.">
            {draft.mode === "custom" && draft.quick_lane && <QuickSet body={body} draft={draft} readOnly={readOnly} />}
          </Step>
        )}
        <Step rank={after + 1} Icon={Repeat} name="Fair turns" nameId={`${id}-fair`} control={toggle("fair_turns", "fair")}
          hint="Among jobs of one level, projects take turns, so one project's burst does not hold up the rest." />
        <Step rank={after + 2} Icon={Timer} name="Shortest first" nameId={`${id}-short`} control={toggle("shortest_first", "short")}
          hint="Among jobs of one level and turn, the one that usually takes less time goes first." />
        <Step rank={after + 3} Icon={Clock} name="Arrival" control={<Always />}
          hint="First come, first served. With nothing set above, this alone orders the line." />
      </ol>
    </div>
  );
}
