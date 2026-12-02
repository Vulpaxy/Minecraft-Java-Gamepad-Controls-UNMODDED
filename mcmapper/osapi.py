"""Picks the input / window backend for this operating system.

Every backend module exposes the same names:
  KEY_NAMES, JAVA_EXES
  key_event(name, down), mouse_button(name, down), mouse_move(dx, dy),
  mouse_wheel(clicks)
  find_minecraft_windows(), is_minecraft_window(h), foreground_window(),
  window_title(h), window_pid(h), process_exe(pid)
  cursor_captured(h), client_rect_on_screen(h), cursor_pos(),
  set_cursor_pos(x, y), window_under_cursor_is(h)
  high_res_timer(on), SingleInstance
A window handle `h` is whatever the backend uses (HWND on Windows, pid on
macOS, X window id on Linux)."""

import sys

if sys.platform == "win32":
    from .winapi import *          # noqa: F401,F403
    from .winapi import VK as KEY_NAMES   # noqa: F401
elif sys.platform == "darwin":
    from .macapi import *          # noqa: F401,F403
else:
    from .x11api import *          # noqa: F401,F403
