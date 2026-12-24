// A running card's figure said to be only part of the truth, and why (M16.18, part 5 of
// docs/design-system/m16/light-place.html). Its Cores meter is hatched and says "or more".

import { EyeOff } from "lucide-react";

import { coresText } from "../../lib/doing";
import { isPartly, unseenWhy } from "../../lib/unseen";

export function UnseenLine({ unseen, cores }: { unseen: string[] | null | undefined; cores: number | null | undefined }) {
  if (!isPartly(unseen)) return null;
  return (
    <p className="flex items-start gap-2 text-sm text-ink-2">
      <EyeOff aria-hidden className="mt-hair size-icon-s flex-none" />
      <span className="min-w-0">
        <b className="font-semibold text-ink-1">Not fully measured.</b> {unseenWhy(unseen)}
        {typeof cores === "number" && ` ${coresText(cores)} cores is what mulebox can see.`}
      </span>
    </p>
  );
}
