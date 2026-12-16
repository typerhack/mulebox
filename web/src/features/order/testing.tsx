// What the tests of the Order category share: the Order button and the Settings window it opens.

import { fireEvent, within } from "@testing-library/react";

import { TipProvider } from "../../ui/Tip";
import { SettingsHost } from "../settings/SettingsWindow";
import { OrderButton } from "./OrderButton";

export function OrderHarness() {
  return <TipProvider><OrderButton /><SettingsHost /></TipProvider>;
}

// Opens a part of the Order category by its name, in the list under Order.
export const go = (panel: HTMLElement, name: "Order" | "Rules" | "Projects" | "Branches" | "GitHub runs") =>
  fireEvent.click(within(within(panel).getByRole("group", { name: "Order, its parts" })).getByRole("button", { name: new RegExp(`^${name}`) }));
