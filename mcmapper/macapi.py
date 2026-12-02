"""macOS backend (Quartz events + Accessibility API, via PyObjC).

The app needs the *Accessibility* permission (System Settings → Privacy &
Security → Accessibility) to send keys/mouse and to read window titles.
A "window handle" here is the process id of the Minecraft (java) process."""

import os

import Quartz
from AppKit import NSWorkspace
from ApplicationServices import (AXIsProcessTrustedWithOptions,
                                 AXUIElementCopyAttributeValue,
                                 AXUIElementCreateApplication,
                                 AXValueGetValue, kAXFocusedWindowAttribute,
                                 kAXMainWindowAttribute, kAXPositionAttribute,
                                 kAXSizeAttribute, kAXTitleAttribute,
                                 kAXTrustedCheckOptionPrompt, kAXValueCGPointType,
                                 kAXValueCGSizeType, kAXWindowsAttribute)

JAVA_EXES = {"java", "javaw"}
JAVA_EXES |= {n.strip().lower() for n in
              os.environ.get("MCMAP_EXTRA_PROCESSES", "").split(";") if n.strip()}

# macOS virtual key codes (US layout positions)
KEY_NAMES = {
    "A": 0x00, "S": 0x01, "D": 0x02, "F": 0x03, "H": 0x04, "G": 0x05, "Z": 0x06,
    "X": 0x07, "C": 0x08, "V": 0x09, "B": 0x0B, "Q": 0x0C, "W": 0x0D, "E": 0x0E,
    "R": 0x0F, "Y": 0x10, "T": 0x11, "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15,
    "6": 0x16, "5": 0x17, "=": 0x18, "9": 0x19, "7": 0x1A, "-": 0x1B, "8": 0x1C,
    "0": 0x1D, "]": 0x1E, "O": 0x1F, "U": 0x20, "[": 0x21, "I": 0x22, "P": 0x23,
    "ENTER": 0x24, "L": 0x25, "J": 0x26, "'": 0x27, "K": 0x28, ";": 0x29,
    "\\": 0x2A, ",": 0x2B, "/": 0x2C, "N": 0x2D, "M": 0x2E, ".": 0x2F,
    "TAB": 0x30, "SPACE": 0x31, "`": 0x32, "BACKSPACE": 0x33, "ESC": 0x35,
    "LSHIFT": 0x38, "CAPSLOCK": 0x39, "LALT": 0x3A, "LCTRL": 0x3B,
    "RSHIFT": 0x3C, "RALT": 0x3D, "RCTRL": 0x3E,
    "F1": 0x7A, "F2": 0x78, "F3": 0x63, "F4": 0x76, "F5": 0x60, "F6": 0x61,
    "F7": 0x62, "F8": 0x64, "F9": 0x65, "F10": 0x6D, "F11": 0x67, "F12": 0x6F,
    "HOME": 0x73, "PAGEUP": 0x74, "DELETE": 0x75, "END": 0x77, "PAGEDOWN": 0x79,
    "LEFT": 0x7B, "RIGHT": 0x7C, "DOWN": 0x7D, "UP": 0x7E, "INSERT": 0x72,
    "NUM0": 0x52, "NUM1": 0x53, "NUM2": 0x54, "NUM3": 0x55, "NUM4": 0x56,
    "NUM5": 0x57, "NUM6": 0x58, "NUM7": 0x59, "NUM8": 0x5B, "NUM9": 0x5C,
    "PAUSE": 0x71,
}

_MOD_FLAGS = {
    "LSHIFT": Quartz.kCGEventFlagMaskShift, "RSHIFT": Quartz.kCGEventFlagMaskShift,
    "LCTRL": Quartz.kCGEventFlagMaskControl, "RCTRL": Quartz.kCGEventFlagMaskControl,
    "LALT": Quartz.kCGEventFlagMaskAlternate, "RALT": Quartz.kCGEventFlagMaskAlternate,
}
_held_mods = set()
_held_buttons = set()

_BTN = {  # name -> (button number, down type, up type, drag type)
    "LEFT": (Quartz.kCGMouseButtonLeft, Quartz.kCGEventLeftMouseDown,
             Quartz.kCGEventLeftMouseUp, Quartz.kCGEventLeftMouseDragged),
    "RIGHT": (Quartz.kCGMouseButtonRight, Quartz.kCGEventRightMouseDown,
              Quartz.kCGEventRightMouseUp, Quartz.kCGEventRightMouseDragged),
    "MIDDLE": (Quartz.kCGMouseButtonCenter, Quartz.kCGEventOtherMouseDown,
               Quartz.kCGEventOtherMouseUp, Quartz.kCGEventOtherMouseDragged),
    "X1": (3, Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp,
           Quartz.kCGEventOtherMouseDragged),
    "X2": (4, Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp,
           Quartz.kCGEventOtherMouseDragged),
}


def ask_for_permission():
    """Shows macOS's 'allow Accessibility' prompt the first time."""
    try:
        return AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
    except Exception:
        return False


def _post(ev):
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def _flags():
    f = 0
    for m in _held_mods:
        f |= _MOD_FLAGS[m]
    return f


def key_event(name, down):
    if name in _MOD_FLAGS:
        (_held_mods.add if down else _held_mods.discard)(name)
    ev = Quartz.CGEventCreateKeyboardEvent(None, KEY_NAMES[name], bool(down))
    Quartz.CGEventSetFlags(ev, _flags())
    _post(ev)


def _cursor():
    return Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))


def mouse_button(name, down):
    num, dtype, utype, _ = _BTN[name]
    (_held_buttons.add if down else _held_buttons.discard)(name)
    ev = Quartz.CGEventCreateMouseEvent(None, dtype if down else utype, _cursor(), num)
    Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventButtonNumber, num)
    Quartz.CGEventSetFlags(ev, _flags())
    _post(ev)


def mouse_move(dx, dy):
    """Relative motion. Games with a captured cursor (GLFW) read the delta
    fields; the position is moved too, clamped to the screen."""
    if not dx and not dy:
        return
    p = _cursor()
    b = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
    x = min(max(p.x + dx, b.origin.x), b.origin.x + b.size.width - 1)
    y = min(max(p.y + dy, b.origin.y), b.origin.y + b.size.height - 1)
    etype, num = Quartz.kCGEventMouseMoved, Quartz.kCGMouseButtonLeft
    for n in ("LEFT", "RIGHT", "MIDDLE", "X1", "X2"):
        if n in _held_buttons:
            num, _, _, etype = _BTN[n]
            break
    ev = Quartz.CGEventCreateMouseEvent(None, etype, (x, y), num)
    Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventDeltaX, int(dx))
    Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventDeltaY, int(dy))
    Quartz.CGEventSetFlags(ev, _flags())
    _post(ev)


def mouse_wheel(clicks):
    """Positive = wheel up."""
    ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 1, int(clicks))
    _post(ev)


# ---------------------------------------------------------------- windows

def _ax(el, attr):
    err, val = AXUIElementCopyAttributeValue(el, attr, None)
    return val if err == 0 else None


def _app_window(pid):
    app = AXUIElementCreateApplication(pid)
    return _ax(app, kAXFocusedWindowAttribute) or _ax(app, kAXMainWindowAttribute) or \
        next(iter(_ax(app, kAXWindowsAttribute) or []), None)


def window_title(pid):
    w = _app_window(pid) if pid else None
    return str(_ax(w, kAXTitleAttribute) or "") if w else ""


def window_pid(pid):
    return pid


_exe_cache = {}


def process_exe(pid):
    if pid in _exe_cache:
        return _exe_cache[pid]
    name = ""
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        if app.processIdentifier() == pid:
            url = app.executableURL()
            name = (url.lastPathComponent() if url else app.localizedName() or "").lower()
            break
    if len(_exe_cache) > 256:
        _exe_cache.clear()
    _exe_cache[pid] = name
    return name


def is_minecraft_window(pid):
    if not pid:
        return False
    return process_exe(pid) in JAVA_EXES and window_title(pid).startswith("Minecraft")


def find_minecraft_windows():
    out = []
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        url = app.executableURL()
        exe = (url.lastPathComponent() if url else "").lower()
        if exe in JAVA_EXES:
            pid = app.processIdentifier()
            if window_title(pid).startswith("Minecraft"):
                out.append(pid)
    return out


def foreground_window():
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return app.processIdentifier() if app else 0


# ---------------------------------------------------------------- cursor

def cursor_captured(pid):
    """GLFW hides the cursor and detaches it from the mouse while playing."""
    try:
        return not Quartz.CGCursorIsVisible()
    except Exception:
        return True


def client_rect_on_screen(pid):
    w = _app_window(pid) if pid else None
    if not w:
        return None
    pos, size = _ax(w, kAXPositionAttribute), _ax(w, kAXSizeAttribute)
    if pos is None or size is None:
        return None
    _, p = AXValueGetValue(pos, kAXValueCGPointType, None)
    _, s = AXValueGetValue(size, kAXValueCGSizeType, None)
    title_bar = 28   # leave the title bar out so clicks land in the game
    return (int(p.x), int(p.y + title_bar), int(p.x + s.width), int(p.y + s.height))


def cursor_pos():
    p = _cursor()
    return int(p.x), int(p.y)


def set_cursor_pos(x, y):
    ev = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, (x, y),
                                        Quartz.kCGMouseButtonLeft)
    _post(ev)


def window_under_cursor_is(pid):
    x, y = cursor_pos()
    info = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID) or []
    for w in info:  # front to back
        if w.get("kCGWindowLayer", 0) != 0:
            continue
        b = w.get("kCGWindowBounds", {})
        if b.get("X", 0) <= x < b.get("X", 0) + b.get("Width", 0) and \
                b.get("Y", 0) <= y < b.get("Y", 0) + b.get("Height", 0):
            return w.get("kCGWindowOwnerPID") == pid
    return False


def high_res_timer(enable=True):
    pass   # macOS sleep is already precise


from ._unix import SingleInstance  # noqa: E402,F401
