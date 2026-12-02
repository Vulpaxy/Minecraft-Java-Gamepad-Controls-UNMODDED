# Minecraft Java Gamepad Controls **UNMODDED**

Play **Minecraft Java Edition** with any game controller (Xbox, PlayStation, Switch Pro, or a generic USB/Bluetooth pad) **without installing any mods**. It works with every Minecraft version and every launcher (official launcher, Prism, CurseForge, and others), because it doesn't touch the game. It turns your controller into the keyboard and mouse input Minecraft already understands.

![The mapper window](docs/screenshot.png)

Works on **Windows and Linux** (Mac version coming soon). The app (called **MC Controller Mapper**) runs in the background (tray icon on Windows/Linux, Dock icon on Mac). When Minecraft starts, it opens its window so you can check or change your controls. While the Minecraft window is focused, it turns controller input into keyboard and mouse input. When you click away from Minecraft or close it, the app stops sending input and releases every key.

## Download

Get it from the [Releases page](../../releases/latest). Nothing needs to be installed.

| System | File | How to start it |
|---|---|---|
| **Windows** 10/11 | `MC.Controller.Mapper.exe` | Double-click it. SmartScreen may warn about an unknown app (the .exe isn't code-signed): *More info → Run anyway*. |
| **macOS** (Apple Silicon) | *coming soon* | The Mac version is written but not released yet. Until then you can run it from source (below). |
| **Linux** x86-64 | `MC-Controller-Mapper-Linux-x86_64.tar.gz` | Extract it and run `./MC-Controller-Mapper`. Works on X11 desktops, and on Wayland for Minecraft running through XWayland (the default for Minecraft Java). |

Macs and other setups can run it from source (below).

## Run it

**Easiest:** download it (see above), or build it yourself (see *Build it* below).

**From source** (needs Python 3.10+):

```powershell
pip install -r requirements.txt
```
Then double-click `MC Controller Mapper.pyw`, or run:
```powershell
python "MC Controller Mapper.pyw"
```

The window opens and a grass-block icon appears in the tray (on Windows bottom-right, maybe hidden under the ^ arrow; on Mac it's in the Dock). Closing the window only hides it. To quit, right-click the tray icon and choose **Quit** (Mac: Cmd+Q), or click **Quit mapper** in the window. If you start it again while it's already running, the existing window comes back instead of a second copy starting.

`--background` starts it hidden (this is what "Start with Windows" uses).

## Default controls (Xbox names; PlayStation in brackets)

| Playing | | In menus / inventory | |
|---|---|---|---|
| Left stick | Walk (W A S D) | Left stick | Move the cursor |
| Right stick | Look around | A (Cross) | Click |
| RT (R2) | Attack / mine | X (Square) | Right-click (split stack) |
| LT (L2) | Use / place | RT (R2) | Shift-click (quick move) |
| A (Cross) | Jump | LT (L2) | Drop hovered item |
| B (Circle) | Sneak | B (Circle) | Close / back |
| LS click (L3) | Sprint | D-pad up/down | Scroll |
| RS click (R3) | Pick block | Y (Triangle) | Close inventory |
| Y (Triangle) | Inventory | | |
| LB / RB (L1 / R1) | Hotbar previous / next | | |
| X (Square) | Swap to offhand | | |
| D-pad down | Drop item | | |
| D-pad up | Change camera view (F5) | | |
| D-pad right / left | Chat / Advancements | | |
| View (Share) | Player list (hold) | | |
| Menu (Options) | Pause (Esc) | | |

The mapper switches to the menu controls by itself. Minecraft hides and locks the mouse cursor while you're playing and shows it when a menu, inventory or chat is open, and the mapper watches for that. You can turn this off on the **Camera & sticks** tab. In menus the cursor is kept inside the Minecraft window, so a controller click can never land on another program.

## Changing controls

- **Bind**: click it, then press a button, pull a trigger or push a stick on the controller. Esc cancels. If that input is already used by another action, the bottom of the window warns you.
- **Clear**: removes the binding.
- **Sends**: the key or mouse button Minecraft receives. Pick one from the list or type one, for example `G`, `LShift`, `Mouse Right`, `Wheel Up`, or a combo such as `LCtrl + Q`. If you changed Minecraft's own key bindings, change the matching boxes here too. There are three spare **Custom** rows for things like zoom mods or Xaero's minimap.
- **Cursor rows** (bottom of the **Menus & inventory** tab): which stick moves the cursor in menus. It's the left stick by default; the right stick only turns the camera while playing.
- **Camera & sticks**: camera speed, menu cursor speed, look-stick deadzone, aim curve, invert Y, how far the walk stick must be pushed before it presses W/A/S/D, and how far a trigger must be pulled before it counts as pressed. Live stick dots help with tuning.
- The dot next to each row turns green while its input is held, which is handy for checking a controller.

## Profiles

Every change is saved straight away to the selected profile. **Save as new…** copies the current profile under a new name. Switch profiles with the drop-down. There are also **Rename**, **Delete** and **Reset to defaults** buttons. Profiles are plain JSON files in the `profiles` folder of the settings folder (Windows `%APPDATA%\MCControllerMapper`, Mac `~/Library/Application Support/MCControllerMapper`, Linux `~/.config/MCControllerMapper`), which **Open folder** opens, so you can back them up or share them.

## Start when you log in

On the **App** tab, tick **Start when you log in**. No admin rights needed: on Windows it adds a per-user `HKCU\...\CurrentVersion\Run` entry, on Mac a LaunchAgent in `~/Library/LaunchAgents`, on Linux an entry in `~/.config/autostart`. Untick it to remove it.

## Why Python + pygame (SDL2)?

- **SDL2 handles every kind of controller.** Xbox pads go through XInput. PlayStation and Switch pads use SDL's HIDAPI drivers. Generic DirectInput pads are covered by SDL's controller database. All of them show up with the same Xbox-style layout, so one set of defaults works for all of them. Pads SDL doesn't recognise still work in *raw* mode (Button 1, Axis 2 +, Hat 0 Up, ...), and **Bind** captures those too.
- **Win32 `SendInput` with scan codes** sends keys the way GLFW (Minecraft's input library) reads them, and relative mouse motion works with Minecraft's *Raw Input* option.
- **Sending input:** Windows `SendInput` with scan codes; macOS Quartz events (with the Accessibility permission); Linux the X11 XTEST extension.
- **tkinter** comes with Python, **pystray** provides the tray icon, and **PyInstaller** turns everything into one app per system.

## Build it

Every push is built on GitHub's Windows, macOS and Linux machines (see `.github/workflows/build.yml`), which also run the tests. To build yourself, PyInstaller has to run on the system you're building for.

**Windows:**

```powershell
.\build.bat
```
This installs the requirements and PyInstaller, then writes `dist\MC Controller Mapper.exe`. PyInstaller's working files go to `%TEMP%\mcmap_build` so OneDrive syncing can't lock them.

**macOS / Linux:** `sh build.sh` writes `dist/MC-Controller-Mapper.app` (Mac) or `dist/MC-Controller-Mapper` (Linux).

## Tests

```powershell
python tests\test_translator.py
```
Logic tests. No real input is sent.

```powershell
python tools\e2e_test.py
```
End-to-end test on the real desktop. It opens a stand-in "Minecraft" window, `tools\FakeMinecraft.java`, which runs as `javaw.exe` using the Minecraft launcher's bundled Java. It then drives the mapper with a fake, file-controlled controller and checks the keys and clicks that arrive. It takes over keyboard focus and the mouse for about 20 seconds.
- To test the built exe, first set `$env:MCMAP_E2E_EXE = "$PWD\dist\MC Controller Mapper.exe"`.
- To use the Python stand-in window instead of the Java one, set `$env:MCMAP_E2E_FAKE = "python"`.

On Linux the same kind of test is `tools/e2e_x11.py`. GitHub's Linux machine runs it on every push under a virtual screen (`xvfb-run`) with the openbox window manager, against both the source and the built binary.

## Troubleshooting

- **Nothing happens in game:** check that the status line in the window says "Translating" while Minecraft is focused. Click inside the Minecraft window once after Alt+Tab.
- **Controller not listed:** plug it in or turn it on. Hot-plugging works. With Steam open, Steam Input may take over PlayStation and Switch pads. That's fine, they then show up as Xbox pads.
- **Mac (running from source): nothing happens in game:** check *System Settings → Privacy & Security → Accessibility* has the mapper switched on, then restart it.
- **Linux on Wayland:** if Minecraft runs as a native Wayland window (rare), input can't be sent to it; run it through XWayland (the default).
- **Log:** `log.txt` in the settings folder records what the mapper sees: focus, menu or game mode, and inputs.

## License and disclaimer

MIT License, see [LICENSE](LICENSE).

This is a fan-made tool. It is not an official Minecraft product and is not approved by or associated with Mojang or Microsoft. "Minecraft" is a trademark of Mojang Synergies AB. The app contains no game code, assets or fonts; its pixel art is drawn in code.

Made by [Vulpaxy](https://github.com/Vulpaxy).
Claude was ussed for converting from Windows to Linux since i tried to but couldnt figure out how
