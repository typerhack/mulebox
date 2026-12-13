// What the tests of the Order window share: an Order button and the window, as the lanes hold them.

import { fireEvent, within } from "@testing-library/react";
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

// Opens a category of the Order window by its name in the list down its left (option D).
export const go = (panel: HTMLElement, name: "Order" | "Rules" | "Projects" | "Branches" | "GitHub runs") =>
  fireEvent.click(within(within(panel).getByRole("navigation", { name: /by category/ })).getByRole("button", { name: new RegExp(`^${name}`) }));
