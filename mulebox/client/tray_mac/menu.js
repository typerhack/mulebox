/* The rows drawn as a native menu, and the pictures. A menu that is open is changed in place, row by
   row, and no row in it moves or becomes another (view.js, held). */
"use strict";

// The pictures that say how a job does, for a dark and for a light menu (docs/design-system.md, The bar
// icon). `ink` is every other picture in a row, which colours no template image, and the part of a ring
// still to go. A menu is see-through: on a dark one they are lighter than the dashboard's, to hold on the
// mid greys a bright wallpaper makes of it.
const INKS = {
  dark: { ink: "#d3dae1", ring: "#86e0d4", pie: "#86e0d4", "circle-check": "#86e29d", "circle-x": "#ffa8a0" },
  light: { ink: "#46525e", ring: "#0b7268", pie: "#0b7268", "circle-check": "#1a7a3c", "circle-x": "#c22f3a" },
};
let ground = "light";   // of the menu, read just before it opens (lookedAt)

// Whether the menu is dark now; true when that changed.
function lookedAt(appearance) {
  const best = appearance.bestMatchFromAppearancesWithNames($([$.NSAppearanceNameAqua, $.NSAppearanceNameDarkAqua]));
  const now = Boolean(best.isEqualToString($.NSAppearanceNameDarkAqua)) ? "dark" : "light";
  const changed = now !== ground;
  ground = now;
  return changed;
}
const ICON_PT = 18, ROW_ICON_PT = 16, WIDEST = 96;

function svg(body, grid, attrs = "") {
  const text = `<svg xmlns='http://www.w3.org/2000/svg' width='${grid}' height='${grid}' viewBox='0 0 ${grid} ${grid}' ${attrs}>${body}</svg>`;
  return $.NSImage.alloc.initWithData($(text).dataUsingEncoding($.NSUTF8StringEncoding));
}

// A logo's state at `scale` pixels a point: its parts, each as opaque as it says.
function bitmap(parts, scale, points, grid, colour = "black", faint = colour) {
  const px = points * scale;
  const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    null, px, px, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  for (const [opacity, path] of parts) {
    svg(`<path fill='${opacity < 1 ? faint : colour}' fill-rule='evenodd' d='${path}'/>`, grid).drawInRectFromRectOperationFraction(
      $.NSMakeRect(0, 0, px, px), $.NSZeroRect, $.NSCompositingOperationSourceOver, opacity);
  }
  $.NSGraphicsContext.restoreGraphicsState;
  rep.setSize($.NSMakeSize(points, points));
  return rep;
}

const drawn = {};
function logoImage(logo, state) {
  const key = `${logo} ${state}`;
  if (!drawn[key]) {
    const image = $.NSImage.alloc.initWithSize($.NSMakeSize(ICON_PT, ICON_PT));
    for (const scale of [1, 2, 3]) image.addRepresentation(bitmap(LOGOS[logo][state], scale, ICON_PT, 32));
    image.setTemplate(true);
    drawn[key] = image;
  }
  return drawn[key];
}

// A row's picture in the colours of the menu's ground, or all of it in `one` colour; with `button` a template image.
function rowImage(name, one = null, button = false) {
  if (!Object.prototype.hasOwnProperty.call(PICTURES, name)) return $();
  const key = `row ${name} ${one} ${button || ground}`;
  if (!drawn[key]) {
    const inks = INKS[ground];
    const colour = button ? undefined : one || inks[name] || inks[name.split("-")[0]] || inks.ink;
    const image = $.NSImage.alloc.initWithSize($.NSMakeSize(ROW_ICON_PT, ROW_ICON_PT));
    for (const scale of [1, 2, 3]) image.addRepresentation(bitmap(PICTURES[name], scale, ROW_ICON_PT, 24, colour, button ? undefined : one || inks.ink));
    image.setTemplate(!colour);
    drawn[key] = image;
  }
  return drawn[key];
}

function fill(item, row, target, room, strip) {
  const whole = JSON.stringify({ ...row, ground });
  if (item.representedObject.js === whole) return;   // nothing new in it or under it
  item.setRepresentedObject($(whole));
  if (row.kind === "buttons") {
    strip.lay(row.tools, row.open);
    if (item.view.isNil()) item.setView(strip.view);
    return;
  }
  if (row.kind === "fold") {
    const view = strip.folds.lay(row);
    if (item.view.isNil()) item.setView(view);
    return;
  }
  const drawnAs = title(row, room, Boolean(item.isHighlighted));
  item.setTitle(row.text);
  item.setAttributedTitle(drawnAs.line);
  item.setAccessibilityLabel(row.text);
  item.setToolTip(drawnAs.whole ? $() : row.text);
  item.setHidden(Boolean(row.hidden));
  item.setEnabled(row.enabled);
  const clicks = row.enabled && !row.rows.length;
  item.setTarget(clicks ? target : $());
  item.setAction(clicks ? "clicked:" : null);
  if (row.rows.length) {
    if (!item.hasSubmenu) item.setSubmenu(newMenu());
    fillMenu(item.submenu, row.rows, target, wide(row.rows));
  } else if (item.hasSubmenu) item.setSubmenu($());
}

function newMenu() {
  const menu = $.NSMenu.alloc.init;
  menu.setAutoenablesItems(false);
  return menu;
}

const doing = (row) => (row.kind === "buttons" ? row.kind : row.kind === "fold" ? `fold ${row.icon}` : JSON.stringify([row.run, row.tray]));
const does = (item) => (item.representedObject.js ? doing(JSON.parse(item.representedObject.js)) : "");

// The pointer came to `item`, or left the menu: a picture is white on the colour under the pointer, which
// macOS sees to for the words alone.
function lit(menu, item) {
  for (let i = 0; i < menu.numberOfItems; i++) {
    const one = menu.itemAtIndex(i), row = one.representedObject.js && JSON.parse(one.representedObject.js);
    if (!row || ["buttons", "fold"].includes(row.kind) || !row.icon) continue;
    const now = Boolean(item.js) && Boolean(one.isEqual(item));
    if (now || one.isHighlighted) one.setAttributedTitle(title(row, ROW_PT, now).line);
  }
}

// An item gone with its view would keep it: the buttons are then drawn in no other.
function drop(menu, i) {
  menu.itemAtIndex(i).setView($());
  menu.removeItemAtIndex(i);
}

// An item is one row's for good: a row that does something else gets an item of its own, as a click
// may be on its way from the old one. `strip` draws a row of buttons (buttons.js) and its `folds` those with a
// list (folds.js); each view is one item's alone, as a second one that holds it, even hidden, takes it away and leaves the first empty.
function fillMenu(menu, rows, target, room = ROW_PT, strip = null) {
  for (let i = 0; i < menu.numberOfItems; i++) {
    const one = menu.itemAtIndex(i);
    if (!one.view.isNil() && (!rows[i] || doing(rows[i]) !== does(one))) one.setView($());
  }
  rows.forEach((row, i) => {
    const apart = row.kind === "separator", old = i < menu.numberOfItems ? menu.itemAtIndex(i) : null;
    if (!old || Boolean(old.isSeparatorItem) !== apart || (!apart && does(old) !== doing(row))) {
      if (old) drop(menu, i);
      menu.insertItemAtIndex(apart ? $.NSMenuItem.separatorItem : $.NSMenuItem.alloc.init, i);
    }
    if (!apart) fill(menu.itemAtIndex(i), row, target, room, strip);
  });
  while (menu.numberOfItems > rows.length) drop(menu, menu.numberOfItems - 1);
}
