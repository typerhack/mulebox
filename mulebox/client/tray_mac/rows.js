/* A row's words in columns, as an attributed title: what runs, where, how it is and its picture at the
   right end. The colours are the system's own, which follow a light or a dark menu. */
"use strict";

const ROW_PT = 308, GAP_PT = 8;   // the words of a row; with the menu's own margins about 336

const ofSize = (font, colour) => {
  const how = $.NSMutableDictionary.alloc.init;
  how.setObjectForKey(font, $.NSFontAttributeName);
  if (colour) how.setObjectForKey(colour, $.NSForegroundColorAttributeName);
  return how;
};

let fonts = null;
function styles() {
  fonts = fonts || {
    name: $.NSFont.systemFontOfSizeWeight(13, $.NSFontWeightSemibold),
    detail: $.NSFont.monospacedSystemFontOfSizeWeight(11.5, $.NSFontWeightRegular),
    said: $.NSFont.monospacedDigitSystemFontOfSizeWeight(12.5, $.NSFontWeightMedium),
    text: $.NSFont.menuFontOfSize(13),
  };
  return fonts;
}

function written(text, font, colour) {
  const line = $.NSMutableAttributedString.alloc.init;   // osascript finds no initWithString here
  line.mutableString.setString($(text));
  line.addAttributesRange(ofSize(font, colour), $.NSMakeRange(0, line.length));
  return line;
}

const width = (text, font) => (text ? written(text, font).size.width : 0);

// `text` cut to `room` points: in the middle, as a branch differs at both ends, or at its end.
function cut(text, font, room, middle) {
  if (width(text, font) <= room) return text;
  const all = Array.from(text);
  let [low, high] = [0, all.length];
  const short = (n) => {
    const head = middle ? Math.ceil(n / 2) : n;
    return `${all.slice(0, head).join("")}…${head < n ? all.slice(head - n).join("") : ""}`;
  };
  while (low < high) {
    const half = Math.ceil((low + high) / 2);
    if (width(short(half), font) <= room) low = half; else high = half - 1;
  }
  return low ? short(low) : "";
}

const pictured = (row) => (row.icon && rowImage(row.icon).js ? ROW_ICON_PT + GAP_PT : 0);

// How wide the rows of a submenu are drawn: as wide as they need, never more than the menu itself.
function wide(rows) {
  const { text } = styles();
  return Math.ceil(Math.min(ROW_PT, Math.max(0, ...rows.map((r) => width(r.text, text) + pictured(r) + GAP_PT))));
}

// The title of `row`, `room` points wide and `light` under the pointer, and whether something of it was cut.
function title(row, room, light = false) {
  const f = styles(), picture = pictured(row);
  const first = row.enabled ? $.NSColor.labelColor : $.NSColor.secondaryLabelColor;
  const line = $.NSMutableAttributedString.alloc.init;
  const add = (text, font, colour) => {
    if (text) line.appendAttributedString(written(text, font, colour));
  };
  let whole = true;
  if (row.name) {
    const said = width(row.said, f.said);
    const name = cut(row.name, f.name, room - picture - said - GAP_PT, false);
    const left = room - picture - said - width(name, f.name) - 3 * GAP_PT;
    const detail = row.detail && left > 24 ? cut(row.detail, f.detail, left, true) : "";
    whole = name === row.name && detail === row.detail;
    add(name, row.enabled ? f.name : f.said, first);
    if (detail) add(`  ${detail}`, f.detail, $.NSColor.secondaryLabelColor);
    add(`\t${row.said}`, f.said, first);
  } else {
    const text = cut(row.text, f.text, room - picture, false);
    whole = text === row.text;
    add(text, f.text, first);
    if (picture) add("\t", f.text, first);
  }
  if (picture) {
    add("  ", f.text, first);
    const attached = $.NSTextAttachment.alloc.init;
    attached.setImage(light ? rowImage(row.icon, "white", true) : rowImage(row.icon, GREY_INK));
    attached.setBounds($.NSMakeRect(0, -3.5, ROW_ICON_PT, ROW_ICON_PT));
    line.appendAttributedString($.NSAttributedString.attributedStringWithAttachment(attached));
  }
  const paragraph = $.NSMutableParagraphStyle.alloc.init;
  paragraph.setLineBreakMode($.NSLineBreakByClipping);
  // By its type: osascript's $.NSTextAlignmentRight means the middle on Apple silicon.
  paragraph.setTabStops($([$.NSTextTab.alloc.initWithTypeLocation($.NSRightTabStopType, room)]));
  line.addAttributeValueRange($.NSParagraphStyleAttributeName, paragraph, $.NSMakeRange(0, line.length));
  return { line, whole };
}
