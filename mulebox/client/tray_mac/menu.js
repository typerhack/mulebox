/* The rows drawn as a native menu, and the pictures as template images (but those of COLOURS), which macOS colours for a
   light or a dark bar, a greyed row and the row under the pointer. A menu that is open is changed
   in place, row by row, and no row in it moves or becomes another (view.js, held). */
"use strict";

// The pictures that say how a job does, as readable on a light menu as on a dark one; as in
// crates/mulebox-tray/src/icons.rs. The others are template images.
const COLOURS = { ring: "#129a8f", pie: "#129a8f", "circle-check": "#2f9a5b", "circle-x": "#de524b" };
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

function rowImage(name) {
  if (!Object.prototype.hasOwnProperty.call(PICTURES, name)) return $();
  const key = `row ${name}`;
  if (!drawn[key]) {
    const colour = COLOURS[name] || COLOURS[name.split("-")[0]];
    const image = $.NSImage.alloc.initWithSize($.NSMakeSize(ROW_ICON_PT, ROW_ICON_PT));
    for (const scale of [1, 2, 3]) image.addRepresentation(bitmap(PICTURES[name], scale, ROW_ICON_PT, 24, colour));
    image.setTemplate(!colour);
    drawn[key] = image;
  }
  return drawn[key];
}

function fill(item, row, target) {
  const whole = JSON.stringify(row);
  if (item.representedObject.js === whole) return;   // nothing new in it or under it
  const text = row.text.length > WIDEST ? `${row.text.slice(0, WIDEST - 1)}…` : row.text;
  item.setTitle(text);
  item.setToolTip(text === row.text ? $() : row.text);
  item.setImage(row.icon ? rowImage(row.icon) : $());
  item.setEnabled(row.enabled);
  const clicks = row.enabled && !row.rows.length;
  item.setTarget(clicks ? target : $());
  item.setAction(clicks ? "clicked:" : null);
  item.setRepresentedObject($(whole));
  if (row.rows.length) {
    if (!item.hasSubmenu) item.setSubmenu(newMenu());
    fillMenu(item.submenu, row.rows, target);
  } else if (item.hasSubmenu) item.setSubmenu($());
}

function newMenu() {
  const menu = $.NSMenu.alloc.init;
  menu.setAutoenablesItems(false);
  return menu;
}

const does = (item) => {
  const row = item.representedObject.js ? JSON.parse(item.representedObject.js) : {};
  return JSON.stringify([row.run, row.tray]);
};

// An item is one row's for good: a row that does something else gets an item of its own, as a click
// may be on its way from the old one.
function fillMenu(menu, rows, target) {
  rows.forEach((row, i) => {
    const apart = row.kind === "separator";
    if (i < menu.numberOfItems && !apart && !menu.itemAtIndex(i).isSeparatorItem &&
        does(menu.itemAtIndex(i)) !== JSON.stringify([row.run, row.tray])) {
      menu.removeItemAtIndex(i);
      menu.insertItemAtIndex($.NSMenuItem.alloc.init, i);
    }
    if (i < menu.numberOfItems && Boolean(menu.itemAtIndex(i).isSeparatorItem) !== apart) menu.removeItemAtIndex(i);
    if (i >= menu.numberOfItems || Boolean(menu.itemAtIndex(i).isSeparatorItem) !== apart) {
      menu.insertItemAtIndex(apart ? $.NSMenuItem.separatorItem : $.NSMenuItem.alloc.init, i);
    }
    if (!apart) fill(menu.itemAtIndex(i), row, target);
  });
  while (menu.numberOfItems > rows.length) menu.removeItemAtIndex(menu.numberOfItems - 1);
}
