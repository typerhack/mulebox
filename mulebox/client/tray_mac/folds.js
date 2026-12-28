/* A row whose list opens right under it, inside the menu: what waits, and History. A click opens it and
   the next one closes it. Not a submenu of macOS's own: those did not open for the owner (2026-12-28),
   while lists opened inside the menu, as under the small buttons, always did. */
"use strict";

const FOLDS = ["clock", "history"];   // told apart by their picture (view.js, laid)
const FOLD_PT = 24, INSET_PT = 16, ARROW_PT = 10, FOLD_WIDE = INSET_PT + ROW_PT + 2 * INSET_PT + ARROW_PT;

/* `pressed(row)` is called with the row that was clicked. */
function foldRows(pressed) {
  const all = {};   // each picture's view and its parts, its row, whether the pointer is over it
  const id = ["void", ["id"]];
  const paint = (one) => one.box.setFillColor(GREY(one.down ? 0.34 : one.over ? 0.2 : 0));
  const keyOf = (event) => ObjC.unwrap(event.trackingArea.userInfo.objectForKey("fold"));
  if (!$.MuleboxFolds) {
    ObjC.registerSubclass({
      name: "MuleboxFolds", superclass: "NSObject",
      methods: {
        "mouseEntered:": { types: id, implementation: (event) => { const one = all[keyOf(event)]; one.over = true; paint(one); } },
        "mouseExited:": { types: id, implementation: (event) => { const one = all[keyOf(event)]; Object.assign(one, { over: false, down: false }); paint(one); } },
        "press:": { types: id, implementation: (sender) => {
          const one = all[FOLDS[Number(sender.tag)]], event = $.NSApplication.sharedApplication.currentEvent;
          one.down = Boolean(event.js) && Number(event.type) === Number($.NSEventTypeLeftMouseDown);
          paint(one);
          if (!one.down) pressed(one.row);
        } },
      },
    });
  }
  const owner = $.MuleboxFolds.alloc.init;

  function make(key) {
    const view = $.NSView.alloc.initWithFrame($.NSMakeRect(0, 0, FOLD_WIDE, FOLD_PT));
    view.setAutoresizingMask($.NSViewWidthSizable);
    const box = $.NSBox.alloc.initWithFrame($.NSMakeRect(5, 0, FOLD_WIDE - 10, FOLD_PT));   // as a row under the pointer
    box.setBoxType($.NSBoxCustom);
    box.setTitlePosition($.NSNoTitle);
    box.setCornerRadius(ROUND_PT);
    box.setBorderWidth(0);
    box.setAutoresizingMask($.NSViewWidthSizable);
    const words = $.NSTextField.alloc.initWithFrame($.NSMakeRect(INSET_PT - 2, 2, ROW_PT + 4, FOLD_PT - 4));   // its cell starts 2 in
    for (const off of ["setBezeled", "setDrawsBackground", "setEditable", "setSelectable"]) words[off](false);
    const arrow = $.NSImageView.alloc.initWithFrame($.NSMakeRect(FOLD_WIDE - INSET_PT - ARROW_PT, (FOLD_PT - ARROW_PT) / 2, ARROW_PT, ARROW_PT));
    arrow.setAutoresizingMask($.NSViewMinXMargin);
    const button = $.NSButton.alloc.initWithFrame(view.bounds);   // over it all, and seen by nobody
    button.setTransparent(true);
    button.setAutoresizingMask($.NSViewWidthSizable);
    button.setTag(FOLDS.indexOf(key));
    button.setTarget(owner);
    button.setAction("press:");
    button.sendActionOn($.NSEventMaskLeftMouseDown | $.NSEventMaskLeftMouseUp);
    button.addTrackingArea($.NSTrackingArea.alloc.initWithRectOptionsOwnerUserInfo(button.bounds,
      $.NSTrackingMouseEnteredAndExited | $.NSTrackingActiveAlways | $.NSTrackingInVisibleRect, owner, $({ fold: key })));
    for (const part of [box, words, arrow, button]) view.addSubview(part);
    return { view, box, words, arrow, button, row: null, over: false, down: false };
  }

  // Draws `row`, whose list is shown when it is `open`, and gives its view.
  function lay(row) {
    const one = all[row.icon] = all[row.icon] || make(row.icon);
    one.row = row;
    one.words.setAttributedStringValue(title(row, ROW_PT).line);
    one.arrow.setImage($.NSImage.imageWithSystemSymbolNameAccessibilityDescription(row.open ? "chevron.down" : "chevron.right", $()));
    one.arrow.setContentTintColor($.NSColor.labelColor);
    one.button.setAccessibilityLabel(row.text);
    paint(one);
    return one.view;
  }

  function rest() {   // the menu closed under the pointer
    for (const one of Object.values(all)) { Object.assign(one, { over: false, down: false }); paint(one); }
  }

  return { lay, rest, rows: all };
}
