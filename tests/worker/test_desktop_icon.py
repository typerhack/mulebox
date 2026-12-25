"""What a node says of the icon in its own desktop's bar (worker/desktop_icon.py, M31.6)."""

from mulebox.worker.desktop_icon import LOOK_S, READ_S, Watch


class Now:
    done = True


def watch(said, desktop, **more):
    looks = []

    def start(work):
        looks.append(True)
        work()
        return Now()
    return Watch(read=lambda: said[0], desktop=lambda: desktop[0], start=start, **more), looks


def test_a_server_says_nothing_and_a_desktop_its_state():
    none, on = {"os": "linux", "state": "none", "notify": False}, {"os": "linux", "state": "on", "notify": True}
    said, desktop = [none], [False]
    icon, looks = watch(said, desktop)
    assert icon.fields(0) == {}
    desktop[0] = True
    assert icon.fields(1) == {} and len(looks) == 1  # looked for a while ago
    assert icon.fields(LOOK_S) == {"icon": none} and len(looks) == 2
    said[0] = on
    assert icon.fields(LOOK_S + 1) == {"icon": none}  # its files are read again after a moment
    assert icon.fields(LOOK_S + READ_S) == {"icon": on}
    desktop[0] = False  # installed: listed with nobody logged in too
    assert icon.fields(LOOK_S * 3) == {"icon": on} and len(looks) == 2


def test_a_node_in_another_place_or_with_no_icon_for_its_system_says_nothing():
    icon, looks = watch([{"os": "linux", "state": "on", "notify": False}], [True], far=True)
    assert icon.fields(0) == {} and looks == []
    assert watch([None], [True])[0].fields(0) == {}
