"""Linux backend (X11 via python-xlib + the XTEST extension).

Works on X11 sessions, and on Wayland for games running through XWayland
(Minecraft Java usually does). A "window handle" is an X window id."""

import os
import threading
import time

from Xlib import X, XK, display
from Xlib.error import XError
from Xlib.ext import xtest

from ._unix import SingleInstance  # noqa: F401

JAVA_EXES = {"java", "javaw"}
JAVA_EXES |= {n.strip().lower() for n in
              os.environ.get("MCMAP_EXTRA_PROCESSES", "").split(";") if n.strip()}

# our key name -> X keysym name
_KEYSYM = {
    "BACKSPACE": "BackSpace", "TAB": "Tab", "ENTER": "Return", "PAUSE": "Pause",
    "CAPSLOCK": "Caps_Lock", "ESC": "Escape", "SPACE": "space",
    "PAGEUP": "Prior", "PAGEDOWN": "Next", "END": "End", "HOME": "Home",
    "LEFT": "Left", "UP": "Up", "RIGHT": "Right", "DOWN": "Down",
    "INSERT": "Insert", "DELETE": "Delete",
    "LSHIFT": "Shift_L", "RSHIFT": "Shift_R", "LCTRL": "Control_L",
    "RCTRL": "Control_R", "LALT": "Alt_L", "RALT": "Alt_R",
    ";": "semicolon", "=": "equal", ",": "comma", "-": "minus", ".": "period",
    "/": "slash", "`": "grave", "[": "bracketleft", "\\": "backslash",
    "]": "bracketright", "'": "apostrophe",
}
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    _KEYSYM[_c] = _c.lower()
for _c in "0123456789":
    _KEYSYM[_c] = _c
    _KEYSYM["NUM" + _c] = "KP_" + _c
for _i in range(1, 13):
    _KEYSYM[f"F{_i}"] = f"F{_i}"
KEY_NAMES = _KEYSYM

_BUTTON = {"LEFT": 1, "MIDDLE": 2, "RIGHT": 3, "X1": 8, "X2": 9}

_local = threading.local()


def _d():
    """One X connection per thread (Xlib connections aren't thread-safe)."""
    d = getattr(_local, "d", None)
    if d is None:
        d = _local.d = display.Display()
        _local.atoms = {}
    return d


def _atom(name):
    d = _d()
    a = _local.atoms.get(name)
    if a is None:
        a = _local.atoms[name] = d.intern_atom(name)
    return a


def key_event(name, down):
    d = _d()
    code = d.keysym_to_keycode(XK.string_to_keysym(_KEYSYM[name]))
    if code:
        xtest.fake_input(d, X.KeyPress if down else X.KeyRelease, code)
        d.sync()


def mouse_button(name, down):
    d = _d()
    xtest.fake_input(d, X.ButtonPress if down else X.ButtonRelease, _BUTTON[name])
    d.sync()


def mouse_move(dx, dy):
    if not dx and not dy:
        return
    d = _d()
    xtest.fake_input(d, X.MotionNotify, detail=True, x=int(dx), y=int(dy))  # relative
    d.sync()


def mouse_wheel(clicks):
    """Positive = wheel up (button 4), negative = down (button 5)."""
    d = _d()
    btn = 4 if clicks > 0 else 5
    for _ in range(abs(int(clicks))):
        xtest.fake_input(d, X.ButtonPress, btn)
        xtest.fake_input(d, X.ButtonRelease, btn)
    d.sync()


# ---------------------------------------------------------------- windows

def _win(wid):
    return _d().create_resource_object("window", wid)


def _prop(wid, name, ptype=X.AnyPropertyType):
    try:
        p = _win(wid).get_full_property(_atom(name), ptype)
        return p.value if p else None
    except XError:
        return None


def window_title(wid):
    if not wid:
        return ""
    v = _prop(wid, "_NET_WM_NAME", _atom("UTF8_STRING")) or _prop(wid, "WM_NAME")
    if isinstance(v, bytes):
        v = v.decode("utf-8", "replace")
    return v or ""


def window_pid(wid):
    v = _prop(wid, "_NET_WM_PID") if wid else None
    return int(v[0]) if v is not None and len(v) else 0


_exe_cache = {}


def process_exe(pid):
    if pid in _exe_cache:
        return _exe_cache[pid]
    name = ""
    try:
        name = os.path.basename(os.readlink(f"/proc/{pid}/exe")).lower()
    except OSError:
        try:
            with open(f"/proc/{pid}/comm") as f:
                name = f.read().strip().lower()
        except OSError:
            pass
    if len(_exe_cache) > 512:
        _exe_cache.clear()
    _exe_cache[pid] = name
    return name


def is_minecraft_window(wid):
    if not wid or not window_title(wid).startswith("Minecraft"):
        return False
    return process_exe(window_pid(wid)) in JAVA_EXES


def find_minecraft_windows():
    root = _d().screen().root
    try:
        p = root.get_full_property(_atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
    except XError:
        p = None
    ids = list(p.value) if p else []
    return [w for w in ids if is_minecraft_window(w)]


def foreground_window():
    root = _d().screen().root
    try:
        p = root.get_full_property(_atom("_NET_ACTIVE_WINDOW"), X.AnyPropertyType)
        return int(p.value[0]) if p and len(p.value) else 0
    except XError:
        return 0


# ---------------------------------------------------------------- cursor

_grab_cache = [0.0, False]


def cursor_captured(wid):
    """GLFW grabs the pointer while you play and releases it in menus.
    Probe by trying to grab it ourselves (and letting go at once)."""
    now = time.monotonic()
    if now - _grab_cache[0] < 0.15:
        return _grab_cache[1]
    d = _d()
    root = d.screen().root
    try:
        r = root.grab_pointer(False, 0, X.GrabModeAsync, X.GrabModeAsync,
                              X.NONE, X.NONE, X.CurrentTime)
        if r == X.GrabSuccess:
            d.ungrab_pointer(X.CurrentTime)
        d.sync()
        captured = r == X.AlreadyGrabbed
    except XError:
        captured = False
    _grab_cache[:] = [now, captured]
    return captured


def client_rect_on_screen(wid):
    if not wid:
        return None
    try:
        w = _win(wid)
        g = w.get_geometry()
        t = w.translate_coords(_d().screen().root, 0, 0)
        x, y = -t.x, -t.y
        return (x, y, x + g.width, y + g.height)
    except XError:
        return None


def cursor_pos():
    p = _d().screen().root.query_pointer()
    return p.root_x, p.root_y


def set_cursor_pos(x, y):
    d = _d()
    d.screen().root.warp_pointer(int(x), int(y))
    d.sync()


def window_under_cursor_is(wid):
    # A focused game window is normally on top; check the cursor is inside it.
    r = client_rect_on_screen(wid)
    if not r:
        return False
    x, y = cursor_pos()
    return r[0] <= x < r[2] and r[1] <= y < r[3] and foreground_window() == wid


def high_res_timer(enable=True):
    pass
