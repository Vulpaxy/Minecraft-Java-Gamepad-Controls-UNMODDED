"""End-to-end test on a real Windows desktop, no controller or Minecraft needed.

1. starts tools/FakeMinecraft.java (a javaw.exe window titled "Minecraft ...")
2. starts the mapper with a file-driven fake controller (MCMAP_FAKE_PAD)
   and a throw-away settings folder
3. checks the mapper window pops up, focuses the fake game, "presses"
   controller buttons and checks the fake game got the right keys/mouse.

It briefly takes over your keyboard focus and mouse cursor (~20 s).
Usage:  python tools/e2e_test.py [path\\to\\javaw.exe]
"""

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
# MCMAP_E2E_FAKE=python uses tools/fake_minecraft.py (a pythonw.exe window)
# instead of the Java one; the mapper is then told to accept pythonw.exe.
PY_FAKE = os.environ.get("MCMAP_E2E_FAKE") == "python"
if PY_FAKE:
    os.environ["MCMAP_EXTRA_PROCESSES"] = "pythonw.exe"
from mcmapper import winapi  # noqa: E402

user32 = winapi.user32
DEFAULT_JAVAW = r"C:\Program Files (x86)\Minecraft Launcher\runtime\java-runtime-epsilon\windows-x64\java-runtime-epsilon\bin\javaw.exe"

failures = []


def check(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond:
        failures.append(what)


def wait_for(fn, timeout=15.0, every=0.1):
    end = time.time() + timeout
    while time.time() < end:
        r = fn()
        if r:
            return r
        time.sleep(every)
    return None


def force_foreground(hwnd):
    # Windows only lets the foreground process hand focus away; a synthetic
    # Alt tap is the usual way to be allowed to call SetForegroundWindow.
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    return wait_for(lambda: user32.GetForegroundWindow() == hwnd, 3)


def find_window(title):
    user32.FindWindowW.restype = wintypes.HWND
    return user32.FindWindowW(None, title)


def main():
    javaw = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_JAVAW
    tmp = tempfile.mkdtemp(prefix="mcmap_e2e_")
    pad = os.path.join(tmp, "pad.json")
    game_log = os.path.join(tmp, "game.log")

    def set_pad(**codes):
        with open(pad + ".tmp", "w") as f:
            json.dump({"codes": {("pad:" + k.replace("_p", "+").replace("_m", "-")): v
                                 for k, v in codes.items()}}, f)
        os.replace(pad + ".tmp", pad)

    def game_lines(since=0):
        try:
            with open(game_log) as f:
                return [l.split(" ", 1)[1].strip() for l in f.readlines()[since:]]
        except FileNotFoundError:
            return []

    def mark():
        return len(game_lines())

    set_pad()
    env = dict(os.environ, APPDATA=tmp, MCMAP_FAKE_PAD=pad)
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    exe = os.environ.get("MCMAP_E2E_EXE")   # test the built .exe instead
    cmd = [exe] if exe else [pyw, os.path.join(ROOT, "MC Controller Mapper.pyw")]
    mapper = subprocess.Popen(cmd + ["--background"], env=env, cwd=ROOT)
    game = None
    try:
        time.sleep(2.0)
        check(not user32.IsWindowVisible(find_window("MC Controller Mapper") or 0),
              "mapper starts hidden with --background")
        check(not winapi.find_minecraft_windows(), "no Minecraft detected before the game starts")

        if PY_FAKE:
            game = subprocess.Popen([pyw, os.path.join(ROOT, "tools", "fake_minecraft.py"), game_log])
        else:
            game = subprocess.Popen([javaw, os.path.join(ROOT, "tools", "FakeMinecraft.java"), game_log])
        hwnds = wait_for(winapi.find_minecraft_windows, 30)
        check(bool(hwnds), "fake Minecraft (javaw.exe, title 'Minecraft ...') is detected")
        if not hwnds:
            return
        mc = hwnds[0]
        wait_for(lambda: "READY" in game_lines(), 10)
        mw = wait_for(lambda: (lambda h: h if h and user32.IsWindowVisible(h) else None)(
            find_window("MC Controller Mapper")), 5)
        check(bool(mw), "mapper window opens when Minecraft starts")
        if mw:  # move it off the fake game so a menu click can't land on it
            user32.SetWindowPos(mw, None, 820, 40, 0, 0, 0x0001 | 0x0004 | 0x0010)

        # ---------------- not focused: nothing should be sent
        if mw:
            force_foreground(mw)
        m = mark()
        set_pad(a=1)
        time.sleep(0.3)
        set_pad()
        time.sleep(0.2)
        check(not [l for l in game_lines(m) if not l.startswith(("MOVE", "KEY_DOWN Alt", "KEY_UP Alt"))],
              "nothing is sent while Minecraft is NOT focused")

        check(bool(force_foreground(mc)), "fake Minecraft focused")
        time.sleep(0.3)

        # ---------------- menu layer (cursor visible & free, like in an inventory)
        m = mark()
        set_pad(a=1); time.sleep(0.15); set_pad(); time.sleep(0.2)
        got = game_lines(m)
        check("MOUSE_DOWN 1" in got and "MOUSE_UP 1" in got, f"menu: A -> left click   {got}")

        m = mark()
        set_pad(rightshoulder=1); time.sleep(0.15); set_pad(); time.sleep(0.2)
        got = game_lines(m)
        check("WHEEL 1" in got, f"menu: RB -> wheel down   {got}")

        rect = wintypes.RECT()
        user32.GetWindowRect(mc, ctypes.byref(rect))
        user32.SetCursorPos(rect.left + 300, rect.top + 250)
        time.sleep(0.1)
        pt0 = wintypes.POINT(); user32.GetCursorPos(ctypes.byref(pt0))
        set_pad(rightx_p=1.0); time.sleep(0.25); set_pad(); time.sleep(0.1)
        ptr = wintypes.POINT(); user32.GetCursorPos(ctypes.byref(ptr))
        check(abs(ptr.x - pt0.x) < 10, f"menu: right stick does NOT move the cursor ({ptr.x - pt0.x}px)")
        pt0 = ptr
        set_pad(leftx_p=1.0); time.sleep(0.25); set_pad(); time.sleep(0.1)
        pt1 = wintypes.POINT(); user32.GetCursorPos(ctypes.byref(pt1))
        check(pt1.x - pt0.x > 60 and abs(pt1.y - pt0.y) < 10,
              f"menu: left stick moves the cursor right ({pt1.x - pt0.x}px)")

        # ---------------- game layer: confine the cursor like Minecraft does
        user32.GetWindowRect(mc, ctypes.byref(rect))
        clip = wintypes.RECT(rect.left + 50, rect.top + 80, rect.right - 50, rect.bottom - 50)
        user32.ClipCursor(ctypes.byref(clip))
        time.sleep(0.2)
        check(winapi.cursor_captured(mc), "cursor-captured (in-game) detection")

        m = mark()
        set_pad(a=1, lefty_m=1.0); time.sleep(0.2)
        mid = list(game_lines(m))
        set_pad(); time.sleep(0.2)
        got = game_lines(m)
        check("KEY_DOWN Space" in mid and "KEY_DOWN W" in mid, f"game: A -> Space, stick up -> W   {mid}")
        check("KEY_UP Space" in got and "KEY_UP W" in got, "game: keys released when let go")

        m = mark()
        set_pad(righttrigger_p=1.0, b=1); time.sleep(0.2); set_pad(); time.sleep(0.2)
        got = game_lines(m)
        check("MOUSE_DOWN 1" in got and "MOUSE_UP 1" in got and "KEY_DOWN Shift(L)" in got,
              f"game: RT -> attack (left mouse), B -> left Shift   {got}")

        m = mark()
        set_pad(leftshoulder=1, start=0); time.sleep(0.1); set_pad(); time.sleep(0.1)
        set_pad(y=1); time.sleep(0.1); set_pad(); time.sleep(0.2)
        got = game_lines(m)
        check("WHEEL -1" in got and "KEY_DOWN E" in got, f"game: LB -> wheel up, Y -> E   {got}")

        # held key + focus loss -> released
        m = mark()
        set_pad(lefty_m=1.0); time.sleep(0.2)
        force_foreground(mw)
        time.sleep(0.3)
        got = game_lines(m)
        # The key-up goes to whichever window is focused now (Minecraft itself
        # drops held keys on focus loss); what matters is W isn't stuck down.
        w_down = user32.GetAsyncKeyState(0x57) & 0x8000
        check("KEY_DOWN W" in got and not w_down, "held W is released when Minecraft loses focus")
        set_pad()
        user32.ClipCursor(None)

        # ---------------- close the game
        game.terminate(); game.wait(5); game = None
        check(bool(wait_for(lambda: not winapi.find_minecraft_windows(), 5)), "game closing is noticed")
    finally:
        user32.ClipCursor(None)
        if game:
            game.terminate()
        mapper.terminate()
        if exe:  # a one-file exe runs as two processes; stop the child too
            subprocess.run(["taskkill", "/IM", os.path.basename(exe), "/F"], capture_output=True)
        log = os.path.join(tmp, "MCControllerMapper", "log.txt")
        if os.path.exists(log):
            txt = open(log, encoding="utf-8", errors="replace").read().strip()
            if txt:
                print("--- mapper log ---\n" + txt)
        if failures:
            print("--- fake game log (last 20) ---")
            for line in game_lines()[-20:]:
                print("   ", line)
    print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
