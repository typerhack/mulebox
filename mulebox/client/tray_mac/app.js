/* mulebox in the macOS menu bar (docs/design.md, mulebox in the desktop's bar). Run by macOS's own
   osascript, after the other files here in one file (mulebox/client/tray_macos.py):

     osascript -l JavaScript bar.js <mulebox> <LaunchAgent's file> <hidden.json>

   It reads `mulebox status --bar --menu --follow`, one JSON object a line, and draws it. A click
   runs `mulebox` with the row's own arguments, as a list, never through a shell. */
"use strict";

ObjC.import("Cocoa");

const FEED = ["status", "--bar", "--menu", "--follow"];
const CLOSED_S = 0.5;   // AppKit says a menu closed before it sends the click that closed it
const TICK_S = 5, ASLEEP_S = 20;   // ticks this far apart: the Mac slept
const seconds = () => Date.now() / 1000;

function run(argv) {
  const [program, agentFile, hiddenFile] = argv;
  if (!program || !hiddenFile) throw new Error("usage: bar.js <mulebox> <agent file> <hidden.json>");
  const files = $.NSFileManager.defaultManager;
  const m = { said: null, heard: seconds(), ended: seconds(), woke: false, trouble: null, failed: null };
  let feed = null, tries = 0, again = 0, ticked = seconds();
  const clicks = [];

  /* Starting programs. */
  function task(args, out) {
    const t = $.NSTask.alloc.init;
    t.setExecutableURL($.NSURL.fileURLWithPath(program));
    t.setArguments($(args));
    t.setStandardInput($.NSFileHandle.fileHandleWithNullDevice);
    t.setStandardOutput(out || $.NSFileHandle.fileHandleWithNullDevice);
    return t.launchAndReturnError(null) ? t : null;
  }

  function stopFeed() {
    if (!feed) return;
    const old = feed;
    feed = null;
    $.NSNotificationCenter.defaultCenter.removeObserverNameObject(target, $.NSFileHandleReadCompletionNotification, old.from);
    if (old.task.isRunning) old.task.terminate;
  }

  function startFeed() {
    stopFeed();
    const pipe = $.NSPipe.pipe, from = pipe.fileHandleForReading;
    const t = task(FEED, pipe);
    if (!t) {
      m.trouble = `mulebox does not start from ${program}. Run: mulebox tray install`;
      return ended();
    }
    m.trouble = null;
    feed = { task: t, from, rest: "" };
    $.NSNotificationCenter.defaultCenter.addObserverSelectorNameObject(target, "read:", $.NSFileHandleReadCompletionNotification, from);
    readMore();
  }

  function readMore() {      // in both modes, so an open menu keeps being told
    feed.from.readInBackgroundAndNotifyForModes($([$.NSDefaultRunLoopMode, $.NSEventTrackingRunLoopMode]));
  }

  function ended() {
    stopFeed();
    if (m.ended === null) m.ended = seconds();
    again = seconds() + backoff(tries++);
    show();
  }

  function heard(line) {
    const said = parse(line);
    if (!said) return;
    Object.assign(m, { said, heard: seconds(), ended: null, woke: false, trouble: null });
    tries = 0;
    show();
  }

  function askAgain(woke) {
    if (woke) Object.assign(m, { woke: true, ended: seconds() });
    tries = 0;
    startFeed();
    show();
  }

  /* Drawing. */
  let item = null, menu = null, shown = "", strip = null, list = null, plain = false;   // `list`: the button whose rows are shown
  let rows = [], opened = null, isOpen = false;   // the rows drawn; the ones an open menu holds on to
  let painted = null, opening = false, sample = null;
  function show() {
    if (!item) return;
    const v = view(m, seconds());
    if (opened) v.rows = held(opened, v.rows, m.said && Array.isArray(m.said.running) ? m.said.running.map((j) => j && j.job_id) : null);
    painted = updateButton(item.button, painted, v, opening || isOpen, logoImage, $.NSImageLeading, $.NSImageOnly);
    const now = JSON.stringify([v, list, plain]);
    if (now === shown) return;
    shown = now;
    rows = v.rows;
    fillMenu(menu, laid(rows, list, plain), target, ROW_PT, strip);
  }

  /* VoiceOver and the keyboard reach no button inside a menu's item. "Keyboard navigation", which
     many have on beside a mouse, is not taken for it (AppKit's isFullKeyboardAccessEnabled is that one). */
  function byKeyboard() {
    const event = app.currentEvent;
    return Boolean($.NSWorkspace.sharedWorkspace.isVoiceOverEnabled) ||
      Boolean($.NSUserDefaults.alloc.initWithSuiteName("com.apple.Accessibility").boolForKey("FullKeyboardAccessEnabled")) ||
      (Boolean(event.js) && Number(event.type) === Number($.NSEventTypeKeyDown));
  }

  function release() {      // the menu may be made anew
    if (isOpen) return;
    opened = null;
    list = null;
    plain = byKeyboard();
    if (lookedAt(app.effectiveAppearance)) shown = "";   // the pictures in the other colours
    strip.rest();
    show();
  }

  function clickSample() {
    const event = app.currentEvent, button = item.button;
    if (!event.js || !iconDown(event, button, Number($.NSEventTypeLeftMouseDown),
        Number($.NSEventTypeRightMouseDown))) return null;
    // Read the pointer independently of the status window, which can move between displays.
    const point = $.NSEvent.mouseLocation, frame = button.window.frame, screen = button.window.screen;
    if (screen.isNil()) return null;
    return { x: point.x, anchor: frame.origin.x + frame.size.width / 2,
      sameDisplay: containsPoint(screen.frame, point) };
  }

  function prepare() {
    opening = true;
    try {
      const click = clickSample();
      release();
      sample = plain ? null : click;
    } finally { opening = false; }
  }

  // Only the custom strip gives us a public view into the actual menu window.
  function measure() {
    if (!sample || !isOpen || strip.view.window.isNil()) return;
    const gap = placement(sample, item.button.window.frame, strip.view.window.frame,
      strip.view.frame.size.width, Number($.NSScreen.screens.count));
    if (gap) console.log("menu offset " + JSON.stringify(gap));
    sample = null;
  }

  function pressed(row) {   // one of the small buttons
    if (row.rows.length) {
      list = list === row.role ? null : row.role;
      return show();
    }
    menu.cancelTracking;
    return clicked(row);
  }

  const later = (after, selector, repeats) => $.NSRunLoop.currentRunLoop.addTimerForMode(
    $.NSTimer.timerWithTimeIntervalTargetSelectorUserInfoRepeats(after, target, selector, null, repeats),
    $.NSRunLoopCommonModes);

  /* Clicks. */
  function hide(until) {
    const why = hideFirst(until,
      () => { files.removeItemAtPathError(agentFile, null); return !files.fileExistsAtPath(agentFile); },
      () => $(JSON.stringify({ hidden: until, at: Math.floor(seconds()) }))
        .writeToFileAtomicallyEncodingError(hiddenFile, true, $.NSUTF8StringEncoding, null));
    if (why) { m.failed = why; return show(); }
    return $.NSApplication.sharedApplication.terminate(null);
  }

  function clicked(row) {
    if (row.tray === "refresh") return askAgain(false);
    if (row.tray) return hide(row.tray === "hide" ? "for-good" : "until-login");
    if (!row.run) return undefined;
    const t = task(row.run);
    if (!t) { m.failed = row.text; return show(); }
    clicks.push({ task: t, text: row.text });
    return undefined;
  }

  function tick() {
    const now = seconds(), slept = now - ticked > ASLEEP_S;
    ticked = now;
    for (const done of clicks.filter((c) => !c.task.isRunning)) {   // the latest click has the last word
      m.failed = done.task.terminationStatus === 0 ? null : done.text;
      clicks.splice(clicks.indexOf(done), 1);
    }
    if (slept) return askAgain(true);
    if (feed && now - m.heard > SILENT_S && now >= again) {   // alive and saying nothing: once more
      again = now + SILENT_S;
      return startFeed();
    }
    if (!feed && now >= again) startFeed();
    return show();
  }

  const id = ["void", ["id"]];
  ObjC.registerSubclass({
    name: "MuleboxBar", superclass: "NSObject", protocols: ["NSMenuDelegate", "NSApplicationDelegate"],
    methods: {
      "read:": { types: id, implementation: (note) => {
        if (!feed || !note.object.isEqual(feed.from)) return;
        const data = note.userInfo.objectForKey($.NSFileHandleNotificationDataItem);
        if (Number(data.length) === 0) { ended(); return; }   // JXA gives an NSUInteger as a string
        // Bytes as Latin-1, so a character cut in two by the pipe is whole again before it is read.
        const got = feed.rest + ObjC.unwrap($.NSString.alloc.initWithDataEncoding(data, $.NSISOLatin1StringEncoding));
        const lines = got.split("\n");
        feed.rest = lines.pop();
        readMore();
        const last = lines.filter((l) => l.trim()).pop();   // the newest is all that counts
        if (last) { try { heard(decodeURIComponent(escape(last))); } catch (e) { /* not UTF-8 */ } }
      } },
      "tick:": { types: id, implementation: tick },
      "woke:": { types: id, implementation: () => { ticked = seconds(); askAgain(true); } },
      "clicked:": { types: id, implementation: (sender) => clicked(JSON.parse(ObjC.unwrap(sender.representedObject))) },
      "menuNeedsUpdate:": { types: id, implementation: prepare },   // just before it opens
      "menu:willHighlightItem:": { types: ["void", ["id", "id"]], implementation: (of, one) => lit(of, one) },
      "menuDidClose:": { types: id, implementation: () => { isOpen = false; sample = null; later(CLOSED_S, "release:", false); } },
      "release:": { types: id, implementation: release },
      "measure:": { types: id, implementation: measure },
      "menuWillOpen:": { types: id, implementation: () => {
        isOpen = true;
        opened = rows;
        if (sample) later(0.1, "measure:", false);
        const seen = seenRun(m.said);
        if (seen) task(seen);
      } },
      "applicationWillTerminate:": { types: id, implementation: stopFeed },
    },
  });

  const target = $.MuleboxBar.alloc.init;
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);   // no Dock icon
  app.setDelegate(target);
  files.removeItemAtPathError(hiddenFile, null);   // started again, so no longer hidden
  item = $.NSStatusBar.systemStatusBar.statusItemWithLength($.NSVariableStatusItemLength);
  item.button.setFont($.NSFont.monospacedDigitSystemFontOfSizeWeight($.NSFont.menuBarFontOfSize(0).pointSize, $.NSFontWeightRegular));
  menu = newMenu();
  strip = buttonStrip(pressed);
  menu.setDelegate(target);
  item.setMenu(menu);
  later(TICK_S, "tick:", true);
  $.NSWorkspace.sharedWorkspace.notificationCenter.addObserverSelectorNameObject(target, "woke:", $.NSWorkspaceDidWakeNotification, $());
  startFeed();
  show();
  app.run;
}
