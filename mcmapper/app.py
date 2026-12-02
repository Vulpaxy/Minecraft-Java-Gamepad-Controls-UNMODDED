"""Entry point: single instance check, logging, engine thread, window."""

import os
import sys


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    from . import osapi as winapi
    from . import profiles

    os.makedirs(profiles.APP_DIR, exist_ok=True)
    # pythonw / the windowed exe have no console; keep a log instead.
    if sys.stdout is None or getattr(sys, "frozen", False) or "--log" in argv:
        log = open(os.path.join(profiles.APP_DIR, "log.txt"), "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log

    inst = winapi.SingleInstance()
    if inst.already_running:
        inst.signal_show()   # bring the running copy's window up instead
        return 0

    if sys.platform == "win32":
        # Per-monitor DPI awareness: crisp UI, and mouse moves in real pixels.
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
    elif sys.platform == "darwin":
        # Sending keys/mouse needs the Accessibility permission; this shows
        # macOS's prompt the first time.
        winapi.ask_for_permission()

    from .engine import Engine
    from .ui import MapperWindow

    engine = Engine(single_instance=inst)
    engine.start()
    engine.ready.wait(5)
    win = MapperWindow(engine, inst, start_hidden="--background" in argv)
    try:
        win.run()
    finally:
        engine.stop()
        engine.join(1.0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
