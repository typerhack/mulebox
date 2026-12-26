"""The Mac status button during menu updates, without starting an icon."""

from mulebox.client import tray_macos

from .test_tray_mac_view import javascript


def test_only_changes_to_the_button_reach_it_and_tracking_defers_them():
    assert javascript(["view.js"], """(() => {
      const writes = [], button = {};
      for (const key of ["Image", "Title", "ImagePosition", "AppearsDisabled", "ToolTip", "AccessibilityLabel"])
        button["set" + key] = () => writes.push(key);
      let painted = null;
      const draw = (v, tracking) => {
        painted = updateButton(button, painted, v, tracking, () => 1, 2, 3);
        return writes.splice(0);
      };
      const idle = {icon: "idle", logo: "e", label: "", title: "Idle", dim: false};
      const busy = {...idle, icon: "running", label: "2", title: "2 running"};
      draw(idle, false);
      return [draw({...idle, rows: ["1m ago"]}, false), draw(busy, true), draw(busy, false),
              draw({...busy, label: "3"}, false)];
    })()""") == [[], [], ["Image", "Title", "ImagePosition", "ToolTip", "AccessibilityLabel"], ["Title"]]


def test_the_menu_opens_under_the_icon_that_was_clicked_on_either_display():
    assert javascript(["view.js"], """(() => {
      const frame = (x, y, width, height) => ({origin: {x, y}, size: {width, height}});
      const screens = [{frame: frame(0, 0, 1920, 1080), visible: frame(0, 0, 1920, 1050)},
                       {frame: frame(-1512, -53, 1512, 982), visible: frame(-1512, -53, 1512, 949)}];
      const big = frame(1017, 1050, 34, 30), small = frame(-1163, 896, 34, 33);
      const on = {x: 1034, y: 1068, inside: 17}, built = {x: -1143, y: 913, inside: 17};
      const hidden = [{frame: screens[0].frame, visible: screens[0].frame}];
      return [menuSpot(big, on, screens), menuSpot(small, built, screens), menuSpot({...big, origin: {x: 1017, y: 1053}}, {...on, x: 1080}, screens),
              menuSpot(frame(757, 1047, 34, 33), on, screens), menuSpot(frame(-903, 899, 34, 30), built, screens),
              menuSpot(small, on, screens), menuSpot(small, null, screens), menuSpot(frame(757, 1047, 34, 30), on, hidden)];
    })()""") == [
        {"x": 1012, "y": 1044}, {"x": -1168, "y": 890}, {"x": 1012, "y": 1044},  # under it, the hand moving on or not
        {"x": 1012, "y": 1044}, {"x": -1165, "y": 890},  # the first click after the other display: still on its way
        {"x": 1012, "y": 1044}, {"x": -1168, "y": 890},  # not yet moved at all; a key means the icon where it is
        {"x": 1012, "y": 1044}]                          # a menu bar that hides itself


def test_macos_does_not_place_the_menu():
    app = tray_macos.script()
    assert "item.setMenu(" not in app and "menuSpot(button.window.frame" in app
