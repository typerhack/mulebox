"""The Mac status button during menu updates, without starting an icon."""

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


def test_offset_is_measured_from_click_even_on_a_screen_left_of_the_main_one():
    assert javascript(["view.js"], """(() => {
      const frame = (x, width) => ({origin: {x}, size: {width}});
      const screen = {origin: {x: -1512, y: 0}, size: {width: 1512, height: 982}};
      const at = x => placement({x: -500, anchor: -500, sameDisplay: containsPoint(screen, {x, y: 900})},
                                frame(-512, 24), frame(x, 336), 308, 2);
      return [at(-700), at(-250), at(0)];
    })()""") == [None, [250, 586, 0, 0, 24, 308, 2, "yes"], [500, 836, 0, 0, 24, 308, 2, "no"]]


def test_only_mouse_down_inside_the_status_button_is_sampled():
    assert javascript(["view.js"], """(() => {
      const button = {window: {windowNumber: 7}, convertPointFromView: p => p,
                      bounds: {origin: {x: 0, y: 0}, size: {width: 24, height: 22}}};
      const down = (type, windowNumber = 7, x = 12) =>
        iconDown({type, windowNumber, locationInWindow: {x, y: 10}}, button, 1, 3);
      return [iconDown(null, button, 1, 3), down(10), down(2), down(1, 8), down(1, 7, 24), down(1), down(3)];
    })()""") == [False, False, False, False, False, True, True]
