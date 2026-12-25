/* The rows drawn as a native menu, and the pictures. A menu that is open is changed in place, row by
   row, and no row in it moves or becomes another (view.js, held). */
"use strict";

// The pictures that say how a job does, as readable on a light menu as on a dark one; as in
// crates/mulebox-tray/src/icons.rs. The others are GREY_INK in a row, which colours no template image, and
// template images on a button.
const COLOURS = { ring: "#129a8f", pie: "#129a8f", "circle-check": "#2f9a5b", "circle-x": "#de524b" };
const GREY_INK = "#8a8a8a";
const ICON_PT = 18, ROW_ICON_PT = 16, WIDEST = 96;

function svg(body, grid, attrs = "") {
  const text = `<svg xmlns='http://www.w3.org/2000/svg' width='${grid}' height='${grid}' viewBox='0 0 ${grid} ${grid}' ${attrs}>${body}</svg>`;
  return $.NSImage.alloc.initWithData($(text).dataUsingEncoding($.NSUTF8StringEncoding));
}

// A logo's state at `scale` pixels a point: its parts, each as opaque as it says.
function bitmap(parts, scale, points, grid, colour = "black") {
  const px = points * scale;
  const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    null, px, px, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  for (const [opacity, path] of parts) {
    svg(`<path fill='${colour}' fill-rule='evenodd' d='${path}'/>`, grid).drawInRectFromRectOperationFraction(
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

// `ink` is the colour of a picture that has none of its own, or of any with `all`; with none it is a template image.
function rowImage(name, ink = null, all = false) {
  if (!Object.prototype.hasOwnProperty.call(PICTURES, name)) return $();
  const key = `row ${name} ${ink} ${all}`;
  if (!drawn[key]) {
    const colour = all && ink || COLOURS[name] || COLOURS[name.split("-")[0]] || ink || undefined;
    const image = $.NSImage.alloc.initWithSize($.NSMakeSize(ROW_ICON_PT, ROW_ICON_PT));
    for (const scale of [1, 2, 3]) image.addRepresentation(bitmap(PICTURES[name], scale, ROW_ICON_PT, 24, colour));
    image.setTemplate(!colour);
    drawn[key] = image;
  }
  return drawn[key];
}

function fill(item, row, target, room, strip) {
  const whole = JSON.stringify(row);
  if (item.representedObject.js === whole) return;   // nothing new in it or under it
  item.setRepresentedObject($(whole));
  if (row.kind === "buttons") {
    strip.lay(row.tools, row.open);
    if (!item.view.js) item.setView(strip.view);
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

const doing = (row) => (row.kind === "buttons" ? row.kind : JSON.stringify([row.run, row.tray]));
const does = (item) => (item.representedObject.js ? doing(JSON.parse(item.representedObject.js)) : "");

// The pointer came to `item`, or left the menu: a picture is white on the colour under the pointer, which
// macOS sees to for the words alone.
function lit(menu, item) {
  for (let i = 0; i < menu.numberOfItems; i++) {
    const one = menu.itemAtIndex(i), row = one.representedObject.js && JSON.parse(one.representedObject.js);
    if (!row || row.kind === "buttons" || !row.icon) continue;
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
// may be on its way from the old one. `strip` draws a row of buttons (buttons.js).
function fillMenu(menu, rows, target, room = ROW_PT, strip = null) {
  rows.forEach((row, i) => {
    const apart = row.kind === "separator";
    if (i < menu.numberOfItems && !apart && !menu.itemAtIndex(i).isSeparatorItem && does(menu.itemAtIndex(i)) !== doing(row)) {
      drop(menu, i);
      menu.insertItemAtIndex($.NSMenuItem.alloc.init, i);
    }
    if (i < menu.numberOfItems && Boolean(menu.itemAtIndex(i).isSeparatorItem) !== apart) drop(menu, i);
    if (i >= menu.numberOfItems || Boolean(menu.itemAtIndex(i).isSeparatorItem) !== apart) {
      menu.insertItemAtIndex(apart ? $.NSMenuItem.separatorItem : $.NSMenuItem.alloc.init, i);
    }
    if (!apart) fill(menu.itemAtIndex(i), row, target, room, strip);
  });
  while (menu.numberOfItems > rows.length) drop(menu, menu.numberOfItems - 1);
}
