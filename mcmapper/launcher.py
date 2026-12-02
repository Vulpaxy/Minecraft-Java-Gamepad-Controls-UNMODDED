"""Find and start the Minecraft launcher (official, or one the user picked)."""

import os
import shutil
import subprocess
import sys

_STORE_PKG = "Microsoft.4297127D64EC6_8wekyb3d8bbwe"   # Microsoft Store / Xbox app launcher


def find_official():
    """Return a command list that starts the official launcher, or None."""
    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                     os.environ.get("LOCALAPPDATA")):
            if base:
                exe = os.path.join(base, "Minecraft Launcher", "MinecraftLauncher.exe")
                if os.path.isfile(exe):
                    return [exe]
        local = os.environ.get("LOCALAPPDATA", "")
        if local and os.path.isdir(os.path.join(local, "Packages", _STORE_PKG)):
            return ["explorer.exe", rf"shell:AppsFolder\{_STORE_PKG}!Minecraft"]
        return None
    if sys.platform == "darwin":
        for app in ("/Applications/Minecraft.app",
                    os.path.expanduser("~/Applications/Minecraft.app")):
            if os.path.isdir(app):
                return ["open", app]
        return None
    exe = shutil.which("minecraft-launcher")
    if exe:
        return [exe]
    if shutil.which("flatpak"):
        try:
            r = subprocess.run(["flatpak", "info", "com.mojang.Minecraft"],
                               capture_output=True, timeout=5)
            if r.returncode == 0:
                return ["flatpak", "run", "com.mojang.Minecraft"]
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def command_for_path(path):
    """A launcher the user picked themselves (an .exe, .app, script, ...)."""
    if sys.platform == "darwin" and path.endswith(".app"):
        return ["open", path]
    return [path]


def start(cmd):
    kw = {"cwd": os.path.dirname(cmd[0]) or None} if os.path.isabs(cmd[0]) else {}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200   # DETACHED_PROCESS | NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, **kw)
