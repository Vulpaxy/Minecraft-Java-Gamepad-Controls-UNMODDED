"""Python/tkinter twin of FakeMinecraft.java, for machines without a Java
compiler. Its process is python(w).exe, so run the mapper with
MCMAP_EXTRA_PROCESSES=pythonw.exe;python.exe for it to be detected.
Logs in the same format:  python tools/fake_minecraft.py logfile"""

import sys
import time
import tkinter as tk

log = open(sys.argv[1], "w", buffering=1) if len(sys.argv) > 1 else None
held = set()
NAMES = {"space": "Space", "shift_l": "Shift(L)", "shift_r": "Shift(R)",
         "control_l": "Ctrl(L)", "control_r": "Ctrl(R)", "escape": "Escape",
         "tab": "Tab", "alt_l": "Alt(L)"}


def ev(s):
    if log:
        log.write(f"{int(time.time() * 1000)} {s}\n")
    lst.insert(0, s)


def key_name(e):
    k = e.keysym.lower()
    return NAMES.get(k, e.keysym.upper() if len(e.keysym) == 1 else e.keysym)


def down(e):
    k = key_name(e)
    if k not in held:
        held.add(k)
        ev("KEY_DOWN " + k)


def up(e):
    k = key_name(e)
    held.discard(k)
    ev("KEY_UP " + k)


root = tk.Tk()
root.title("Minecraft 1.21.4 (controller test)")
root.geometry("700x500+80+80")
lst = tk.Listbox(root, font=("Consolas", 11))
lst.pack(fill="both", expand=True)
root.bind("<KeyPress>", down)
root.bind("<KeyRelease>", up)
lst.bind("<ButtonPress>", lambda e: ev(f"MOUSE_DOWN {e.num}"))
lst.bind("<ButtonRelease>", lambda e: ev(f"MOUSE_UP {e.num}"))
lst.bind("<MouseWheel>", lambda e: ev(f"WHEEL {-1 if e.delta > 0 else 1}"))
lst.bind("<Motion>", lambda e: log and log.write(f"{int(time.time()*1000)} MOVE {e.x_root} {e.y_root}\n"))
ev("READY")
root.mainloop()
