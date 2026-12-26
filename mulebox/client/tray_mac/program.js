/* The picture macOS lists the icon with, in System Settings, Login Items: the one of the file the
   LaunchAgent starts (mulebox/client/tray_login_item.py). The logo as on the dashboard's tab icons
   (web/public/icons/), in the shape and margins macOS gives every app's.

   macOS draws the apps' pictures in the style picked in System Settings > Appearance, but not a
   file's own, so this one is drawn in it here: in colour, or in greys for the clear and tinted styles. */
"use strict";

const TILES = {
  dark: { tile: "#0f1317", mark: "#62c6ba" },        // each theme's accent on its ground (tokens.css)
  light: { tile: "#ffffff", mark: "#0b7268" },
  "clear dark": { tile: "#29292b", mark: "#d6d6d8", edge: "#434346" },   // macOS's own greys, as beside it in the list
  "clear light": { tile: "#ececee", mark: "#5a5a5e", edge: "#ffffff" },
};

// `theme` is macOS's word: RegularDark, ClearAutomatic, TintedLight...; none until one was picked.
function tileOf(theme, interfaceStyle) {
  const said = theme || "";
  const dark = said.endsWith("Dark") || (said.endsWith("Automatic") && interfaceStyle === "Dark");
  return `${/^(Clear|Tinted)/.test(said) ? "clear " : ""}${dark ? "dark" : "light"}`;
}

function tileNow() {
  const said = (key) => ObjC.unwrap($.NSUserDefaults.standardUserDefaults.stringForKey(key));
  return tileOf(said("AppleIconAppearanceTheme"), said("AppleInterfaceStyle"));
}

function programPicture(logo, look) {
  const { tile: ground, mark, edge = ground } = TILES[look];
  const image = $.NSImage.alloc.initWithSize($.NSMakeSize(256, 256));
  const paths = LOGOS[logo].running.map(([, d]) => `<path fill='${mark}' fill-rule='evenodd' d='${d}'/>`).join("");
  const tile = svg(`<rect x='100' y='100' width='824' height='824' rx='185' fill='${ground}' stroke='${edge}' stroke-width='10'/>` +
    `<g transform='translate(248 248) scale(16.5)'>${paths}</g>`, 1024);
  for (const px of [32, 64, 128, 256, 512]) {
    const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
      null, px, px, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
    $.NSGraphicsContext.saveGraphicsState;
    $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
    tile.drawInRect($.NSMakeRect(0, 0, px, px));
    $.NSGraphicsContext.restoreGraphicsState;
    image.addRepresentation(rep);
  }
  return image;
}

// Only a picture: without it macOS lists the icon with the one of a plain program.
function givePicture(file, logo, look) {
  try {
    return Boolean($.NSWorkspace.sharedWorkspace.setIconForFileOptions(programPicture(logo, look), file, 0));
  } catch (e) { return false; }
}
