"""'Start when you log in', per operating system (no admin rights needed):
Windows: HKCU Run registry key; macOS: a LaunchAgent; Linux: an XDG autostart entry."""

import os
import sys

NAME = "MCControllerMapper"


def _argv():
    """How to start this copy of the app, hidden."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        if sys.platform == "darwin" and ".app/Contents/MacOS/" in exe:
            return ["/usr/bin/open", "-a", exe.split("/Contents/MacOS/")[0], "--args", "--background"]
        return [exe, "--background"]
    py = sys.executable
    if sys.platform == "win32":
        pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
        py = pyw if os.path.exists(pyw) else py
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "MC Controller Mapper.pyw"))
    return [py, script, "--background"]


if sys.platform == "win32":
    import winreg

    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def is_enabled():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.QueryValueEx(k, NAME)
                return True
        except OSError:
            return False

    def set_enabled(on):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ,
                                  " ".join(f'"{a}"' if " " in a or a.endswith(".exe") else a
                                           for a in _argv()))
            else:
                try:
                    winreg.DeleteValue(k, NAME)
                except FileNotFoundError:
                    pass

elif sys.platform == "darwin":
    import plistlib

    PLIST = os.path.expanduser(f"~/Library/LaunchAgents/com.vulpaxy.{NAME}.plist")

    def is_enabled():
        return os.path.exists(PLIST)

    def set_enabled(on):
        if on:
            os.makedirs(os.path.dirname(PLIST), exist_ok=True)
            with open(PLIST, "wb") as f:
                plistlib.dump({"Label": f"com.vulpaxy.{NAME}", "ProgramArguments": _argv(),
                               "RunAtLoad": True}, f)
        elif os.path.exists(PLIST):
            os.remove(PLIST)

else:
    import shlex

    DESKTOP = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
                           "autostart", f"{NAME}.desktop")

    def is_enabled():
        return os.path.exists(DESKTOP)

    def set_enabled(on):
        if on:
            os.makedirs(os.path.dirname(DESKTOP), exist_ok=True)
            with open(DESKTOP, "w") as f:
                f.write("[Desktop Entry]\nType=Application\nName=MC Controller Mapper\n"
                        f"Exec={' '.join(shlex.quote(a) for a in _argv())}\n"
                        "X-GNOME-Autostart-enabled=true\n")
        elif os.path.exists(DESKTOP):
            os.remove(DESKTOP)
