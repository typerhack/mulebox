// The five marks of mulebox (docs/design-system/logo/): E, Mule head, is the default since
// 1.121.0 (the owner's pick of 2026-12-13, drawn for the website), C, Shoe gauge, before it; each
// browser may show another (lib/prefs.ts, the Logo page). Drawn on a 32 unit
// grid with classes in place of colours, so styles/components.css colours them from the tokens:
// `ink` is the text colour, `acc` the accent, which is always the load. `{id}` is replaced by
// an id of the page's own, so two marks with a mask can sit on one page. The tab icons are files
// of the same drawings (public/icons/), as the page's security policy allows no data: URLs.

export type LogoKey = "a" | "b" | "c" | "d" | "e";
export const DEFAULT_LOGO: LogoKey = "e";

export interface Logo {
  key: LogoKey;
  name: string;
  idea: string;
  mark: string;     // the drawing for the header and every size from 24 px up
  favicon: string;  // the drawing for the browser tab: the same, or a simpler one for 16 px
}

export const LOGOS: Logo[] = [
  {
    key: "a", name: "Ears",
    idea: "The box itself is the mule: two long ears on a node, its two slots as eyes, one busy.",
    mark: "<path class=\"ink\" fill-rule=\"evenodd\" d=\"M7 14h18a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V17a3 3 0 0 1 3-3zM8 18v6h6v-6zM18 18v6h6v-6z\"/><path class=\"ink\" d=\"M5 15C4 10 4.5 5 6.5 1 10 4 12 9 12 15z\"/><path class=\"ink\" d=\"M27 15C28 10 27.5 5 25.5 1 22 4 20 9 20 15z\"/><path class=\"acc\" d=\"M8 18h6v6H8z\"/>",
    favicon: "<path class=\"ink\" fill-rule=\"evenodd\" d=\"M7 14h18a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V17a3 3 0 0 1 3-3zM8 18v6h6v-6zM18 18v6h6v-6z\"/><path class=\"ink\" d=\"M5 15C4 10 4.5 5 6.5 1 10 4 12 9 12 15z\"/><path class=\"ink\" d=\"M27 15C28 10 27.5 5 25.5 1 22 4 20 9 20 15z\"/><path class=\"acc\" d=\"M8 18h6v6H8z\"/>",
  },
  {
    key: "b", name: "Pack m",
    idea: "A lowercase m with a load on its back: the letter is the animal, the block is the job it carries.",
    mark: "<path class=\"ink-s\" stroke-width=\"4\" d=\"M6 30V14M6 21a5 5 0 0 1 10 0v9M16 21a5 5 0 0 1 10 0v9\"/><rect class=\"acc\" x=\"10\" y=\"2\" width=\"12\" height=\"8\" rx=\"1\"/>",
    favicon: "<path class=\"ink-s\" stroke-width=\"4\" d=\"M6 30V14M6 21a5 5 0 0 1 10 0v9M16 21a5 5 0 0 1 10 0v9\"/><rect class=\"acc\" x=\"10\" y=\"2\" width=\"12\" height=\"8\" rx=\"1\"/>",
  },
  {
    key: "c", name: "Shoe gauge",
    idea: "A mule's shoe read as a gauge: the teal part is the load, the block inside is the job.",
    mark: "<mask id=\"{id}\"><rect width=\"32\" height=\"32\" fill=\"white\"/><path fill=\"none\" stroke=\"black\" stroke-width=\"1.6\" stroke-linecap=\"round\" stroke-dasharray=\"0 10\" stroke-dashoffset=\"-5\" d=\"M8.22 24.78A11 11 0 1 1 23.78 24.78\" pathLength=\"100\"/></mask><g mask=\"url(#{id})\"><path class=\"ink-s\" stroke-width=\"5\" d=\"M8.22 24.78A11 11 0 1 1 23.78 24.78\" pathLength=\"100\"/><path class=\"acc-s\" stroke-width=\"5\" stroke-dasharray=\"62 100\" d=\"M8.22 24.78A11 11 0 1 1 23.78 24.78\" pathLength=\"100\"/></g><rect class=\"ink\" x=\"13\" y=\"14\" width=\"6\" height=\"6\" rx=\"0.5\"/>",
    favicon: "<path class=\"ink-s\" stroke-width=\"5\" d=\"M6.81 27.19A13 13 0 1 1 25.19 27.19\" pathLength=\"100\"/><path class=\"acc-s\" stroke-width=\"5\" stroke-dasharray=\"62 100\" d=\"M6.81 27.19A13 13 0 1 1 25.19 27.19\" pathLength=\"100\"/><rect class=\"ink\" x=\"12\" y=\"14\" width=\"8\" height=\"8\" rx=\"0.5\"/>",
  },
  {
    key: "d", name: "Pack mule",
    idea: "A mule drawn like the dashboard's icons, with the load as its one filled part.",
    mark: "<path class=\"ink-s\" stroke-width=\"2.5\" stroke-linecap=\"round\" stroke-linejoin=\"round\" d=\"M7 29V17h13v12M20 17l4.5-7M24 9.5 24.3 2.5M26 9.5 28.3 3.5M7 17c-2.4.6-3.2 3-2.8 5.5\"/><path class=\"ink-s\" stroke-width=\"4\" stroke-linecap=\"round\" d=\"M25 10.5l4 4\"/><rect class=\"acc\" x=\"8.5\" y=\"6\" width=\"10\" height=\"8\" rx=\"1\"/>",
    favicon: "<path class=\"ink-s\" stroke-width=\"3\" stroke-linecap=\"round\" stroke-linejoin=\"round\" d=\"M6 29V18h14v11M20 18l4-7M24 10V3\"/><path class=\"ink-s\" stroke-width=\"5\" stroke-linecap=\"round\" d=\"M25 11.5l3.5 3.5\"/><rect class=\"acc\" x=\"6\" y=\"4\" width=\"12\" height=\"10\" rx=\"1\"/>",
  },
  {
    key: "e", name: "Mule head",
    idea: "The mule itself, in one colour: long ears up, an eye and a nostril, the face of the website's mascot.",
    mark: "<path class=\"acc\" fill-rule=\"evenodd\" d=\"M2 31 Q2 22 8 17 L3 18 Q5 13 10 12 Q5 8 5 1 Q12 2 14 11 Q15 3 22 0 Q22 7 19 11 Q23 12 24 16 L30 22 C34 27 28 33 23 30 L15 26 L12 31 Z M17 17 a2 2 0 1 0 4 0 a2 2 0 1 0 -4 0 M25 24.5 a1.5 1.5 0 1 0 3 0 a1.5 1.5 0 1 0 -3 0\"/>",
    favicon: "<path class=\"acc\" fill-rule=\"evenodd\" d=\"M2 31 Q2 22 8 17 L3 18 Q5 13 10 12 Q5 8 5 1 Q12 2 14 11 Q15 3 22 0 Q22 7 19 11 Q23 12 24 16 L30 22 C34 27 28 33 23 30 L15 26 L12 31 Z M17 17 a2 2 0 1 0 4 0 a2 2 0 1 0 -4 0 M25 24.5 a1.5 1.5 0 1 0 3 0 a1.5 1.5 0 1 0 -3 0\"/>",
  },
];

export const LOGO_KEYS: LogoKey[] = LOGOS.map((logo) => logo.key);
export const logoOf = (key: LogoKey): Logo =>
  LOGOS.find((logo) => logo.key === key) ?? LOGOS.find((logo) => logo.key === DEFAULT_LOGO)!;
