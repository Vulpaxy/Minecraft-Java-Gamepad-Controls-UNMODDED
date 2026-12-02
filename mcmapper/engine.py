"""Background engine: reads controllers with SDL2 (via pygame), watches for
Minecraft, and turns controller input into keyboard/mouse input while
Minecraft is the focused window.

Runs in its own thread. The UI talks to it through set_profile(),
start_capture() etc. and reads `snapshot()`; the engine reports events
(Minecraft started/stopped, a captured binding, ...) on `events`."""

import json
import math
import os
import queue
import threading
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
# Keep reading the controller while *our* window isn't focused (i.e. while
# you're playing Minecraft). Without this SDL ignores background input.
os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"

from . import osapi as winapi   # this OS's input/window backend
from .profiles import (ACTION_IDS, ACTION_INFO, MOVEMENT_ACTIONS,
                       STICK_ACTIONS, parse_output)

TICK_HZ = 250

PAD_BUTTONS = ["a", "b", "x", "y", "back", "guide", "start", "leftstick",
               "rightstick", "leftshoulder", "rightshoulder", "dpup", "dpdown",
               "dpleft", "dpright"]
PAD_AXES = ["leftx", "lefty", "rightx", "righty", "lefttrigger", "righttrigger"]


# ====================================================================== devices

class PadDevice:
    """A controller SDL recognises (Xbox/XInput, PlayStation, Switch, and most
    generic DirectInput pads that are in SDL's mapping database). Gives a
    standard Xbox-style layout no matter the brand."""
    kind = "pad"

    def __init__(self, index):
        import pygame
        from pygame._sdl2 import controller
        self.ctl = controller.Controller(index)
        js = pygame.joystick.Joystick(index)
        self.name = js.get_name()
        self.instance_id = js.get_instance_id()
        self._buttons = [(n, getattr(pygame, "CONTROLLER_BUTTON_" + _sdl_btn(n)))
                         for n in PAD_BUTTONS]
        self._axes = [(n, getattr(pygame, "CONTROLLER_AXIS_" + _sdl_axis(n)))
                      for n in PAD_AXES]

    def read(self, out):
        for n, c in self._buttons:
            if self.ctl.get_button(c):
                out["pad:" + n] = 1.0
        for n, c in self._axes:
            v = max(-1.0, min(1.0, self.ctl.get_axis(c) / 32767.0))
            _put_axis(out, "pad:" + n, v, trigger=n.endswith("trigger"))

    def close(self):
        try:
            self.ctl.quit()
        except Exception:
            pass


def _sdl_btn(n):
    return {"dpup": "DPAD_UP", "dpdown": "DPAD_DOWN", "dpleft": "DPAD_LEFT",
            "dpright": "DPAD_RIGHT"}.get(n, n.upper())


def _sdl_axis(n):
    return {"lefttrigger": "TRIGGERLEFT", "righttrigger": "TRIGGERRIGHT"}.get(n, n.upper())


def _put_axis(out, base, v, trigger=False):
    if v > 0:
        out[base + "+"] = max(out.get(base + "+", 0.0), v)
    elif v < 0 and not trigger:
        out[base + "-"] = max(out.get(base + "-", 0.0), -v)


class JoyDevice:
    """Any other joystick/gamepad, read raw: numbered buttons, axes, hats."""
    kind = "joy"

    def __init__(self, index):
        import pygame
        self.js = pygame.joystick.Joystick(index)
        self.name = self.js.get_name()
        self.instance_id = self.js.get_instance_id()

    def read(self, out):
        js = self.js
        for i in range(js.get_numbuttons()):
            if js.get_button(i):
                out[f"joy:b{i}"] = 1.0
        for i in range(js.get_numaxes()):
            v = max(-1.0, min(1.0, js.get_axis(i)))
            _put_axis(out, f"joy:a{i}", v)
            out[f"joy:a{i}~"] = max(out.get(f"joy:a{i}~", 0.0), (v + 1.0) / 2.0)
        for i in range(js.get_numhats()):
            x, y = js.get_hat(i)
            if y > 0: out[f"joy:h{i}up"] = 1.0
            if y < 0: out[f"joy:h{i}down"] = 1.0
            if x < 0: out[f"joy:h{i}left"] = 1.0
            if x > 0: out[f"joy:h{i}right"] = 1.0

    def close(self):
        try:
            self.js.quit()
        except Exception:
            pass


class FakeDevice:
    """Test hook: reads {"codes": {"pad:a": 1, ...}} from a JSON file every
    tick. Enabled with the MCMAP_FAKE_PAD environment variable."""
    kind = "pad"
    instance_id = -1

    def __init__(self, path):
        self.path = path
        self.name = "Test pad (file)"
        try:                       # optional {"name": "..."} for demos/screenshots
            with open(path, encoding="utf-8") as f:
                self.name = json.load(f).get("name") or self.name
        except Exception:
            pass
        self._mtime = None
        self._codes = {}

    def read(self, out):
        try:
            m = os.path.getmtime(self.path)
            if m != self._mtime:
                with open(self.path, encoding="utf-8") as f:
                    self._codes = {k: float(v) for k, v in json.load(f).get("codes", {}).items()}
                self._mtime = m
        except Exception:
            pass
        for k, v in self._codes.items():
            out[k] = max(out.get(k, 0.0), v)

    def close(self):
        pass


# =================================================================== translator

class SendInputSink:
    """Sends real input. In menus the cursor is kept inside the Minecraft
    window, so a controller 'click' can never land on another program."""

    def __init__(self):
        self.target = None   # Minecraft's hwnd, set by the engine each tick
        self._skipped = set()

    def _rect(self):
        r = winapi.client_rect_on_screen(self.target)
        return r if r and r[2] - r[0] > 4 and r[3] - r[1] > 4 else None

    def _ensure_inside(self):
        """Put the cursor inside Minecraft if it wandered off, and report
        whether Minecraft is really the window under it (another window,
        e.g. an always-on-top one, could be covering that spot)."""
        r = self._rect()
        if not r:
            return True
        x, y = winapi.cursor_pos()
        if not (r[0] <= x < r[2] and r[1] <= y < r[3]):
            winapi.set_cursor_pos((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
        return winapi.window_under_cursor_is(self.target)

    def key(self, name, down): winapi.key_event(name, down)

    def mouse(self, name, down, menu=False):
        if down and menu and not self._ensure_inside():
            self._skipped.add(name)     # don't click on some other window
            return
        if not down and name in self._skipped:
            self._skipped.discard(name)
            return
        winapi.mouse_button(name, down)

    def wheel(self, clicks, menu=False):
        if menu and not self._ensure_inside():
            return
        winapi.mouse_wheel(clicks)

    def move(self, dx, dy, menu=False):
        r = self._rect() if menu else None
        if not r:
            winapi.mouse_move(dx, dy)   # in-game: raw relative motion
            return
        x, y = winapi.cursor_pos()
        if not (r[0] <= x < r[2] and r[1] <= y < r[3]):
            x, y = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        winapi.set_cursor_pos(min(max(x + dx, r[0]), r[2] - 1),
                              min(max(y + dy, r[1]), r[3] - 1))


WHEEL_REPEAT_DELAY = 0.40
WHEEL_REPEAT_EVERY = 0.12


class Translator:
    """Pure logic: controller values in, key/mouse events out (via `sink`)."""

    def __init__(self, sink=None):
        self.sink = sink or SendInputSink()
        self.held = []          # ordered list of ("key"|"mouse", name) currently down
        self.active = set()     # action ids currently active
        self.prev_pressed = {}  # action id -> was its input pressed last tick
        self.wheel_next = {}    # action id -> time of next wheel repeat
        self.acc = [0.0, 0.0]   # sub-pixel mouse movement
        self.set_profile(None)

    def set_profile(self, profile):
        self.profile = profile
        self.outputs = {}
        if profile:
            for aid in ACTION_IDS:
                toks = parse_output(profile["bindings"][aid]["output"])
                self.outputs[aid] = toks or []

    # -- helpers
    @staticmethod
    def _value(values, codes):
        return max((values.get(c, 0.0) for c in codes), default=0.0)

    def release_all(self):
        for kind, name in reversed(self.held):
            self._emit(kind, name, False)
        self.held = []
        self.active.clear()
        self.wheel_next.clear()
        self.acc = [0.0, 0.0]

    def _emit(self, kind, name, down, menu=False):
        if kind == "key":
            self.sink.key(name, down)
        else:
            self.sink.mouse(name, down, menu=menu)

    # -- main step
    def update(self, values, active, layer, dt, now=None):
        """values: code -> 0..1, active: Minecraft focused & enabled,
        layer: 'game' or 'menu'."""
        now = time.monotonic() if now is None else now
        p = self.profile
        if not p:
            return
        b = p["bindings"]
        s = p["settings"]
        menu = layer == "menu"

        if not active:
            if self.held or self.active:
                self.release_all()
            # Remember what's held so buttons held while switching windows
            # don't fire the moment Minecraft gets focus.
            for aid in ACTION_IDS:
                self.prev_pressed[aid] = self._value(values, b[aid]["codes"]) >= 0.5
            self.acc = [0.0, 0.0]
            return

        # ---- buttons / keys
        desired = []
        for aid in ACTION_IDS:
            if aid in STICK_ACTIONS:
                continue
            codes = b[aid]["codes"]
            v = self._value(values, codes)
            thr = s["move_threshold"] if aid in MOVEMENT_ACTIONS else s["press_threshold"]
            was_active = aid in self.active
            if was_active:
                thr *= 0.8  # a little hysteresis so analog inputs don't chatter
            pressed = v >= thr
            lay = ACTION_INFO[aid]["layer"]
            layer_ok = lay == "both" or lay == layer
            if was_active:
                now_active = pressed and layer_ok
            else:
                # Only start on a fresh press in the right layer, so e.g. holding
                # A (jump) while a menu opens doesn't turn into a click.
                now_active = pressed and layer_ok and not self.prev_pressed.get(aid, False)
            self.prev_pressed[aid] = pressed

            toks = self.outputs.get(aid, [])
            if now_active:
                self.active.add(aid)
                for t in toks:
                    if t[0] == "wheel":
                        if not was_active:
                            self.sink.wheel(t[1], menu=menu)
                            self.wheel_next[aid] = now + WHEEL_REPEAT_DELAY
                        elif now >= self.wheel_next.get(aid, now + 1):
                            self.sink.wheel(t[1], menu=menu)
                            self.wheel_next[aid] = now + WHEEL_REPEAT_EVERY
                    elif t not in desired:
                        desired.append(t)
            else:
                self.active.discard(aid)
                self.wheel_next.pop(aid, None)

        for t in reversed(self.held):
            if t not in desired:
                self._emit(t[0], t[1], False)
        self.held = [t for t in self.held if t in desired]
        for t in desired:
            if t not in self.held:
                self._emit(t[0], t[1], True, menu=menu)
                self.held.append(t)

        # ---- camera (playing) / cursor (menus) -- separate sticks
        pre = "cursor_" if menu else "look_"
        x = self._value(values, b[pre + "right"]["codes"]) - self._value(values, b[pre + "left"]["codes"])
        y = self._value(values, b[pre + "down"]["codes"]) - self._value(values, b[pre + "up"]["codes"])
        mag = math.hypot(x, y)
        dz = s["stick_deadzone"]
        if mag <= dz or mag == 0:
            self.acc = [0.0, 0.0]
            return
        scaled = min(1.0, (mag - dz) / max(1e-6, 1.0 - dz)) ** max(0.2, s["response_curve"])
        x, y = x / mag * scaled, y / mag * scaled
        if layer == "game" and s["invert_y"]:
            y = -y
        speed = s["look_sensitivity"] if layer == "game" else s["cursor_speed"]
        self.acc[0] += x * speed * dt
        self.acc[1] += y * speed * dt
        dx, dy = int(self.acc[0]), int(self.acc[1])
        if dx or dy:
            self.acc[0] -= dx
            self.acc[1] -= dy
            self.sink.move(dx, dy, menu=menu)


# ======================================================================= engine

class Engine(threading.Thread):
    def __init__(self, single_instance=None):
        super().__init__(daemon=True, name="mcmapper-engine")
        self.events = queue.Queue()
        self.single_instance = single_instance
        self._lock = threading.Lock()
        self._cmd = queue.Queue()
        self._running = True
        self._snap = {"devices": [], "values": {}, "mc_running": False,
                      "mc_title": "", "mc_focused": False, "layer": "game",
                      "translating": False, "enabled": True, "error": ""}
        self.enabled = True
        self.translator = Translator()
        self.devices = []
        self.capture = None   # baseline values while waiting for a bind
        self._capture_armed = False
        self.ready = threading.Event()

    # ---- API for the UI thread
    def set_profile(self, profile):
        self._cmd.put(("profile", profile))

    def set_enabled(self, on):
        self._cmd.put(("enabled", bool(on)))

    def start_capture(self):
        self._cmd.put(("capture", True))

    def cancel_capture(self):
        self._cmd.put(("capture", False))

    def stop(self):
        self._running = False

    def snapshot(self):
        with self._lock:
            return dict(self._snap)

    # ---- thread
    def run(self):
        try:
            self._run()
        except Exception as e:  # keep the UI alive and show the problem
            import traceback
            traceback.print_exc()
            with self._lock:
                self._snap["error"] = f"Engine crashed: {e}"
            self.events.put(("error", str(e)))
        finally:
            try:
                self.translator.release_all()
            except Exception:
                pass
            winapi.high_res_timer(False)

    def _open_devices(self):
        import pygame
        from pygame._sdl2 import controller
        for d in self.devices:
            d.close()
        self.devices = []
        for i in range(pygame.joystick.get_count()):
            try:
                if controller.is_controller(i):
                    self.devices.append(PadDevice(i))
                else:
                    self.devices.append(JoyDevice(i))
            except Exception as e:
                print("could not open joystick", i, e)
        fake = os.environ.get("MCMAP_FAKE_PAD")
        if fake:
            self.devices.append(FakeDevice(fake))
        self.events.put(("devices", [(d.name, d.kind) for d in self.devices]))

    def _run(self):
        import pygame
        from pygame._sdl2 import controller
        pygame.display.init()
        pygame.joystick.init()
        controller.init()
        winapi.high_res_timer(True)
        self._open_devices()
        self.ready.set()

        device_events = {pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED}
        mc_hwnds = []
        mc_pids = set()
        fg_cache = (None, False)
        next_watch = 0.0
        next_publish = 0.0
        last = time.perf_counter()
        period = 1.0 / TICK_HZ

        while self._running:
            t0 = time.perf_counter()
            dt = min(0.05, t0 - last)
            last = t0
            now = time.monotonic()

            # -- commands from UI
            while True:
                try:
                    cmd, arg = self._cmd.get_nowait()
                except queue.Empty:
                    break
                if cmd == "profile":
                    self.translator.release_all()
                    self.translator.set_profile(arg)
                elif cmd == "enabled":
                    self.enabled = arg
                elif cmd == "capture":
                    self.capture = {} if arg else None
                    self._capture_armed = False

            # -- SDL events (hot-plug)
            replug = False
            for ev in pygame.event.get():
                if ev.type in device_events:
                    replug = True
            if replug:
                self.translator.release_all()
                self._open_devices()

            values = {}
            for d in self.devices:
                try:
                    d.read(values)
                except Exception:
                    pass

            # -- watch for Minecraft
            if now >= next_watch:
                next_watch = now + 1.0
                mc_hwnds = winapi.find_minecraft_windows()
                pids = {winapi.window_pid(h) for h in mc_hwnds}
                new = pids - mc_pids
                if new:
                    self.events.put(("mc_started", winapi.window_title(mc_hwnds[0])))
                if mc_pids and not pids:
                    self.events.put(("mc_stopped", None))
                mc_pids = pids
                if self.single_instance and self.single_instance.show_requested():
                    self.events.put(("show", None))

            fg = winapi.foreground_window()
            if fg != fg_cache[0]:
                fg_cache = (fg, winapi.is_minecraft_window(fg))
            mc_focused = fg_cache[1]

            # -- capture ("press a button to bind")
            capturing = self.capture is not None
            if capturing:
                self._do_capture(values)

            layer = "game"
            if mc_focused and self.translator.profile and \
                    self.translator.profile["settings"]["menu_mode"]:
                layer = "game" if winapi.cursor_captured(fg) else "menu"

            translating = mc_focused and self.enabled and not capturing
            if hasattr(self.translator.sink, "target"):
                self.translator.sink.target = fg if mc_focused else None
            self.translator.update(values, translating, layer, dt, now)

            state = (mc_focused, layer, translating, bool(values))
            if state != getattr(self, "_last_state", None):
                self._last_state = state
                print(f"{time.strftime('%H:%M:%S')} focused={mc_focused} layer={layer} "
                      f"translating={translating} input={sorted(k for k, v in values.items() if v >= 0.2)[:4]} "
                      f"fg={winapi.window_title(fg)[:40]!r} ({winapi.process_exe(winapi.window_pid(fg))})", flush=True)

            if now >= next_publish:
                next_publish = now + 0.03
                title = winapi.window_title(mc_hwnds[0]) if mc_hwnds else ""
                with self._lock:
                    self._snap.update(
                        devices=[(d.name, d.kind) for d in self.devices],
                        values=values, mc_running=bool(mc_hwnds), mc_title=title,
                        mc_focused=mc_focused, layer=layer,
                        translating=translating, enabled=self.enabled)

            spare = period - (time.perf_counter() - t0)
            if spare > 0:
                time.sleep(spare)

    def _do_capture(self, values):
        # Take the first input that moves well away from where it was resting.
        # The baseline follows inputs *down*, so a button that was already held
        # when you clicked Bind counts once you release and press it again.
        if not self._capture_armed:
            self._capture_armed = True
            self.capture = dict(values)
            return
        base = self.capture
        for code in list(base):
            base[code] = min(base[code], values.get(code, 0.0))
        deltas = {c: v - base.get(c, 0.0) for c, v in values.items()}
        best = max(deltas, key=deltas.get, default=None)
        if best and deltas[best] > 0.6:
            # A raw trigger that rests at -1 shows up as both "a2+" and "a2~";
            # the "~" form uses its whole travel, so prefer it then.
            if best.endswith("+") and deltas.get(best[:-1] + "~", 0) >= deltas[best] - 0.05:
                best = best[:-1] + "~"
            self.capture = None
            self.events.put(("captured", best))
