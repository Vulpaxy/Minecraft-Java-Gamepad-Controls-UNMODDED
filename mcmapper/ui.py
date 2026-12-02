"""The mapper window (tkinter) and the tray icon."""

import copy
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import launcher
from . import profiles as P
from . import startup
from . import theme as T

APP_TITLE = "MC Controller Mapper"

# ---------------------------------------------------------------- code labels

_XBOX = {"a": "A", "b": "B", "x": "X", "y": "Y", "back": "View / Back",
         "start": "Menu / Start", "guide": "Guide", "leftstick": "LS click",
         "rightstick": "RS click", "leftshoulder": "LB", "rightshoulder": "RB",
         "dpup": "D-pad Up", "dpdown": "D-pad Down", "dpleft": "D-pad Left",
         "dpright": "D-pad Right", "lefttrigger+": "LT", "righttrigger+": "RT"}
_PS = {"a": "Cross", "b": "Circle", "x": "Square", "y": "Triangle",
       "back": "Create / Share", "start": "Options", "guide": "PS button",
       "leftstick": "L3", "rightstick": "R3", "leftshoulder": "L1",
       "rightshoulder": "R1", "lefttrigger+": "L2", "righttrigger+": "R2"}
_STICK = {"leftx-": "Left stick ←", "leftx+": "Left stick →",
          "lefty-": "Left stick ↑", "lefty+": "Left stick ↓",
          "rightx-": "Right stick ←", "rightx+": "Right stick →",
          "righty-": "Right stick ↑", "righty+": "Right stick ↓"}


def code_label(code, ps_style=False):
    kind, _, name = code.partition(":")
    if kind == "pad":
        if ps_style and name in _PS:
            return _PS[name]
        return _XBOX.get(name) or _STICK.get(name) or name
    if kind == "joy":
        t, rest = name[0], name[1:]
        if t == "b":
            return f"Button {int(rest) + 1}"
        if t == "a":
            n, d = rest[:-1], rest[-1]
            return f"Axis {n} " + {"+": "+", "-": "−", "~": "(trigger)"}[d]
        if t == "h":
            for d in ("up", "down", "left", "right"):
                if rest.endswith(d):
                    return f"Hat {rest[:-len(d)]} {d.title()}"
    return code


def codes_label(codes, ps_style, connected_kinds):
    """Show the codes that apply to what's plugged in (pad vs raw joystick);
    if nothing relevant is plugged in show the pad ones."""
    if not codes:
        return "— not bound —"
    kinds = connected_kinds or {"pad"}
    shown = [c for c in codes if c.split(":")[0] in kinds] or \
            [c for c in codes if c.startswith("pad:")] or codes
    return " / ".join(code_label(c, ps_style) for c in shown)


# ======================================================================= window

class MapperWindow:
    def __init__(self, engine, single_instance, start_hidden):
        self.engine = engine
        self.ui_queue = queue.Queue()   # work posted from other threads (tray)
        self.app = P.load_app_settings()
        self.app.setdefault("open_on_minecraft", True)
        self.app.setdefault("hide_tip_shown", False)

        P.ensure_default_profile()
        name = self.app.get("profile") or "Default"
        self.profile = P.load_profile(name) or P.load_profile(P.list_profiles()[0]) \
            or P.default_profile()
        self.engine.set_profile(copy.deepcopy(self.profile))

        self.binding = None            # action id waiting for a controller press
        self.bind_timeout = None
        self.save_after = None
        self.ps_style = False
        self.kinds = set()
        self.rows = {}                 # aid -> dict of widgets
        self.ind_state = {}
        self.enabled_flag = True

        self.root = tk.Tk()
        self.root.title(APP_TITLE)
        k = self.root.winfo_fpixels("1i") / 96.0   # display scaling (125%, 150%...)
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"{int(900 * k)}x{min(int(880 * k), sh - int(90 * k))}+{int(60 * k)}+{int(20 * k)}")
        self.root.minsize(int(760 * k), int(520 * k))
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        try:
            ico = os.path.join(_resource_dir(), "icon.ico")
            if sys.platform == "win32" and os.path.exists(ico):
                self.root.iconbitmap(ico)
            else:
                from PIL import ImageTk
                self._icon_img = ImageTk.PhotoImage(make_icon_image(64))
                self.root.iconphoto(True, self._icon_img)
        except Exception:
            pass
        if sys.platform == "darwin":
            # Clicking the Dock icon brings the hidden window back.
            self.root.createcommand("::tk::mac::ReopenApplication", self.show)
            self.root.createcommand("::tk::mac::Quit", self.quit)
        self._style()
        self._build()
        self._refresh_all_rows()
        if start_hidden:
            self.root.withdraw()

        self.tray = Tray(self)
        self.tray.start()
        self.root.after(50, self._tick)

    # ------------------------------------------------------------ building
    def _style(self):
        T.apply(self.root)

    def _banner(self, r):
        """Dirt-and-grass header with a blocky title."""
        self._title_img = T.pixel_text("CONTROLLER MAPPER", scale=3)
        self._sub_img = T.pixel_text("for Java Edition - no mods needed", scale=2,
                                     color=T.GRAY, shadow="#2a2a2a", base_px=8)
        h = self._title_img.height() + self._sub_img.height() + 26
        c = tk.Canvas(r, height=h, highlightthickness=0, borderwidth=0, background=T.BG)
        c.pack(fill="x")
        self._dirt_img = None

        def redraw(e=None):
            w = max(200, c.winfo_width())
            self._dirt_img = T.dirt_banner(w, h)
            c.delete("all")
            c.create_image(0, 0, image=self._dirt_img, anchor="nw")
            c.create_image(w // 2, 10, image=self._title_img, anchor="n")
            c.create_image(w // 2, 14 + self._title_img.height(), image=self._sub_img, anchor="n")
            c.create_line(0, h - 1, w, h - 1, fill="#000000", width=2)
        c.bind("<Configure>", redraw)

    def _build(self):
        r = self.root
        self._banner(r)
        top = ttk.Frame(r, padding=(10, 8, 10, 4), style="Dark.TFrame")
        top.pack(fill="x")
        self.lbl_mc = ttk.Label(top, text="Minecraft: …", style="Big.TLabel")
        self.lbl_mc.grid(row=0, column=0, sticky="w")
        self.var_enabled = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Translate controller → keyboard/mouse",
                        variable=self.var_enabled, style="Dark.TCheckbutton",
                        command=self._toggle_enabled).grid(row=0, column=1, sticky="e")
        lf = ttk.Frame(top, style="Dark.TFrame")
        lf.grid(row=1, column=1, rowspan=2, sticky="e", pady=(4, 0))
        ttk.Button(lf, text="Open Minecraft Launcher",
                   command=self._open_launcher).pack(side="left")
        ttk.Button(lf, text="…", width=2,
                   command=lambda: self._open_launcher(pick=True)).pack(side="left", padx=(2, 0))
        self.lbl_pads = ttk.Label(top, text="Controllers: …", style="Status.TLabel")
        self.lbl_pads.grid(row=1, column=0, columnspan=2, sticky="w")
        self.lbl_state = ttk.Label(top, text="", style="DarkHint.TLabel")
        self.lbl_state.grid(row=2, column=0, columnspan=2, sticky="w")
        top.columnconfigure(0, weight=1)

        prof = ttk.Frame(r, padding=(10, 4), style="Dark.TFrame")
        prof.pack(fill="x")
        ttk.Label(prof, text="Profile:", style="Dark.TLabel").pack(side="left")
        self.var_profile = tk.StringVar(value=self.profile["name"])
        self.cmb_profile = ttk.Combobox(prof, textvariable=self.var_profile,
                                        state="readonly", width=24)
        self.cmb_profile.pack(side="left", padx=6)
        self.cmb_profile.bind("<<ComboboxSelected>>", lambda e: self._switch_profile())
        for text, cmd in (("Save as new…", self._save_as), ("Rename…", self._rename),
                          ("Delete", self._delete), ("Reset to defaults", self._reset),
                          ("Open folder", self._open_folder)):
            ttk.Button(prof, text=text, command=cmd).pack(side="left", padx=2)
        self.lbl_saved = ttk.Label(prof, text="", style="DarkHint.TLabel")
        self.lbl_saved.pack(side="right")
        self._fill_profile_list()

        nb = ttk.Notebook(r)
        nb.pack(fill="both", expand=True, padx=10, pady=(4, 4))
        self.nb = nb

        game_ids = [a for a in P.ACTION_IDS if P.ACTION_INFO[a]["layer"] != "menu"
                    and a not in P.STICK_ACTIONS]
        menu_ids = [a for a in P.ACTION_IDS if P.ACTION_INFO[a]["layer"] == "menu"
                    and a not in P.STICK_ACTIONS]

        f = self._scroll_tab(nb, "Gameplay")
        self._header(f, "These work while you're playing (mouse captured). "
                        "Click Bind, then press a button / move a stick or trigger on the controller.")
        self._rows(f, game_ids)

        f = self._scroll_tab(nb, "Menus & inventory")
        self._header(f, "These work while a menu, inventory or chat is open (cursor visible). "
                        "The left stick moves the mouse cursor (cursor rows at the bottom). "
                        "Actions marked 'both' on the Gameplay tab (inventory, hotbar, pause) work here too.")
        self._rows(f, menu_ids)
        self._rows(f, list(P.CURSOR_ACTIONS), start_row=2 + len(menu_ids), camera=True)

        self._camera_tab(nb)
        self._app_tab(nb)

        bottom = ttk.Frame(r, padding=(10, 0, 10, 8), style="Dark.TFrame")
        bottom.pack(fill="x")
        self.lbl_msg = ttk.Label(bottom, text="", style="DarkHint.TLabel", foreground=T.YELLOW)
        self.lbl_msg.pack(side="left")
        ttk.Button(bottom, text="Quit mapper", command=self.quit).pack(side="right")
        ttk.Button(bottom, text="Hide (keep running)", command=self.hide).pack(side="right", padx=6)

        r.bind_all("<Escape>", lambda e: self._cancel_bind())

    def _scroll_tab(self, nb, title):
        outer = ttk.Frame(nb)
        nb.add(outer, text=title)
        canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0, background=T.PANEL)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, padding=8)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        def wheel(e):
            canvas.yview_scroll(int(-e.delta / 120), "units")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        return inner

    def _header(self, f, text, sends=True):
        ttk.Label(f, text=text, wraplength=760, style="Hint.TLabel").grid(
            row=0, column=0, columnspan=6, sticky="w", pady=(0, 8))
        for c, t in enumerate(("Action", "Controller input", "", "", "", "Sends" if sends else "")):
            ttk.Label(f, text=t, style="Head.TLabel").grid(row=1, column=c, sticky="w", padx=3)
        f.columnconfigure(1, weight=1)

    def _rows(self, f, ids, start_row=2, camera=False):
        for i, aid in enumerate(ids):
            row = start_row + i
            info = P.ACTION_INFO[aid]
            text = info["label"] + ("  (both)" if info["layer"] == "both" and not camera else "")
            ttk.Label(f, text=text).grid(row=row, column=0, sticky="w", padx=3, pady=2)
            lbl = ttk.Label(f, text="", style="Binding.TLabel", width=30)
            lbl.grid(row=row, column=1, sticky="we", padx=3)
            ind = tk.Canvas(f, width=14, height=14, highlightthickness=0, background=T.PANEL)
            dot = ind.create_rectangle(2, 2, 12, 12, fill="#555555", outline="#000000")
            ind.grid(row=row, column=2, padx=2)
            bbind = ttk.Button(f, text="Bind", width=6, command=lambda a=aid: self._start_bind(a))
            bbind.grid(row=row, column=3, padx=2)
            ttk.Button(f, text="Clear", width=6, command=lambda a=aid: self._clear(a)).grid(
                row=row, column=4, padx=2)
            w = {"label": lbl, "ind": ind, "dot": dot, "bind": bbind}
            if not camera:
                var = tk.StringVar()
                cb = ttk.Combobox(f, textvariable=var, values=P.OUTPUT_CHOICES, width=20)
                cb.grid(row=row, column=5, sticky="w", padx=3)
                cb.bind("<<ComboboxSelected>>", lambda e, a=aid: self._output_changed(a))
                cb.bind("<Return>", lambda e, a=aid: self._output_changed(a))
                cb.bind("<FocusOut>", lambda e, a=aid: self._output_changed(a))
                w["out"], w["outvar"] = cb, var
            self.rows[aid] = w

    def _camera_tab(self, nb):
        f = self._scroll_tab(nb, "Camera & sticks")
        self._header(f, "The right stick turns the camera while playing. "
                        "(In menus the left stick moves the cursor - see the Menus tab.)", sends=False)
        self._rows(f, list(P.CAMERA_ACTIONS), camera=True)

        s = ttk.LabelFrame(f, text="Tuning", padding=8)
        s.grid(row=10, column=0, columnspan=6, sticky="we", pady=(12, 4))
        s.columnconfigure(1, weight=1)
        self.sliders = {}
        specs = [
            ("look_sensitivity", "Camera speed", 100, 3000, "{:.0f}"),
            ("cursor_speed", "Menu cursor speed", 100, 2500, "{:.0f}"),
            ("stick_deadzone", "Look / cursor stick deadzone", 0.0, 0.6, "{:.2f}"),
            ("response_curve", "Aim curve (1 = linear)", 1.0, 3.5, "{:.2f}"),
            ("move_threshold", "Walk stick threshold", 0.1, 0.9, "{:.2f}"),
            ("press_threshold", "Trigger press point", 0.1, 0.9, "{:.2f}"),
        ]
        for i, (key, label, lo, hi, fmt) in enumerate(specs):
            ttk.Label(s, text=label).grid(row=i, column=0, sticky="w", padx=(0, 8))
            var = tk.DoubleVar(value=self.profile["settings"][key])
            val = ttk.Label(s, width=6)
            sc = ttk.Scale(s, from_=lo, to=hi, variable=var,
                           command=lambda v, k=key, var=var, val=val, fmt=fmt:
                           self._slider(k, var, val, fmt))
            sc.grid(row=i, column=1, sticky="we", pady=3)
            val.grid(row=i, column=2, padx=6)
            val.configure(text=fmt.format(var.get()))
            self.sliders[key] = (var, val, fmt)
        self.var_invert = tk.BooleanVar(value=self.profile["settings"]["invert_y"])
        ttk.Checkbutton(s, text="Invert camera up/down", variable=self.var_invert,
                        command=lambda: self._setting("invert_y", self.var_invert.get())).grid(
            row=len(specs), column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.var_menu = tk.BooleanVar(value=self.profile["settings"]["menu_mode"])
        ttk.Checkbutton(s, text="Switch to menu controls when Minecraft shows the mouse cursor",
                        variable=self.var_menu,
                        command=lambda: self._setting("menu_mode", self.var_menu.get())).grid(
            row=len(specs) + 1, column=0, columnspan=3, sticky="w")

        v = ttk.LabelFrame(f, text="Live sticks (dashed box = deadzone / threshold)", padding=8)
        v.grid(row=11, column=0, columnspan=6, sticky="we", pady=4)
        self.viz = tk.Canvas(v, width=330, height=150, highlightthickness=0, background=T.SLOT)
        self.viz.pack(anchor="w")

    def _app_tab(self, nb):
        f = ttk.Frame(nb, padding=12)
        nb.add(f, text="App")
        self.var_open = tk.BooleanVar(value=self.app["open_on_minecraft"])
        ttk.Checkbutton(f, text="Open this window when Minecraft starts", variable=self.var_open,
                        command=self._app_changed).pack(anchor="w", pady=2)
        self.var_startup = tk.BooleanVar(value=startup.is_enabled())
        ttk.Checkbutton(f, text="Start when you log in (runs hidden until Minecraft starts)",
                        variable=self.var_startup, command=self._startup_changed).pack(anchor="w", pady=2)
        ttk.Label(f, style="Hint.TLabel", wraplength=760, justify="left", text=(
            "\nHow it works\n"
            "• The mapper keeps running in the background: tray icon on Windows/Linux, Dock icon on Mac.\n"
            "• It notices Minecraft Java Edition (any launcher) by its window, and pops this window up.\n"
            "• Controller input is turned into keys/mouse ONLY while the Minecraft window is focused. "
            "Click into Minecraft (or Alt+Tab to it) to play.\n"
            "• Changes are saved automatically to the selected profile.\n"
            "• If you changed Minecraft's own key bindings, change the matching 'Sends' boxes here.\n"
            "• In Minecraft, Options → Controls → Mouse Settings → Raw Input ON is fine.\n"
            f"\nProfiles are stored in: {P.PROFILE_DIR}")).pack(anchor="w")

    # ------------------------------------------------------------ profile ops
    def _fill_profile_list(self):
        self.cmb_profile["values"] = P.list_profiles()
        self.var_profile.set(self.profile["name"])

    def _apply_profile(self, prof, save=True):
        self.profile = P.normalise(prof)
        self.engine.set_profile(copy.deepcopy(self.profile))
        self.app["profile"] = self.profile["name"]
        P.save_app_settings(self.app)
        if save:
            P.save_profile(self.profile)
        self._fill_profile_list()
        for key, (var, val, fmt) in self.sliders.items():
            var.set(self.profile["settings"][key])
            val.configure(text=fmt.format(var.get()))
        self.var_invert.set(self.profile["settings"]["invert_y"])
        self.var_menu.set(self.profile["settings"]["menu_mode"])
        self._refresh_all_rows()

    def _switch_profile(self):
        p = P.load_profile(self.var_profile.get())
        if p:
            self._apply_profile(p, save=False)
            self._msg(f"Loaded profile '{p['name']}'.")

    def _ask_name(self, title, initial=""):
        name = simpledialog.askstring(title, "Profile name:", initialvalue=initial, parent=self.root)
        if not name or not name.strip():
            return None
        name = name.strip()
        if os.path.exists(P.profile_path(name)) and \
                not messagebox.askyesno(APP_TITLE, f"'{name}' already exists. Overwrite it?",
                                        parent=self.root):
            return None
        return name

    def _save_as(self):
        name = self._ask_name("Save profile as", self.profile["name"] + " copy")
        if name:
            p = copy.deepcopy(self.profile)
            p["name"] = name
            self._apply_profile(p)
            self._msg(f"Saved as '{name}'.")

    def _rename(self):
        old = self.profile["name"]
        name = self._ask_name("Rename profile", old)
        if name and name != old:
            p = copy.deepcopy(self.profile)
            p["name"] = name
            P.delete_profile(old)
            self._apply_profile(p)

    def _delete(self):
        names = P.list_profiles()
        if len(names) <= 1:
            messagebox.showinfo(APP_TITLE, "You can't delete the only profile.", parent=self.root)
            return
        name = self.profile["name"]
        if messagebox.askyesno(APP_TITLE, f"Delete profile '{name}'?", parent=self.root):
            P.delete_profile(name)
            rest = [n for n in P.list_profiles() if n != name]
            self._apply_profile(P.load_profile(rest[0]), save=False)

    def _reset(self):
        if messagebox.askyesno(APP_TITLE, f"Reset '{self.profile['name']}' to the default bindings?",
                               parent=self.root):
            p = P.default_profile()
            p["name"] = self.profile["name"]
            self._apply_profile(p)
            self._msg("Reset to defaults.")

    def _open_folder(self):
        os.makedirs(P.PROFILE_DIR, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(P.PROFILE_DIR)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", P.PROFILE_DIR])

    def _open_launcher(self, pick=False):
        """Start the Minecraft launcher. "…" (or no launcher found) lets you
        pick one yourself, e.g. Prism or CurseForge; the choice is remembered."""
        path = self.app.get("launcher_path")
        cmd = None
        if not pick:
            cmd = launcher.command_for_path(path) if path and os.path.exists(path) else None
            cmd = cmd or launcher.find_official()
        if not cmd:
            if not pick and not messagebox.askyesno(
                    APP_TITLE, "Couldn't find the Minecraft Launcher.\n\n"
                    "Do you want to pick the launcher you use (official, Prism, "
                    "CurseForge, ...) yourself?", parent=self.root):
                return
            if sys.platform == "win32":
                types = [("Programs", "*.exe *.lnk *.bat"), ("All files", "*.*")]
            else:
                types = [("All files", "*")]
            path = filedialog.askopenfilename(parent=self.root, title="Pick your Minecraft launcher",
                                              filetypes=types)
            if not path:
                return
            self.app["launcher_path"] = os.path.normpath(path)
            P.save_app_settings(self.app)
            cmd = launcher.command_for_path(self.app["launcher_path"])
        try:
            if sys.platform == "win32" and cmd[0].lower().endswith((".lnk", ".bat")):
                os.startfile(cmd[0])
            else:
                launcher.start(cmd)
            self._msg("Starting the Minecraft launcher…")
        except OSError as e:
            messagebox.showerror(APP_TITLE, f"Couldn't start the launcher:\n{e}", parent=self.root)

    def _changed(self, push=True):
        """Profile edited: push to engine now, save shortly."""
        if push:
            self.engine.set_profile(copy.deepcopy(self.profile))
        if self.save_after:
            self.root.after_cancel(self.save_after)
        self.save_after = self.root.after(400, self._save_now)
        self.lbl_saved.configure(text="saving…")

    def _save_now(self):
        self.save_after = None
        try:
            P.save_profile(self.profile)
            self.lbl_saved.configure(text="✓ saved")
        except Exception as e:
            self.lbl_saved.configure(text=f"save failed: {e}")

    # ------------------------------------------------------------ bindings
    def _refresh_all_rows(self):
        for aid in self.rows:
            self._refresh_row(aid)

    def _refresh_row(self, aid):
        w = self.rows[aid]
        b = self.profile["bindings"][aid]
        if self.binding == aid:
            w["label"].configure(text="Press a button or move a stick…  (Esc = cancel)",
                                 style="Waiting.TLabel")
            w["bind"].configure(text="…")
        else:
            w["label"].configure(text=codes_label(b["codes"], self.ps_style, self.kinds),
                                 style="Binding.TLabel")
            w["bind"].configure(text="Bind")
        if "outvar" in w and self.root.focus_get() is not w["out"]:
            w["outvar"].set(b["output"])

    def _start_bind(self, aid):
        if self.binding:
            self._cancel_bind()
        if not self.kinds:
            self._msg("No controller detected — plug one in (or turn it on) first.")
        self.binding = aid
        self.engine.start_capture()
        self._refresh_row(aid)
        self.bind_timeout = self.root.after(10000, self._cancel_bind)

    def _cancel_bind(self):
        if not self.binding:
            return
        aid, self.binding = self.binding, None
        self.engine.cancel_capture()
        if self.bind_timeout:
            self.root.after_cancel(self.bind_timeout)
            self.bind_timeout = None
        self._refresh_row(aid)

    def _captured(self, code):
        aid = self.binding
        if not aid:
            return
        self.binding = None
        if self.bind_timeout:
            self.root.after_cancel(self.bind_timeout)
            self.bind_timeout = None
        # Keep codes for the *other* controller kind (pad vs raw joystick) so a
        # profile can work with both; replace the ones of this kind.
        kind = code.split(":")[0]
        codes = [c for c in self.profile["bindings"][aid]["codes"] if c.split(":")[0] != kind]
        self.profile["bindings"][aid]["codes"] = [code] + codes
        self._refresh_row(aid)
        self._changed()
        # Mention clashes within the same layer.
        lay = P.ACTION_INFO[aid]["layer"]
        clash = [P.ACTION_INFO[o]["label"] for o in P.ACTION_IDS if o != aid
                 and code in self.profile["bindings"][o]["codes"]
                 and (lay == "both" or P.ACTION_INFO[o]["layer"] in (lay, "both"))]
        label = code_label(code, self.ps_style)
        if clash:
            self._msg(f"{label} bound to '{P.ACTION_INFO[aid]['label']}'. "
                      f"Heads-up: it's also used for: {', '.join(clash)}.")
        else:
            self._msg(f"{label} bound to '{P.ACTION_INFO[aid]['label']}'.")

    def _clear(self, aid):
        self.profile["bindings"][aid]["codes"] = []
        self._refresh_row(aid)
        self._changed()

    def _output_changed(self, aid):
        w = self.rows[aid]
        text = w["outvar"].get().strip()
        if text == self.profile["bindings"][aid]["output"]:
            return
        if P.parse_output(text) is None:
            self._msg(f"'{text}' isn't a key I know. Try e.g. G, LShift, Mouse Left, Wheel Up, "
                      f"or a combo like LCtrl + Q.")
            w["outvar"].set(self.profile["bindings"][aid]["output"])
            return
        self.profile["bindings"][aid]["output"] = text or "None"
        self._changed()

    def _slider(self, key, var, val, fmt):
        v = float(var.get())
        val.configure(text=fmt.format(v))
        self._setting(key, v)

    def _setting(self, key, value):
        if self.profile["settings"].get(key) != value:
            self.profile["settings"][key] = value
            self._changed()

    def _app_changed(self):
        self.app["open_on_minecraft"] = bool(self.var_open.get())
        P.save_app_settings(self.app)

    def _startup_changed(self):
        try:
            startup.set_enabled(self.var_startup.get())
            self._msg("Will start with Windows." if self.var_startup.get()
                      else "Won't start with Windows any more.")
        except Exception as e:
            self.var_startup.set(startup.is_enabled())
            messagebox.showerror(APP_TITLE, f"Couldn't change startup setting:\n{e}", parent=self.root)

    def _toggle_enabled(self):
        self.enabled_flag = bool(self.var_enabled.get())
        self.engine.set_enabled(self.enabled_flag)
        self.tray.refresh()

    def set_enabled(self, on):
        self.var_enabled.set(on)
        self._toggle_enabled()

    # ------------------------------------------------------------ periodic
    def _msg(self, text):
        self.lbl_msg.configure(text=text)

    def _tick(self):
        # Work from other threads (tray menu)
        while True:
            try:
                fn = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            fn()
        # Engine events
        while True:
            try:
                ev, arg = self.engine.events.get_nowait()
            except queue.Empty:
                break
            if ev == "captured":
                self._captured(arg)
            elif ev == "mc_started":
                self._msg(f"Minecraft detected: {arg}")
                if self.app.get("open_on_minecraft", True):
                    self.show(focus=False)
            elif ev == "mc_stopped":
                self._msg("Minecraft closed.")
            elif ev == "show":
                self.show()
            elif ev == "devices":
                self._devices_changed(arg)
            elif ev == "error":
                messagebox.showerror(APP_TITLE, f"The input engine stopped:\n{arg}", parent=self.root)

        snap = self.engine.snapshot()
        if self.root.state() != "withdrawn":
            self._update_status(snap)
            self._update_indicators(snap["values"])
            if self.nb.index("current") == 2:
                self._draw_viz(snap["values"])
        self.root.after(40, self._tick)

    def _devices_changed(self, devs):
        names = [n for n, _ in devs]
        self.kinds = {k for _, k in devs}
        low = " ".join(names).lower()
        self.ps_style = any(s in low for s in ("ps4", "ps5", "dualsense", "dualshock",
                                               "playstation", "wireless controller"))
        self._refresh_all_rows()

    def _update_status(self, snap):
        if snap.get("error"):
            self.lbl_mc.configure(text=snap["error"], foreground=T.RED)
            return
        if snap["mc_running"]:
            self.lbl_mc.configure(text=f"Minecraft: running — {snap['mc_title']}", foreground=T.GREEN)
        else:
            self.lbl_mc.configure(text="Minecraft: not running (waiting for it to start)",
                                  foreground=T.GRAY)
        devs = snap["devices"]
        self.lbl_pads.configure(text="Controllers: " + (", ".join(
            f"{n}" + ("" if k == "pad" else " (raw)") for n, k in devs) if devs
            else "none found — plug one in or turn it on"))
        if snap["translating"]:
            st = ("● Translating — " + ("playing" if snap["layer"] == "game"
                                        else "menu / inventory controls"))
        elif not snap["enabled"]:
            st = "Translation is switched off."
        elif snap["mc_running"]:
            st = "Paused — click into the Minecraft window to play with the controller."
        else:
            st = "Idle."
        if self.binding:
            st = "Waiting for you to press something on the controller…"
        self.lbl_state.configure(text=st)

    def _update_indicators(self, values):
        b = self.profile["bindings"]
        for aid, w in self.rows.items():
            v = max((values.get(c, 0.0) for c in b[aid]["codes"]), default=0.0)
            on = v >= 0.5
            if self.ind_state.get(aid) != on:
                self.ind_state[aid] = on
                w["ind"].itemconfigure(w["dot"], fill=T.GREEN if on else "#555555")

    def _draw_viz(self, values):
        b, s = self.profile["bindings"], self.profile["settings"]

        def vec(r, l, d, u):
            g = lambda a: max((values.get(c, 0.0) for c in b[a]["codes"]), default=0.0)
            return g(r) - g(l), g(d) - g(u)

        c = self.viz
        c.delete("all")
        for i, (title, (x, y), ring) in enumerate((
                ("Walk stick", vec("right", "left", "back", "forward"), s["move_threshold"]),
                ("Look stick", vec("look_right", "look_left", "look_down", "look_up"), s["stick_deadzone"]))):
            cx, cy, R = 80 + i * 170, 70, 50
            c.create_rectangle(cx - R, cy - R, cx + R, cy + R, outline=T.SLOT_DARK, width=2,
                               fill="#7a7a7a")
            c.create_rectangle(cx - R * ring, cy - R * ring, cx + R * ring, cy + R * ring,
                               outline=T.RED, dash=(3, 3))
            px, py = cx + max(-1, min(1, x)) * R, cy + max(-1, min(1, y)) * R
            c.create_rectangle(px - 6, py - 6, px + 6, py + 6, fill=T.GREEN, outline="#000000")
            c.create_text(cx, 140, text=title, fill=T.TEXT, font=T.FONT_BOLD)

    # ------------------------------------------------------------ show/hide/quit
    def show(self, focus=True):
        self.root.deiconify()
        self.root.lift()
        if focus:
            self.root.attributes("-topmost", True)
            self.root.after(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
        self._refresh_all_rows()

    def hide(self):
        self._cancel_bind()
        self.root.withdraw()
        if not self.app.get("hide_tip_shown"):
            self.app["hide_tip_shown"] = True
            P.save_app_settings(self.app)
            self.tray.notify("Still running in the background. Use the tray icon to open it again or quit.")
            if sys.platform == "darwin":
                messagebox.showinfo(APP_TITLE, "The mapper keeps running in the background.\n"
                                    "Click its Dock icon to open it again; quit with Cmd+Q.")

    def quit(self):
        if self.save_after:
            self._save_now()
        self.engine.stop()
        self.tray.stop()
        self.root.after(100, self.root.destroy)

    def run(self):
        self.root.mainloop()


def _resource_dir():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")


# ========================================================================= tray

def make_icon_image(size=64):
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 64
    # grass block
    d.rectangle([4 * s, 4 * s, 60 * s, 60 * s], fill=(134, 96, 67))
    d.rectangle([4 * s, 4 * s, 60 * s, 22 * s], fill=(95, 159, 53))
    for x, y in ((10, 22), (22, 22), (40, 22), (52, 22), (16, 26), (46, 26)):
        d.rectangle([x * s, y * s, (x + 5) * s, (y + 4) * s], fill=(95, 159, 53))
    # controller
    d.rounded_rectangle([10 * s, 32 * s, 54 * s, 54 * s], radius=9 * s, fill=(35, 35, 40))
    d.rectangle([17 * s, 40 * s, 25 * s, 43 * s], fill=(230, 230, 230))
    d.rectangle([19.5 * s, 37.5 * s, 22.5 * s, 45.5 * s], fill=(230, 230, 230))
    d.ellipse([40 * s, 36 * s, 45 * s, 41 * s], fill=(80, 200, 80))
    d.ellipse([45 * s, 42 * s, 50 * s, 47 * s], fill=(220, 70, 70))
    return im


class Tray:
    def __init__(self, win):
        self.win = win
        self.icon = None

    def start(self):
        if sys.platform == "darwin":
            return   # macOS: pystray must own the main thread; the Dock icon is used instead
        try:
            import pystray
        except ImportError:
            return
        post = self.win.ui_queue.put
        menu = pystray.Menu(
            pystray.MenuItem("Open mapper", lambda: post(self.win.show), default=True),
            pystray.MenuItem("Translate controller input",
                             lambda: post(lambda: self.win.set_enabled(not self.win.var_enabled.get())),
                             checked=lambda item: self.win.enabled_flag),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda: post(self.win.quit)),
        )
        self.icon = pystray.Icon("MCControllerMapper", make_icon_image(), APP_TITLE, menu)
        threading.Thread(target=self.icon.run, daemon=True, name="tray").start()

    def refresh(self):
        if self.icon:
            try:
                self.icon.update_menu()
            except Exception:
                pass

    def notify(self, text):
        if self.icon:
            try:
                self.icon.notify(text, APP_TITLE)
            except Exception:
                pass

    def stop(self):
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                pass
