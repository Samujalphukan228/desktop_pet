# Desktop Cat

[![CI](https://github.com/Samujalphukan228/desktop_pet/actions/workflows/ci.yml/badge.svg)](https://github.com/Samujalphukan228/desktop_pet/actions/workflows/ci.yml)

A small black cat pinned to the **edge of your screen**. It sits still, blinks, twitches its ears, and swishes its tail now and then. **Click the cat** to open a utility panel with live system stats and quick actions.

No walking across your desktop. No floating treats.

## Features

- **Sidebar cat** — stays on the left or right edge; drag vertically to reposition
- **Idle animations** — blink, ear twitches, occasional tail swish
- **Command panel** — CPU, RAM, temp, disk, battery, insights, and natural-language commands
- **Clipboard history** — last 10 copies in memory (click to re-copy)
- **Notes scratchpad** — auto-saved to `~/.config/desktop_pet/notes.txt`
- **System tray** — open panel or quit
- **Workspace follow** — jumps with you on Hyprland, Sway, i3, or EWMH desktops
- **Global quit** — `Super+C` or `Ctrl+Shift+C`

## Quick start

**Arch Linux:**

```bash
git clone https://github.com/Samujalphukan228/desktop_pet.git
cd desktop_pet
./install.sh
./run.sh
```

**Other distros (manual):**

```bash
pip install -r requirements.txt
pip install -r requirements-optional.txt   # optional: activity detection
./run.sh
```

On **Wayland**, the app runs through **XWayland** automatically (`QT_QPA_PLATFORM=xcb`). A harmless `Xlib.xauth` warning is normal.

## Controls

| Action | Result |
|--------|--------|
| **Left-click cat** | Open utility panel |
| **Drag cat** | Move along screen edge |
| **Tray icon** | Open panel / Quit |
| **Super+C** | Quit completely |

## Panel tabs

| Tab | What it does |
|-----|----------------|
| **Dash** | Live stats, smart insights, quick actions |
| **Tools** | DND, weather, GPU, WiFi, volume, brightness, process watch |
| **Clipboard** | Last 10 copied snippets (in-memory, cleared on quit) |
| **Notes** | Scratchpad with 600 ms auto-save |
| **More** | Focus timer, launch apps, cat settings, alerts, quit |

### Command bar examples

Type in the command bar at the bottom of the panel (`help` for the full list):

| Command | Action |
|---------|--------|
| `status` | Full system summary |
| `insight` / `why is it slow` | Smart diagnosis |
| `cpu` / `ram` / `temp` | Quick stat |
| `lock` / `mute` | Session & audio |
| `kill cpu` / `kill ram` | Kill top resource hog |
| `focus 25` | 25-minute focus timer |
| `remind 10m stand up` | Set a reminder |
| `open firefox` | Launch an app |
| `copy report` | Copy system report to clipboard |
| `dnd` | Toggle Do Not Disturb |
| `weather` / `city London` | Weather via wttr.in |
| `wifi` / `gpu` | Network & GPU info |
| `volume 40` / `brightness 60` | Audio & screen |
| `watch docker` | Alert when a process starts/stops |
| `note buy milk` | Append to notes scratchpad |
| `suspend` | Suspend system |

## Requirements

| Package | Required | Purpose |
|---------|----------|---------|
| Python 3.10+ | Yes | Runtime |
| PyQt5 | Yes | UI & rendering |
| psutil | Yes | System stats |
| X11 or XWayland | Yes | Frameless overlay window |
| pynput | No | Faster typing/click reactions |
| playerctl | No | Media toggle |
| libnotify | No | Desktop notifications |
| lm_sensors | No | CPU temperature |
| xorg-xprop | No | Workspace following (EWMH) |

## Configuration

Files live in `~/.config/desktop_pet/`:

| File | Purpose |
|------|---------|
| `settings.json` | Scale, edge position, utility toggles & alert thresholds |
| `save.json` | Cat name, level, happiness/hunger stats |
| `notes.txt` | Notes scratchpad content |

Example `settings.json`:

```json
{
  "scale": 1.0,
  "sidebar_y": 420,
  "util": {
    "hud": false,
    "sidebar": true,
    "edge": "right",
    "alerts": true,
    "alert_cooldown": 300,
    "cpu_alert": 90,
    "ram_alert": 92,
    "temp_alert": 85,
    "disk_alert": 90,
    "battery_alert": 15
  }
}
```

- **Reset position** — More tab → Reset Position
- **Switch edge** — More tab → Switch Edge (left/right)

## Autostart

1. Copy `desktop-pet.desktop` to `~/.config/autostart/`
2. Edit the `Exec=` line to point at your clone:

```ini
Exec=sh -c 'cd /path/to/desktop_pet && ./run.sh'
```

## Customizing the cat look

All drawing code is in **`cat_design.py`** — colors, poses, and the tray icon. Edit that file to change appearance; `pet.py` handles behavior and the panel.

## Project layout

```
desktop_pet/
├── .github/
│   ├── workflows/ci.yml    # GitHub Actions
│   └── dependabot.yml
├── cat_design.py           # Cat appearance (edit this to restyle)
├── pet.py                  # Behavior, panel, system monitor
├── run.sh                  # Launch script (sets XWayland)
├── install.sh              # Arch install helper
├── requirements.txt
├── requirements-optional.txt
├── desktop-pet.desktop
├── LICENSE
└── README.md
```

## Development

```bash
# Syntax & import checks (same as CI)
python3 -m py_compile pet.py cat_design.py
python3 -c "from cat_design import CatDraw, make_tray_icon"

# Shell lint
shellcheck install.sh run.sh
```

CI runs on every push and pull request to `main`: Python compile checks, `cat_design` import test, and ShellCheck on scripts.

## Background features

- **SystemBrain** — CPU/RAM trends, network speed, swap, load average
- **Smart alerts** — threshold warnings, sustained-load detection, ~90 min break reminders
- **Tray tooltip** — live stats when something looks off
- **Talk** — ask about cpu, ram, insight, hog, network, swap, uptime, etc.

## License

MIT — see [LICENSE](LICENSE).