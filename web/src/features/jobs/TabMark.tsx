// A result tab's mark (M33.15): the icon of each end it lists that came while the box was open,
// beside its count, until the tab is opened (state/ended.ts), so a person who looked away still
// finds it. One icon per kind of end; its words say how many.

import type { Mark } from "../../lib/ended";
import { stateText } from "../../lib/format";
import { Status } from "../../ui/Status";

export function TabMark({ marks }: { marks: Mark[] }) {
  if (!marks.length) return null;
  const states = marks.map((mark) => mark.state);
  const kinds = [...new Set(states)];
  return (
    <span className="inline-flex items-center gap-hair" data-mark>
      {kinds.map((state) => {
        const count = states.filter((one) => one === state).length;
        return <Status key={state} state={state} iconOnly size="s"
          word={`${stateText(state)}: ${count} new since this tab was open`} />;
      })}
    </span>
  );
}
