// A switch (design-system.md, Settings controls): on in the accent, with the knob on the
// right, so the state is never colour alone. The button is the target, 44px on touch; the track
// inside it is the picture (styles/components.css, `.switch`). `quiet`: its state is set by
// something else for now (the order choice), so it is drawn out of the accent; it can still be
// pressed.

interface Props { checked: boolean; onChange: (next: boolean) => void; labelledBy: string; disabled?: boolean; quiet?: boolean;
                  describedBy?: string }

export const Switch = ({ checked, onChange, labelledBy, disabled, quiet, describedBy }: Props) => (
  <button type="button" role="switch" aria-checked={checked} aria-labelledby={labelledBy} aria-describedby={describedBy}
    disabled={disabled} data-quiet={quiet || undefined} onClick={() => onChange(!checked)}
    className="inline-grid min-h-6 flex-none place-items-center rounded-full touch:min-h-ctl-touch touch:min-w-ctl-touch">
    <i aria-hidden className="switch" />
  </button>
);
