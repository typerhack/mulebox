// The three dots of the phone header (docs/design-system/phone-header-mockup.html, option A,
// the user's pick): what is set once leaves the bar for one menu. Agents and Logo open their
// windows over the page; Meters and Theme show their three choices at once, in place of the
// buttons that step through them on a wide screen, and a pick keeps the menu open so the change
// is seen; then Sign out, where the dashboard asks for a sign-in, and the version at the foot.
// A menu: Escape or a press outside closes it and the focus goes back to the button; the
// arrow keys move through its lines.

import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { Bot, Ellipsis, LogOut, type LucideIcon } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";

import { logoOf } from "../../lib/logos";
import { METER_MODES, THEME_MODES, setMeters, setTheme, useLogo, useLook } from "../../lib/prefs";
import { useStore } from "../../lib/store";
import { healthStore, signOut } from "../../state/live";
import { Button } from "../../ui/Button";
import { Logo } from "../../ui/Logo";
import { AgentsWindow } from "../asks/Agents";
import { LogoWindow } from "../logo/LogoWindow";
import { METER_ICON, THEME_ICON } from "./Switches";

const LABEL = "Settings and more";
const LINE = "flex min-h-ctl-touch cursor-pointer items-center gap-3 rounded-s px-2 py-1 outline-none lit:bg-surface-3";
const PART = "inline-flex min-h-ctl-touch cursor-pointer items-center justify-center gap-2 border-line font-medium " +
  "text-ink-2 -outline-offset-2 not-first:border-l lit:text-ink-1 on:bg-surface-3 on:font-semibold on:text-ink-1";
const word = (mode: string) => mode[0].toUpperCase() + mode.slice(1);

function Line({ icon, name, hint, onSelect }: { icon: ReactNode; name: string; hint?: string; onSelect: () => void }) {
  return (
    <Dropdown.Item onSelect={onSelect} className={LINE}>
      {icon}
      <span className="grid min-w-0">
        <b className="font-semibold">{name}</b>
        {hint && <small className="text-sm text-ink-2">{hint}</small>}
      </span>
    </Dropdown.Item>
  );
}

interface ChoiceProps<T extends string> {
  name: string;
  modes: readonly T[];
  icons: Record<T, LucideIcon>;
  value: T;
  onChange: (next: T) => void;
}
function Choice<T extends string>({ name, modes, icons, value, onChange }: ChoiceProps<T>) {
  return (
    <div className="grid gap-1 px-2 pt-1 pb-2">
      <span aria-hidden className="text-sm font-medium text-ink-2">{name}</span>
      <Dropdown.RadioGroup aria-label={name} value={value} onValueChange={(next) => onChange(next as T)}
        className="grid grid-cols-3 overflow-hidden rounded-m border border-line-strong">
        {modes.map((mode) => {
          const Icon: LucideIcon = icons[mode];
          return (
            <Dropdown.RadioItem key={mode} value={mode} onSelect={(event) => event.preventDefault()} className={PART}>
              <Icon aria-hidden className="size-icon" />{word(mode)}
            </Dropdown.RadioItem>
          );
        })}
      </Dropdown.RadioGroup>
    </div>
  );
}

export function More() {
  const health = useStore(healthStore);
  const { mode, meters } = useLook(), logo = useLogo();
  const [shown, setShown] = useState<"agents" | "logo" | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const close = () => setShown(null);
  return (
    <>
      <Dropdown.Root modal={false}>
        <Dropdown.Trigger asChild>
          <Button ref={button} tone="ghost" title={LABEL} aria-label={LABEL} className="open:bg-surface-3 max-md:size-ctl-touch max-md:px-0">
            <Ellipsis aria-hidden className="size-icon-m" />
          </Button>
        </Dropdown.Trigger>
        <Dropdown.Portal>
          {/* A window takes the focus as it opens and gives it back to the button when it closes. */}
          <Dropdown.Content align="end" sideOffset={4} collisionPadding={8} aria-label={LABEL}
            onCloseAutoFocus={(event) => { if (shown) event.preventDefault(); }}
            className="z-20 w-menu max-w-full rounded-l border border-line-strong bg-surface-1 p-1 shadow-menu dark:bg-surface-2">
            <Line icon={<Bot aria-hidden className="size-icon" />} name="Agents" hint="What agents may do on every node"
              onSelect={() => setShown("agents")} />
            <Line icon={<Logo tab className="size-icon" />} name="Logo" hint={`${logoOf(logo).name}. Choose another`}
              onSelect={() => setShown("logo")} />
            <Dropdown.Separator className="my-1 border-t border-line" />
            <Choice name="Meters" modes={METER_MODES} icons={METER_ICON} value={meters} onChange={setMeters} />
            <Choice name="Theme" modes={THEME_MODES} icons={THEME_ICON} value={mode} onChange={setTheme} />
            <Dropdown.Separator className="my-1 border-t border-line" />
            {health.sign_in && (
              <Line icon={<LogOut aria-hidden className="size-icon" />} name="Sign out" onSelect={() => void signOut()} />
            )}
            {health.version && <p className="px-2 py-1 font-mono text-xs text-ink-3">mulebox {health.version}</p>}
          </Dropdown.Content>
        </Dropdown.Portal>
      </Dropdown.Root>
      {shown === "agents" && <AgentsWindow opener={button} onClose={close} />}
      {shown === "logo" && <LogoWindow opener={button} onClose={close} />}
    </>
  );
}
