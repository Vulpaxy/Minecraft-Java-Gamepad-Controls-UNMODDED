# Minecraft Java Gamepad Controls **UNMODDED**

Play **Minecraft Java Edition** with any game controller (Xbox, PlayStation, Switch Pro, or a generic USB/Bluetooth pad) **without installing any mods**. It works with every Minecraft version and every launcher (official launcher, Prism, CurseForge, and others), because it doesn't touch the game. It turns your controller into the keyboard and mouse input Minecraft already understands.

![The mapper window](docs/screenshot.png)

The app (called **MC Controller Mapper**) sits in the system tray. When Minecraft starts, it opens its window so you can check or change your controls. While the Minecraft window is focused, it turns controller input into keyboard and mouse input. When you click away from Minecraft or close it, the app stops sending input and releases every key.

## Download

Get **MC Controller Mapper.exe** from the [Releases page](../../releases/latest) and double-click it. Nothing needs to be installed. Windows 10/11 only. Windows SmartScreen may warn about an unknown app because the .exe isn't code-signed; choose *More info → Run anyway*, or build it yourself (see below).

## Run it

**Easiest:** download the .exe (see above), or build it yourself with `build.bat`.

**From source** (needs Python 3.10+):

```powershell
pip install -r requirements.txt
```
Then double-click `MC Controller Mapper.pyw`, or run:
```powershell
python "MC Controller Mapper.pyw"
```

The window opens and a grass-block icon appears in the tray (bottom-right, maybe hidden under the ^ arrow). Closing the window only hides it. To quit, right-click the tray icon and choose **Quit**, or click **Quit mapper** in the window. If you start it again while it's already running, the existing window comes back instead of a second copy starting.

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

Every change is saved straight away to the selected profile. **Save as new…** copies the current profile under a new name. Switch profiles with the drop-down. There are also **Rename**, **Delete** and **Reset to defaults** buttons. Profiles are plain JSON files in `%APPDATA%\MCControllerMapper\profiles`, which **Open folder** opens, so you can back them up or share them.

## Start with Windows

On the **App** tab, tick **Start with Windows**. This adds a per-user entry to `HKCU\...\CurrentVersion\Run`, so no admin rights are needed. Untick it to remove the entry.

## Why Python + pygame (SDL2)?

- **SDL2 handles every kind of controller.** Xbox pads go through XInput. PlayStation and Switch pads use SDL's HIDAPI drivers. Generic DirectInput pads are covered by SDL's controller database. All of them show up with the same Xbox-style layout, so one set of defaults works for all of them. Pads SDL doesn't recognise still work in *raw* mode (Button 1, Axis 2 +, Hat 0 Up, ...), and **Bind** captures those too.
- **Win32 `SendInput` with scan codes** sends keys the way GLFW (Minecraft's input library) reads them, and relative mouse motion works with Minecraft's *Raw Input* option.
- **tkinter** comes with Python, **pystray** provides the tray icon, and **PyInstaller** turns everything into one `.exe`.

## Build the .exe

```powershell
.\build.bat
```
This installs the requirements and PyInstaller, then writes `dist\MC Controller Mapper.exe`. PyInstaller's working files go to `%TEMP%\mcmap_build` so OneDrive syncing can't lock them.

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

## Troubleshooting

- **Nothing happens in game:** check that the status line in the window says "Translating" while Minecraft is focused. Click inside the Minecraft window once after Alt+Tab.
- **Controller not listed:** plug it in or turn it on. Hot-plugging works. With Steam open, Steam Input may take over PlayStation and Switch pads. That's fine, they then show up as Xbox pads.
- **Log:** `%APPDATA%\MCControllerMapper\log.txt` records what the mapper sees: focus, menu or game mode, and inputs.

## License and disclaimer

MIT License, see [LICENSE](LICENSE).

This is a fan-made tool. It is not an official Minecraft product and is not approved by or associated with Mojang or Microsoft. "Minecraft" is a trademark of Mojang Synergies AB. The app contains no game code, assets or fonts; its pixel art is drawn in code.
