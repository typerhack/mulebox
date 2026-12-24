/* The rows drawn as a native menu, and the pictures as template images, which macOS colours for a
   light or a dark bar, a greyed row and the row under the pointer. A menu that is open is changed
   in place, row by row, so it neither closes nor loses the row the pointer is on. */
"use strict";

const ICON_PT = 18, ROW_ICON_PT = 16, WIDEST = 96;

function svg(body, grid, attrs = "") {
  const text = `<svg xmlns='http://www.w3.org/2000/svg' width='${grid}' height='${grid}' viewBox='0 0 ${grid} ${grid}' ${attrs}>${body}</svg>`;
  return $.NSImage.alloc.initWithData($(text).dataUsingEncoding($.NSUTF8StringEncoding));
}

// One drawing at `scale` pixels a point: its layers painted or erased in turn.
function bitmap(layers, scale) {
  const px = ICON_PT * scale;
  const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
    null, px, px, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  for (const layer of layers) {
    svg(layer.draw || layer.cut, 32).drawInRectFromRectOperationFraction($.NSMakeRect(0, 0, px, px), $.NSZeroRect,
      layer.cut ? $.NSCompositingOperationDestinationOut : $.NSCompositingOperationSourceOver, 1);
  }
  $.NSGraphicsContext.restoreGraphicsState;
  rep.setSize($.NSMakeSize(ICON_PT, ICON_PT));
  return rep;
}

const drawn = {};
function headImage(state) {
  if (!drawn[state]) {
    const image = $.NSImage.alloc.initWithSize($.NSMakeSize(ICON_PT, ICON_PT));
    for (const scale of [1, 2, 3]) image.addRepresentation(bitmap(HEADS[state], scale));
    image.setTemplate(true);
    drawn[state] = image;
  }
  return drawn[state];
}

function rowImage(name) {
  if (!Object.prototype.hasOwnProperty.call(LUCIDE, name)) return $();
  const key = `row ${name}`;
  if (!drawn[key]) {
    const image = svg(LUCIDE[name], 24, "fill='none' stroke='black' stroke-width='1.75' stroke-linecap='round' stroke-linejoin='round'");
    image.setSize($.NSMakeSize(ROW_ICON_PT, ROW_ICON_PT));
    image.setTemplate(true);
    drawn[key] = image;
  }
  return drawn[key];
}

function styled(text, size, color) {
  const words = $.NSMutableAttributedString.alloc.init;
  words.replaceCharactersInRangeWithString($.NSMakeRange(0, 0), text);
  const all = $.NSMakeRange(0, words.length);
  words.addAttributeValueRange($.NSFontAttributeName, $.NSFont.systemFontOfSizeWeight(size, $.NSFontWeightSemibold), all);
  words.addAttributeValueRange($.NSForegroundColorAttributeName, color, all);
  return words;
}

function fill(item, row, first, target) {
  const whole = JSON.stringify(row);
  if (item.representedObject.js === whole) return;   // nothing new in it or under it
  const text = row.text.length > WIDEST ? `${row.text.slice(0, WIDEST - 1)}…` : row.text;
  item.setTitle(text);
  if (row.kind === "head") {   // the state in words is read first; a later head names its list
    const size = $.NSFont.menuFontOfSize(0).pointSize;
    item.setAttributedTitle(first ? styled(text, size, $.NSColor.labelColor) : styled(text, size - 2, $.NSColor.secondaryLabelColor));
  } else item.setAttributedTitle($());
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

function fillMenu(menu, rows, target) {
  rows.forEach((row, i) => {
    const apart = row.kind === "separator";
    if (i < menu.numberOfItems && Boolean(menu.itemAtIndex(i).isSeparatorItem) !== apart) menu.removeItemAtIndex(i);
    if (i >= menu.numberOfItems || Boolean(menu.itemAtIndex(i).isSeparatorItem) !== apart) {
      menu.insertItemAtIndex(apart ? $.NSMenuItem.separatorItem : $.NSMenuItem.alloc.init, i);
    }
    if (!apart) fill(menu.itemAtIndex(i), row, i === 0, target);
  });
  while (menu.numberOfItems > rows.length) menu.removeItemAtIndex(menu.numberOfItems - 1);
}
