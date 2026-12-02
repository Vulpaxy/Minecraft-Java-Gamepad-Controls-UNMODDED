"""End-to-end test for Linux/X11 (used in CI under Xvfb + openbox).

Starts tools/fake_minecraft.py (a window titled "Minecraft ..."), starts the
mapper with a file-driven fake controller, and checks the right keys and
clicks reach the fake game, both in "menu" mode and in "playing" mode (the
fake game grabs the mouse like Minecraft does).

  xvfb-run -a sh -c 'openbox & sleep 1; python tools/e2e_x11.py'
  MCMAP_E2E_EXE=dist/MC-Controller-Mapper  -> test a built binary instead
"""

import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
# the fake game is a python process; let the mapper accept it as "Minecraft"
os.environ["MCMAP_EXTRA_PROCESSES"] = os.path.basename(os.path.realpath(sys.executable))

from Xlib import X, display                    # noqa: E402
from Xlib.protocol import event as xevent      # noqa: E402

from mcmapper import x11api as api             # noqa: E402

failures = []


def check(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what, flush=True)
    if not cond:
        failures.append(what)


def wait_for(fn, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        r = fn()
        if r:
            return r
        time.sleep(0.1)
    return None


def activate(wid):
    """Ask the window manager to focus a window (EWMH)."""
    d = display.Display()
    root = d.screen().root
    ev = xevent.ClientMessage(window=d.create_resource_object("window", wid),
                              client_type=d.intern_atom("_NET_ACTIVE_WINDOW"),
                              data=(32, [2, X.CurrentTime, 0, 0, 0]))
    root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
    d.sync()
    d.close()
    return wait_for(lambda: api.foreground_window() == wid, 3)


def find_by_title(prefix):
    root = api._d().screen().root
    p = root.get_full_property(api._atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
    for w in (p.value if p else []):
        if api.window_title(w).startswith(prefix):
            return w
    return None


def main():
    tmp = tempfile.mkdtemp(prefix="mcmap_e2e_")
    pad, game_log, grab = (os.path.join(tmp, n) for n in ("pad.json", "game.log", "grab"))

    def set_pad(**codes):
        with open(pad + ".tmp", "w") as f:
            json.dump({"codes": {("pad:" + k.replace("_p", "+").replace("_m", "-")): v
                                 for k, v in codes.items()}}, f)
        os.replace(pad + ".tmp", pad)

    def lines(since=0):
        try:
            with open(game_log) as f:
                return [l.split(" ", 1)[1].strip() for l in f.readlines()[since:]
                        if " MOVE " not in l]
        except FileNotFoundError:
            return []

    set_pad()
    env = dict(os.environ, MCMAP_HOME=os.path.join(tmp, "home"), MCMAP_FAKE_PAD=pad)
    exe = os.environ.get("MCMAP_E2E_EXE")
    cmd = [exe] if exe else [sys.executable, os.path.join(ROOT, "MC Controller Mapper.pyw")]
    mapper = subprocess.Popen(cmd + ["--background", "--log"], env=env, cwd=ROOT)
    game = None
    try:
        time.sleep(3)
        check(mapper.poll() is None, "mapper is running")
        check(not api.find_minecraft_windows(), "no Minecraft before the game starts")
        game = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "fake_minecraft.py"),
                                 game_log, grab])
        mcs = wait_for(api.find_minecraft_windows, 20)
        check(bool(mcs), "fake Minecraft window detected")
        if not mcs:
            return
        mc = mcs[0]
        mw = wait_for(lambda: find_by_title("MC Controller Mapper"), 8)
        check(bool(mw), "mapper window opens when Minecraft starts")

        if mw:
            activate(mw)
            m = len(lines())
            set_pad(a=1); time.sleep(0.3); set_pad(); time.sleep(0.3)
            check(not [l for l in lines(m) if l.startswith(("KEY", "MOUSE"))],
                  "nothing sent while Minecraft is not focused")

        check(bool(activate(mc)), "fake Minecraft focused")
        time.sleep(0.5)

        # menu mode: cursor free
        m = len(lines())
        set_pad(a=1); time.sleep(0.2); set_pad(); time.sleep(0.3)
        got = lines(m)
        check("MOUSE_DOWN 1" in got and "MOUSE_UP 1" in got, f"menu: A -> click   {got}")
        m = len(lines())
        set_pad(rightshoulder=1); time.sleep(0.2); set_pad(); time.sleep(0.3)
        got = lines(m)
        check("WHEEL 1" in got, f"menu: RB -> wheel down   {got}")
        x0, y0 = api.cursor_pos()
        set_pad(leftx_p=1.0); time.sleep(0.3); set_pad(); time.sleep(0.2)
        x1, y1 = api.cursor_pos()
        check(x1 - x0 > 40, f"menu: left stick moves the cursor ({x1 - x0}px)")

        # playing: the game grabs the mouse
        open(grab, "w").close()
        wait_for(lambda: "GRAB on" in lines(), 3)
        time.sleep(0.4)
        check(api.cursor_captured(mc), "mouse grab detected as 'playing'")
        m = len(lines())
        set_pad(a=1, lefty_m=1.0); time.sleep(0.3)
        mid = lines(m)
        set_pad(); time.sleep(0.3)
        got = lines(m)
        check("KEY_DOWN Space" in mid and "KEY_DOWN W" in mid, f"game: A -> Space, stick -> W   {mid}")
        check("KEY_UP Space" in got and "KEY_UP W" in got, "game: keys released")
        m = len(lines())
        set_pad(b=1, righttrigger_p=1.0); time.sleep(0.3); set_pad(); time.sleep(0.3)
        got = lines(m)
        check("KEY_DOWN Shift(L)" in got and "MOUSE_DOWN 1" in got,
              f"game: B -> Shift, RT -> attack   {got}")
        m = len(lines())
        set_pad(y=1); time.sleep(0.2); set_pad(); time.sleep(0.3)
        check("KEY_DOWN E" in lines(m), "game: Y -> E")
        os.remove(grab)
        time.sleep(0.3)

        game.terminate(); game.wait(5); game = None
        check(bool(wait_for(lambda: not api.find_minecraft_windows(), 5)), "game closing noticed")
        check(mapper.poll() is None, "mapper still running at the end")
    finally:
        if game:
            game.terminate()
        mapper.terminate()
        try:
            mapper.wait(5)
        except Exception:
            mapper.kill()
        log = os.path.join(tmp, "home", "log.txt")
        if os.path.exists(log):
            print("--- mapper log ---\n" + open(log, errors="replace").read()[-3000:])
        if failures:
            print("--- fake game log ---\n" + "\n".join(lines()[-25:]))
    print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
