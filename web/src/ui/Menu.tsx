// An actions menu: each item has an icon, a bold name and one plain hint (design-system.md,
// Components). An item that loses work asks twice: the first choice arms it, the second
// sends. An item with `ask` puts its question in the menu's place, the answer that changes
// nothing first, where the pointer and the focus already are. Until the node has answered, the
// chosen item turns and says what it is doing, and nothing else can be chosen. A refusal stays in the menu, in
// the server's own words.

import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { LoaderCircle, type LucideIcon } from "lucide-react";
import { Fragment, useEffect, useRef, useState, type ReactElement } from "react";

import { problemText } from "../lib/api";
import { cx } from "./cx";

export interface MenuItem {
  id: string;
  Icon: LucideIcon;
  label: string;
  hint: string;
  doing?: string;                      // said while its answer is awaited, such as "Pausing"
  danger?: boolean;
  sure?: string;                       // the armed label of a danger item
  ask?: { words: string; keep: string; go: string };  // a danger item's question and its two answers
  run: () => void | Promise<unknown>;
}
export type MenuGroups = MenuItem[][];

interface Props { groups: MenuGroups; label: string; children: ReactElement }
const ANSWER = "inline-flex h-ctl cursor-pointer items-center gap-2 rounded-m border px-3 font-medium whitespace-nowrap outline-none touch:h-ctl-touch";

export function ActionMenu({ groups, label, children }: Props) {
  const [open, setOpen] = useState(false);
  const [armed, setArmed] = useState<string | null>(null);
  const [sending, setSending] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const shown = groups.filter((group) => group.length);
  const asking = shown.flat().find((item) => item.ask && item.id === armed) ?? null;
  const keep = useRef<HTMLDivElement>(null);
  useEffect(() => { if (asking) keep.current?.focus(); }, [asking]);

  const change = (next: boolean) => {
    setOpen(next);
    setArmed(null);
    setProblem(null);
  };
  const choose = async (item: MenuItem) => {
    if (sending) return;
    if (item.danger && armed !== item.id) { setArmed(item.id); return; }
    setProblem(null);
    setSending(item.id);
    try {
      await item.run();
      change(false);
    } catch (failure) {
      setProblem(problemText(failure));
    } finally {
      setSending(null);
    }
  };

  return (
    <Dropdown.Root open={open} onOpenChange={change} modal={false}>
      <Dropdown.Trigger asChild>{children}</Dropdown.Trigger>
      <Dropdown.Portal>
        <Dropdown.Content align="end" sideOffset={4} collisionPadding={8} aria-label={label}
          className="z-20 w-menu max-w-full rounded-l border border-line-strong bg-surface-1 p-1 shadow-menu dark:bg-surface-2">
          {asking?.ask && (
            <div className="grid gap-2 p-2">
              <p className="text-sm">{asking.ask.words}</p>
              <div className="flex flex-wrap gap-2">
                <Dropdown.Item ref={keep} onSelect={(event) => { event.preventDefault(); setArmed(null); setProblem(null); }}
                  className={cx(ANSWER, "border-line-strong bg-surface-1 lit:border-ink-1 lit:bg-surface-3")}>
                  {asking.ask.keep}
                </Dropdown.Item>
                <Dropdown.Item onSelect={(event) => { event.preventDefault(); void choose(asking); }}
                  className={cx(ANSWER, "group border-danger bg-surface-1 lit:bg-danger lit:text-on-danger")}>
                  <asking.Icon aria-hidden className="size-icon-s text-danger group-data-highlighted:text-on-danger" />{asking.ask.go}
                </Dropdown.Item>
              </div>
            </div>
          )}
          {!asking && shown.map((group, index) => (
            <Fragment key={group[0].id}>
              {index > 0 && <Dropdown.Separator className="my-1 border-t border-line" />}
              {group.map((item) => {
                const isArmed = armed === item.id, isSending = sending === item.id;
                const Icon = isSending ? LoaderCircle : item.Icon;
                return (
                  <Dropdown.Item key={item.id} aria-disabled={sending !== null || undefined} aria-busy={isSending || undefined} onSelect={(event) => { event.preventDefault(); void choose(item); }}
                    className={cx("flex items-start gap-3 rounded-s px-3 py-2 outline-none touch:min-h-ctl-touch",
                      sending ? "cursor-default" : "cursor-pointer lit:bg-surface-3", isSending && "bg-surface-3", sending && !isSending && "text-ink-3")}>
                    <Icon aria-hidden className={cx("mt-px size-icon", isSending ? "animate-spin text-running" : item.danger && "text-danger")} />
                    <span className="grid min-w-0">
                      <b className="font-semibold">
                        {isSending ? (item.doing ?? "Sending") : isArmed ? (item.sure ?? `Yes, ${item.label.toLowerCase()}`) : item.label}
                      </b>
                      <small className={cx("text-sm", sending && !isSending ? "text-ink-3" : "text-ink-2")}>{isSending ? "Waiting for the node's answer" : isArmed ? "Choose again to confirm" : item.hint}</small>
                    </span>
                  </Dropdown.Item>
                );
              })}
            </Fragment>
          ))}
          {!shown.length && <p className="px-3 py-2 text-sm text-ink-2">Nothing to change right now.</p>}
          {problem && <p role="alert" className="px-3 py-2 text-sm font-medium">Not changed. {problem}</p>}
        </Dropdown.Content>
      </Dropdown.Portal>
    </Dropdown.Root>
  );
}
