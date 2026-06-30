# Arch Desktop Pet 🐾

A chibi creature that lives on your desktop, wanders around, and reacts to
your real system load — CPU, RAM, and temperature (via `psutil`).

## Features
- **Idle / walking** animation, wanders along the bottom of your screen
- **Happy** 😊 when CPU < 15% and RAM < 50%
- **Stressed / sweating** 😰 when CPU > 80% or RAM > 88% (and moves faster)
- **Sleepy** 💤 after sitting still a while with no real activity
- **Pettable** — left-click it for a heart reaction
- **Playful** — click it 3+ times quickly and it gets extra excited
- **Random idle tricks** — spins, jumps, or waves on its own every so often
- **Reacts to your real keyboard/mouse activity** — gets "alert" when you type/click fast (needs `pynput`, X11 only)
- **Feedable** — drag the little treat icon (bottom-right of screen) onto the pet
- **Talk to it** — right-click → "Talk to Pet..." and type a message, it'll reply in a speech bubble
- **Draggable** — click and drag anywhere on screen
- **Live stats bubble** — hover over it to see CPU / RAM / temp
- **System tray icon** with Talk / Feed / Quit
- Transparent, frameless, always-on-top window — no taskbar entry

## Install (Arch Linux)

```bash
sudo pacman -S python-pyqt5 python-psutil
pip install pynput --break-system-packages
```

`pynput` (used for reacting to your real keyboard/mouse activity) isn't always
in the official Arch repos, so pip is the most reliable way to get it. The pet
still works fine without it — it just won't have the "alert" reaction to fast
typing/clicking.

(If you use lm_sensors for CPU temp readings, also: `sudo pacman -S lm_sensors` then run `sudo sensors-detect`.)

## Run

```bash
python3 pet.py
```

If you're on Wayland (most modern Arch installs), force X11 mode:
```bash
QT_QPA_PLATFORM=xcb python3 pet.py
```

## Autostart on login (optional)

Create `~/.config/autostart/desktop-pet.desktop`:

```ini
[Desktop Entry]
Type=Application
Exec=python3 /full/path/to/pet.py
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true
Name=Desktop Pet
```

Replace `/full/path/to/pet.py` with the actual path (e.g. `/home/samujal/desktop_pet/pet.py`).
This works with most desktop environments / window managers that honor
XDG autostart (GNOME, KDE, XFCE). For tiling WMs like i3/sway/hyprland,
add `exec python3 /full/path/to/pet.py` to your WM config instead.

## Customizing

- **Look**: all drawing happens in `Pet.paintEvent()` in `pet.py` — colors,
  shapes, expressions are plain `QPainter` calls, easy to tweak.
- **Thresholds**: see `decide_state()` — change the CPU/RAM percentages that
  trigger happy/stressed/sleepy states.
- **Speed / movement**: see `move_step()`.
- **Multiple pets**: just instantiate `Pet()` more than once in `main()`.

## Notes
- Tested logic for PyQt5 on Linux/X11. On Wayland, "always-on-top, frameless,
  click-through" window behavior can vary by compositor — if it doesn't
  behave under Wayland, try running under XWayland or with `QT_QPA_PLATFORM=xcb`.
