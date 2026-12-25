/* The small buttons side by side in one item of the menu: open the dashboard, cancel a job, more. They
   are the system's own buttons, drawn over greys that suit a light and a dark menu alike. */
"use strict";

const SIDE_PT = 28, BETWEEN_PT = 8, ROUND_PT = 6, ABOVE_PT = 4;
const GREY = (alpha) => $.NSColor.colorWithSRGBRedGreenBlueAlpha(0.5, 0.53, 0.56, alpha);

/* `pressed(row)` is called with the row of the button that was clicked. */
function buttonStrip(pressed) {
  const tall = SIDE_PT + 2 * ABOVE_PT;
  const view = $.NSView.alloc.initWithFrame($.NSMakeRect(0, 0, ROW_PT, tall));
  view.setAutoresizingMask($.NSViewWidthSizable);
  const holder = $.NSView.alloc.initWithFrame($.NSMakeRect(0, 0, 0, tall));
  holder.setAutoresizingMask($.NSViewMinXMargin | $.NSViewMaxXMargin);   // stays in the middle
  view.addSubview(holder);
  const all = {};   // each role's button, its row, and whether the pointer is over it or holds it down
  let open = null;

  function paint(role) {
    const b = all[role], on = b.row.enabled;
    const fill = !on ? 0 : b.down ? 0.45 : role === open ? 0.34 : b.over ? 0.2 : 0;
    b.box.setFillColor(GREY(fill));
    b.box.setBorderColor(GREY(on ? 0.7 : 0.3));
    b.button.setContentTintColor(on && (b.over || b.down || role === open) ? $.NSColor.labelColor : $.NSColor.secondaryLabelColor);
  }

  const roleOf = (event) => ObjC.unwrap(event.trackingArea.userInfo.objectForKey("role"));
  const id = ["void", ["id"]];
  if (!$.MuleboxButtons) {
    ObjC.registerSubclass({
      name: "MuleboxButtons", superclass: "NSObject",
      methods: {
        "mouseEntered:": { types: id, implementation: (event) => { const r = roleOf(event); all[r].over = true; paint(r); } },
        "mouseExited:": { types: id, implementation: (event) => { const r = roleOf(event); Object.assign(all[r], { over: false, down: false }); paint(r); } },
        "press:": { types: id, implementation: (sender) => {
          const role = ROLES[Number(sender.tag)], b = all[role];
          const event = $.NSApplication.sharedApplication.currentEvent;
          b.down = Boolean(event.js) && Number(event.type) === Number($.NSEventTypeLeftMouseDown);
          paint(role);
          if (!b.down) pressed(b.row);
        } },
      },
    });
  }
  const owner = $.MuleboxButtons.alloc.init;

  function make(role) {
    const box = $.NSBox.alloc.initWithFrame($.NSMakeRect(0, ABOVE_PT, SIDE_PT, SIDE_PT));   // a layer's CGColor ends osascript
    box.setBoxType($.NSBoxCustom);
    box.setTitlePosition($.NSNoTitle);
    box.setCornerRadius(ROUND_PT);
    box.setBorderWidth(1);
    holder.addSubview(box);
    const button = $.NSButton.alloc.initWithFrame($.NSMakeRect(0, ABOVE_PT, SIDE_PT, SIDE_PT));
    button.setBordered(false);
    button.setButtonType($.NSButtonTypeMomentaryChange);
    button.setImagePosition($.NSImageOnly);
    button.setTag(ROLES.indexOf(role));
    button.setTarget(owner);
    button.setAction("press:");
    button.sendActionOn($.NSEventMaskLeftMouseDown | $.NSEventMaskLeftMouseUp);
    button.addTrackingArea($.NSTrackingArea.alloc.initWithRectOptionsOwnerUserInfo(button.bounds,
      $.NSTrackingMouseEnteredAndExited | $.NSTrackingActiveAlways, owner, $({ role })));
    holder.addSubview(button);
    return { button, box, row: null, over: false, down: false };
  }

  // Draws `tools`, the rows that are buttons now, with `now` the one whose rows are shown.
  function lay(tools, now) {
    open = now;
    const long = tools.length * (SIDE_PT + BETWEEN_PT) - BETWEEN_PT;
    holder.setFrame($.NSMakeRect((view.frame.size.width - long) / 2, 0, long, tall));
    for (const role of Object.keys(all)) if (!tools.some((t) => t.role === role)) for (const part of [all[role].button, all[role].box]) part.setHidden(true);
    tools.forEach((row, i) => {
      const b = all[row.role] = all[row.role] || make(row.role);
      b.row = row;
      for (const part of [b.box, b.button]) {
        part.setHidden(false);
        part.setFrameOrigin($.NSMakePoint(i * (SIDE_PT + BETWEEN_PT), ABOVE_PT));
      }
      b.button.setImage(rowImage(row.icon || "ellipsis", null, true));
      b.button.setEnabled(row.enabled);
      b.button.setToolTip(row.text);
      b.button.setAccessibilityLabel(row.text);
      paint(row.role);
    });
  }

  function rest() {   // the menu closed under the pointer, which nothing says to a button
    for (const role of Object.keys(all)) { Object.assign(all[role], { over: false, down: false }); paint(role); }
    holder.setFrameOrigin($.NSMakePoint((view.frame.size.width - holder.frame.size.width) / 2, 0));   // lost if the menu was ever narrower
  }

  return { view, lay, rest, buttons: all };
}
