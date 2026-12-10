// What the tests of the Order window share: an Order button and the window, as the lanes hold them.

import { useRef } from "react";

import { TipProvider } from "../../ui/Tip";
import { OrderButton } from "./OrderButton";
import { OrderWindow } from "./OrderWindow";

export function OrderHarness() {
  const home = useRef<HTMLDivElement>(null);
  return (
    <TipProvider>
      <div ref={home} tabIndex={-1}><OrderButton /><OrderWindow home={home} /></div>
    </TipProvider>
  );
}
