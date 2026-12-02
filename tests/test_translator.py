"""Logic tests for the controller -> keyboard/mouse translator (no real input
is sent). Run:  python -m pytest tests   or   python tests/test_translator.py"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from mcmapper.engine import Translator
from mcmapper.profiles import default_profile, parse_output


class Sink:
    def __init__(self):
        self.log = []
    def key(self, n, d): self.log.append(("key", n, d))
    def mouse(self, n, d, menu=False): self.log.append(("mouse", n, d))
    def wheel(self, c, menu=False): self.log.append(("wheel", c))
    def move(self, dx, dy, menu=False): self.log.append(("move", dx, dy))
    def take(self):
        out, self.log = self.log, []
        return out


def make():
    s = Sink()
    t = Translator(s)
    t.set_profile(default_profile())
    return t, s


def step(t, values, layer="game", active=True, dt=0.004, now=0.0):
    t.update(values, active, layer, dt, now)


def test_parse_output():
    assert parse_output("LShift + Mouse Left") == [("key", "LSHIFT"), ("mouse", "LEFT")]
    assert parse_output("wheel up") == [("wheel", 1)]
    assert parse_output("None") == []
    assert parse_output("Banana") is None


def test_jump_press_release():
    t, s = make()
    step(t, {})
    step(t, {"pad:a": 1.0})
    assert s.take() == [("key", "SPACE", True)]
    step(t, {"pad:a": 1.0})
    assert s.take() == []
    step(t, {})
    assert s.take() == [("key", "SPACE", False)]


def test_stick_walk_threshold():
    t, s = make()
    step(t, {"pad:lefty-": 0.2})
    assert s.take() == []
    step(t, {"pad:lefty-": 0.9, "pad:leftx+": 0.5})
    assert set(s.take()) == {("key", "W", True), ("key", "D", True)}
    step(t, {"pad:lefty-": 0.9})
    assert s.take() == [("key", "D", False)]


def test_trigger_attack_and_menu_layer_swap():
    t, s = make()
    step(t, {"pad:righttrigger+": 1.0})
    assert s.take() == [("mouse", "LEFT", True)]
    # menu opens while RT still held: attack releases, quick-move must NOT start
    step(t, {"pad:righttrigger+": 1.0}, layer="menu")
    assert s.take() == [("mouse", "LEFT", False)]
    step(t, {}, layer="menu")
    step(t, {"pad:righttrigger+": 1.0}, layer="menu")
    assert s.take() == [("key", "LSHIFT", True), ("mouse", "LEFT", True)]
    step(t, {}, layer="menu")
    assert s.take() == [("mouse", "LEFT", False), ("key", "LSHIFT", False)]


def test_held_button_when_focus_arrives_does_not_fire():
    t, s = make()
    step(t, {"pad:a": 1.0}, active=False)
    step(t, {"pad:a": 1.0})
    assert s.take() == []
    step(t, {})
    step(t, {"pad:a": 1.0})
    assert s.take() == [("key", "SPACE", True)]


def test_focus_loss_releases_everything():
    t, s = make()
    step(t, {"pad:a": 1.0, "pad:lefty-": 1.0})
    s.take()
    step(t, {"pad:a": 1.0, "pad:lefty-": 1.0}, active=False)
    assert set(s.take()) == {("key", "SPACE", False), ("key", "W", False)}


def test_hotbar_wheel_with_repeat():
    t, s = make()
    step(t, {}, now=0)
    step(t, {"pad:rightshoulder": 1}, now=0.0)
    assert s.take() == [("wheel", -1)]
    step(t, {"pad:rightshoulder": 1}, now=0.2)
    assert s.take() == []
    step(t, {"pad:rightshoulder": 1}, now=0.45)
    assert s.take() == [("wheel", -1)]


def test_camera_deadzone_and_speed():
    t, s = make()
    step(t, {"pad:rightx+": 0.1}, dt=0.1)
    assert s.take() == []
    step(t, {"pad:rightx+": 1.0}, dt=0.1)   # full stick: 900 counts/s * 0.1 s
    (kind, dx, dy), = s.take()
    assert kind == "move" and dx == 90 and dy == 0
    p = default_profile()
    p["settings"]["invert_y"] = True
    t.set_profile(p)
    step(t, {"pad:righty-": 1.0}, dt=0.1)
    assert s.take() == [("move", 0, 90)]
    step(t, {"pad:lefty-": 1.0}, dt=0.1, layer="menu")   # invert only in game
    assert s.take() == [("move", 0, -70)]


def test_menu_cursor_is_left_stick():
    t, s = make()
    step(t, {"pad:rightx+": 1.0}, dt=0.1, layer="menu")   # right stick: nothing in menus
    assert s.take() == []
    step(t, {"pad:leftx+": 1.0}, dt=0.1, layer="menu")    # left stick moves the cursor
    assert s.take() == [("move", 70, 0)]
    step(t, {}, layer="menu")
    step(t, {"pad:leftx+": 1.0}, dt=0.1, layer="game")    # ...but walks in game
    assert s.take() == [("key", "D", True)]


def test_shared_output_refcount():
    # pause (both) and menu_back both send Esc; holding both keeps one Esc down
    t, s = make()
    step(t, {}, layer="menu")
    step(t, {"pad:start": 1, "pad:b": 1}, layer="menu")
    assert s.take() == [("key", "ESC", True)]
    step(t, {"pad:b": 1}, layer="menu")
    assert s.take() == []
    step(t, {}, layer="menu")
    assert s.take() == [("key", "ESC", False)]


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            n += 1
            print("ok", name)
    print(f"{n} tests passed")
