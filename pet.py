#!/usr/bin/env python3
"""
Desktop Cat Pet — A black cat that sits on your desktop.
NO background. NO box. Just a cat on your screen.
"""

import os
import sys

# Frameless always-on-top needs X11 / XWayland (not native Wayland Qt).
os.environ["QT_QPA_PLATFORM"] = "xcb"
os.environ.setdefault("RESOURCE_NAME", "desktop_pet")
if not os.environ.get("DISPLAY") and os.environ.get("WAYLAND_DISPLAY"):
    os.environ.setdefault("DISPLAY", ":0")

import json
import math
import re
import time
import random
import threading
import subprocess
import shutil
import webbrowser
from datetime import datetime
from pathlib import Path

import psutil

from cat_design import CatDraw, make_tray_icon

from PyQt5.QtWidgets import (
    QApplication, QWidget, QSystemTrayIcon, QMenu, QAction,
    QInputDialog, QLineEdit, QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QPushButton, QProgressBar,
    QGroupBox, QGridLayout, QSlider, QMessageBox, QTabWidget, QTextEdit,
    QFrame, QScrollArea, QSizePolicy,
)
from PyQt5.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF, QEvent
from PyQt5.QtGui import (
    QPainter, QColor, QBrush, QPen, QFont, QFontMetrics,
    QIcon, QPixmap, QPainterPath, QPolygonF, QRadialGradient,
)

try:
    from pynput import mouse as pynput_mouse, keyboard as pynput_keyboard
    HAS_PYNPUT = True
except Exception:
    HAS_PYNPUT = False

DEFAULT_SCALE = 1.0
MIN_SCALE = 0.3
MAX_SCALE = 3.5
TICK_MS = 33

# Layout — window size must match where paws are drawn (see ground_line_y)
CAT_LOGIC_W = 196
CAT_LOGIC_H = 112
SIDE_PAD = 22
BUBBLE_PAD = 46
FOOT_PAD = 10
STATUS_BAR_H = 22
EDGE_MARGIN = 8
CONFIG_DIR = Path.home() / ".config" / "desktop_pet"
SAVE_PATH = CONFIG_DIR / "save.json"
SETTINGS_PATH = CONFIG_DIR / "settings.json"
NOTES_PATH = CONFIG_DIR / "notes.txt"

DEFAULT_UTIL = {
    "hud": False,
    "alerts": True,
    "alert_cooldown": 300,
    "cpu_alert": 90,
    "ram_alert": 92,
    "temp_alert": 85,
    "disk_alert": 90,
    "battery_alert": 15,
    "sidebar": True,
    "edge": "right",
    "smart_tips": True,
    "break_reminder_min": 90,
    "dnd": False,
    "weather_city": "",
    "process_watch": [],
}

SIDEBAR_MARGIN = 6
SIDEBAR_BUBBLE_PAD = 4
SIDEBAR_SIDE_PAD = 4
SIDEBAR_FOOT_PAD = 4
PANEL_WIDTH = 400
PANEL_MAX_HEIGHT = 640
CLICK_SLOP = 5

# ezconfig-web dark theme (site.css)
UI = {
    "bg": "#121212",
    "surface": "#1a1a1a",
    "inset": "#161616",
    "text": "#d4d4d4",
    "heading": "#fafafa",
    "muted": "#9e9e9e",
    "ghost": "#616161",
    "rule": "#2e2e2e",
    "border": "#383838",
    "link": "#6cb6ff",
    "accent": "#c45c00",
    "good": "#98c379",
    "bad": "#f07178",
}


def _migrate_legacy_config():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    legacy = [
        (Path.home() / ".cat_pet_save.json", SAVE_PATH),
        (Path.home() / ".cat_pet_settings.json", SETTINGS_PATH),
    ]
    for old, new in legacy:
        if old.exists() and not new.exists():
            try:
                old.rename(new)
            except Exception:
                pass


_migrate_legacy_config()


def work_area():
    """Usable desktop rect (excludes taskbar/panels)."""
    screen = QApplication.primaryScreen()
    if screen:
        return screen.availableGeometry()
    return QApplication.desktop().availableGeometry()


# ═══════════════════════════════════════════════════════════════
#  TALK
# ═══════════════════════════════════════════════════════════════
TALK_REPLIES = [
    (["hi","hello","hey","sup"],
     ["Mrrrow~", "*slow blink*", "Meow.", "*headbutts your hand*"]),
    (["love","cute","good","pretty","beautiful","sweet"],
     ["*purrrrrr*", "Mrrp~ ♥", "*rubs against you*", "*kneads happily*"]),
    (["how are you","you ok","doing","how's"],
     ["*stretches luxuriously*", "Meow. (Perfect, obviously.)", "*licks paw smugly*"]),
    (["tired","sleep","sleepy","nap"],
     ["*yaaawwn*", "Mrrr... zzz...", "*curls into a ball*"]),
    (["work","busy","deadline","stress"],
     ["*sits on keyboard*", "Meow! (Break time!)", "*knocks pen off desk*"]),
    (["hungry","food","eat","feed","fish","tuna"],
     ["MEOW!!", "*stares at food bowl*", "MROW! MROW!", "*runs to kitchen*"]),
    (["play","game","fun","bored","toy"],
     ["*pounces!*", "*wiggles butt*", "*chases invisible bug*"]),
    (["bird","window","squirrel","outside"],
     ["*chatters at bird*", "Ekekekek!!", "*tail puffs up*"]),
    (["bye","quit","leave","go"],
     ["*ignores you*", "Meow... (don't go)", "*pretends not to care*"]),
    (["bad","no","stop","down"],
     ["*knocks something off desk*", "*stares defiantly*", "*does it again*"]),
    (["bath","water","shower"],
     ["*HISS*", "ABSOLUTELY NOT.", "*runs and hides*"]),
    (["box","bag","sit","fits"],
     ["*jumps in immediately*", "If it fits, I sits.", "*claims territory*"]),
]
DEFAULT_REPLIES = [
    "Meow.", "*stares*", "*flicks tail*", "Mrrp?",
    "*judges you silently*", "*licks paw*", "...",
    "*slow blink*", "Prrrr~"
]


# ═══════════════════════════════════════════════════════════════
#  UTILITIES
# ═══════════════════════════════════════════════════════════════
def get_cpu_temp():
    try:
        temps = psutil.sensors_temperatures()
        for key in ("coretemp", "k10temp", "acpitz", "cpu_thermal"):
            if key in temps and temps[key]:
                return temps[key][0].current
    except Exception:
        pass
    return None


def get_battery():
    try:
        b = psutil.sensors_battery()
        if b:
            return b.percent, b.power_plugged
    except Exception:
        pass
    return None, None


def is_night():
    h = datetime.now().hour
    return h >= 22 or h < 6


def notify(title, body):
    if shutil.which("notify-send"):
        try:
            subprocess.Popen(["notify-send", title, body])
            return True
        except Exception:
            pass
    return False


_OVERLAY_WM_STATES = (
    "_NET_WM_STATE_ABOVE",
    "_NET_WM_STATE_SKIP_TASKBAR",
)

_PET_WM_CLASSES = frozenset({
    "desktop_pet", "desktop cat", "pet.py", "python3", "python",
})


def _widget_xid(widget):
    try:
        wid = widget.winId()
        return int(wid) if wid else 0
    except Exception:
        return 0


def _run_quiet(cmd, **kwargs):
    try:
        subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=kwargs.get("timeout", 3),
            check=False,
            text=kwargs.get("text", False),
        )
    except Exception:
        pass


def apply_overlay_props(widget, retries=6):
    """Always-on-top overlay props (not sticky — we follow the active workspace)."""
    xid = _widget_xid(widget)
    if xid <= 0:
        if retries > 0:
            QTimer.singleShot(120, lambda: apply_overlay_props(widget, retries - 1))
        return
    if not shutil.which("xprop"):
        return
    _run_quiet([
        "xprop", "-id", str(xid),
        "-f", "_NET_WM_STATE", "32a",
        "-set", "_NET_WM_STATE",
        *_OVERLAY_WM_STATES,
    ])
    _run_quiet([
        "xprop", "-id", str(xid),
        "-f", "WM_CLASS", "8u",
        "-set", "WM_CLASS", "desktop_pet", "Desktop Cat",
    ])


def get_active_workspace():
    """Return (backend, workspace_id) for the focused desktop, or None."""
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        try:
            data = json.loads(subprocess.check_output(
                ["hyprctl", "activeworkspace", "-j"],
                timeout=2, text=True,
            ))
            return ("hyprland", int(data["id"]))
        except Exception:
            pass

    if os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
        try:
            for ws in json.loads(subprocess.check_output(
                ["swaymsg", "-t", "get_workspaces"],
                timeout=2, text=True,
            )):
                if ws.get("focused"):
                    return ("sway", int(ws["num"]))
        except Exception:
            pass

    if shutil.which("i3-msg"):
        try:
            for ws in json.loads(subprocess.check_output(
                ["i3-msg", "-t", "get_workspaces"],
                timeout=2, text=True,
            )):
                if ws.get("focused"):
                    return ("i3", int(ws["num"]))
        except Exception:
            pass

    if shutil.which("xprop"):
        try:
            line = subprocess.check_output(
                ["xprop", "-root", "_NET_CURRENT_DESKTOP"],
                timeout=2, stderr=subprocess.DEVNULL, text=True,
            )
            return ("ewmh", int(line.split("=")[-1].strip()))
        except Exception:
            pass

    if shutil.which("wmctrl"):
        try:
            for line in subprocess.check_output(
                ["wmctrl", "-d"], timeout=2, text=True,
            ).splitlines():
                if "*" in line:
                    return ("ewmh", int(line.split()[0].rstrip(":")))
        except Exception:
            pass
    return None


def _hyprland_pet_addresses():
    if not shutil.which("hyprctl"):
        return []
    try:
        clients = json.loads(subprocess.check_output(
            ["hyprctl", "clients", "-j"], timeout=2, text=True,
        ))
    except Exception:
        return []
    pid = os.getpid()
    addrs = []
    for c in clients:
        cls = (c.get("class") or "").lower()
        if c.get("pid") == pid or cls in _PET_WM_CLASSES:
            addr = c.get("address", "")
            if addr:
                addrs.append(addr if addr.startswith("0x") else f"0x{addr}")
    return addrs


def move_to_workspace(widget, ws_info):
    """Move overlay window onto the active workspace."""
    if ws_info is None:
        return
    backend, ws_id = ws_info
    xid = _widget_xid(widget)

    if backend == "hyprland":
        for addr in _hyprland_pet_addresses():
            _run_quiet([
                "hyprctl", "dispatch",
                "movetoworkspacesilent", f"{ws_id},address:{addr}",
            ])
        return

    if backend == "sway" and shutil.which("swaymsg"):
        if xid > 0:
            _run_quiet(["swaymsg", f"[con_id={xid}] move workspace number {ws_id}"])
        return

    if backend == "i3" and shutil.which("i3-msg"):
        if xid > 0:
            _run_quiet(["i3-msg", f"[id={xid}] move workspace number {ws_id}"])
        return

    if xid <= 0:
        return

    if shutil.which("wmctrl"):
        _run_quiet(["wmctrl", "-i", "-r", str(xid), "-t", str(ws_id)])

    if shutil.which("xprop"):
        _run_quiet([
            "xprop", "-id", str(xid),
            "-f", "_NET_WM_DESKTOP", "32c",
            "-set", "_NET_WM_DESKTOP", str(ws_id),
        ])


class WorkspaceFollower:
    """Moves the cat (and panel) to whichever workspace you switch to."""

    def __init__(self, pet):
        self.pet = pet
        self._last = None

    def sync(self, force=False):
        ws = get_active_workspace()
        if ws is None:
            return
        if not force and ws == self._last:
            return
        self._last = ws
        apply_overlay_props(self.pet)
        move_to_workspace(self.pet, ws)
        self.pet.raise_()
        p = self.pet._safe_panel()
        if p is not None and p.isVisible():
            apply_overlay_props(p)
            move_to_workspace(p, ws)
            p.raise_()


def find_cmd(*names):
    for n in names:
        if shutil.which(n):
            return n
    return None


def launch_terminal():
    c = find_cmd("kitty", "alacritty", "wezterm", "foot", "konsole",
                 "gnome-terminal", "xfce4-terminal", "xterm")
    if c:
        subprocess.Popen([c], start_new_session=True)
        return True
    return False


def launch_files():
    c = find_cmd("thunar", "nautilus", "pcmanfm", "dolphin", "nemo")
    if c:
        subprocess.Popen([c, os.path.expanduser("~")], start_new_session=True)
        return True
    return False


def launch_browser():
    try:
        webbrowser.open("https://")
        return True
    except Exception:
        return False


def get_top_procs(n=6):
    procs = []
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
        try:
            procs.append(p.info)
        except Exception:
            continue
    by_cpu = sorted(procs, key=lambda d: d.get("cpu_percent") or 0, reverse=True)[:n]
    by_ram = sorted(procs, key=lambda d: d.get("memory_percent") or 0, reverse=True)[:n]
    return by_cpu, by_ram


def get_disk_usage():
    try:
        return psutil.disk_usage("/").percent
    except Exception:
        return None


def get_top_cpu_proc():
    """Return (name, pid, cpu%) for the busiest user process."""
    for p in psutil.process_iter(["pid", "name", "cpu_percent"]):
        try:
            p.cpu_percent(None)
        except Exception:
            pass
    best = None
    for p in psutil.process_iter(["pid", "name", "cpu_percent"]):
        try:
            info = p.info
            pid = info.get("pid") or 0
            if pid <= 1:
                continue
            cpu = info.get("cpu_percent") or 0
            if best is None or cpu > best[2]:
                best = (info.get("name") or "?", pid, cpu)
        except Exception:
            continue
    return best or ("—", 0, 0.0)


def stat_color(value, warn=70, crit=85):
    if value >= crit:
        return QColor(255, 80, 80)
    if value >= warn:
        return QColor(255, 200, 60)
    return QColor(120, 220, 140)


def media_toggle():
    if shutil.which("playerctl"):
        try:
            subprocess.Popen(
                ["playerctl", "play-pause"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except Exception:
            pass
    return False


def get_top_ram_proc():
    for p in psutil.process_iter(["pid", "name", "memory_percent"]):
        try:
            p.cpu_percent(None)
        except Exception:
            pass
    best = None
    for p in psutil.process_iter(["pid", "name", "memory_percent"]):
        try:
            info = p.info
            pid = info.get("pid") or 0
            if pid <= 1:
                continue
            ram = info.get("memory_percent") or 0
            if best is None or ram > best[2]:
                best = (info.get("name") or "?", pid, ram)
        except Exception:
            continue
    return best or ("—", 0, 0.0)


def lock_screen():
    for cmd in (
        ["loginctl", "lock-session"],
        ["hyprlock"],
        ["swaylock"],
        ["xdg-screensaver", "lock"],
    ):
        if shutil.which(cmd[0]):
            try:
                subprocess.Popen(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return True
            except Exception:
                pass
    return False


def toggle_mute():
    if shutil.which("pactl"):
        try:
            subprocess.run(
                ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
            )
            return True
        except Exception:
            pass
    if shutil.which("pamixer"):
        try:
            subprocess.run(
                ["pamixer", "-t"], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, check=False,
            )
            return True
        except Exception:
            pass
    return False


def fmt_rate(bps):
    if bps >= 1_000_000:
        return f"{bps / 1_000_000:.1f} MB/s"
    if bps >= 1_000:
        return f"{bps / 1_000:.0f} KB/s"
    return f"{bps:.0f} B/s"


def launch_by_name(name):
    aliases = {
        "terminal": launch_terminal, "term": launch_terminal,
        "files": launch_files, "file": launch_files,
        "browser": launch_browser, "web": launch_browser,
    }
    key = name.lower().strip()
    if key in aliases:
        return aliases[key]()
    c = find_cmd(key, f"{key}-browser", f"google-{key}-stable")
    if c:
        subprocess.Popen([c], start_new_session=True)
        return True
    return False


def get_gpu_info():
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                timeout=3, text=True, stderr=subprocess.DEVNULL,
            ).strip()
            u, t, mu, mt = [x.strip() for x in out.split(",")]
            return f"GPU {u}% · {t}°C · VRAM {mu}/{mt} MB"
        except Exception:
            pass
    return None


def get_wifi_status():
    if shutil.which("nmcli"):
        try:
            for line in subprocess.check_output(
                ["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"],
                timeout=2, text=True, stderr=subprocess.DEVNULL,
            ).splitlines():
                if line.startswith("yes:"):
                    parts = line.split(":")
                    ssid = parts[1] or "connected"
                    sig = parts[2] if len(parts) > 2 else "?"
                    return f"WiFi: {ssid} ({sig}%)"
        except Exception:
            pass
    return None


def get_volume():
    if shutil.which("pactl"):
        try:
            for line in subprocess.check_output(
                ["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
                timeout=2, text=True, stderr=subprocess.DEVNULL,
            ).splitlines():
                if "%" in line:
                    return int(line.split("%")[0].split()[-1])
        except Exception:
            pass
    if shutil.which("pamixer"):
        try:
            out = subprocess.check_output(
                ["pamixer", "--get-volume"], timeout=2,
                text=True, stderr=subprocess.DEVNULL,
            ).strip()
            return int(float(out))
        except Exception:
            pass
    return None


def set_volume(pct):
    pct = max(0, min(100, int(pct)))
    if shutil.which("pactl"):
        try:
            subprocess.run(
                ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{pct}%"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
            )
            return True
        except Exception:
            pass
    if shutil.which("pamixer"):
        try:
            subprocess.run(
                ["pamixer", "--set-volume", str(pct)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
            )
            return True
        except Exception:
            pass
    return False


def get_brightness():
    if shutil.which("brightnessctl"):
        try:
            cur = subprocess.check_output(
                ["brightnessctl", "g", "-m"], timeout=2,
                text=True, stderr=subprocess.DEVNULL,
            ).strip().split(",")
            if len(cur) >= 4:
                return int(100 * int(cur[2]) / max(1, int(cur[3])))
        except Exception:
            pass
    return None


def set_brightness(pct):
    pct = max(5, min(100, int(pct)))
    if shutil.which("brightnessctl"):
        try:
            subprocess.run(
                ["brightnessctl", "set", f"{pct}%"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
            )
            return True
        except Exception:
            pass
    return False


def fetch_weather(city=""):
    if not shutil.which("curl"):
        return None
    try:
        loc = city.strip().replace(" ", "+") if city else ""
        url = f"https://wttr.in/{loc}?format=3" if loc else "https://wttr.in/?format=3"
        return subprocess.check_output(
            ["curl", "-sf", "--max-time", "5", url],
            timeout=6, text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return None


def suspend_system():
    if shutil.which("systemctl"):
        try:
            subprocess.Popen(
                ["systemctl", "suspend"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return True
        except Exception:
            pass
    return False


class ClipboardTracker:
    def __init__(self, limit=10):
        self.limit = limit
        self.history = []
        self._last = ""

    def poll(self):
        try:
            text = QApplication.clipboard().text()
        except Exception:
            return
        if not text or text == self._last:
            return
        self._last = text
        snippet = text[:240].replace("\n", " ")
        if snippet in self.history:
            self.history.remove(snippet)
        self.history.insert(0, snippet)
        self.history = self.history[:self.limit]


class ProcessWatcher:
    def __init__(self):
        self.names = []
        self._active = set()

    def set_names(self, names):
        self.names = [n.lower() for n in names if n.strip()]

    def check(self, pet):
        if not self.names or pet.util.get("dnd", False):
            return
        running = set()
        for proc in psutil.process_iter(["name"]):
            try:
                running.add((proc.info.get("name") or "").lower())
            except Exception:
                continue
        for name in self.names:
            if name in running and name not in self._active:
                notify("Process Watch", f"{name} started")
                pet.say_raw(f"Meow! {name} is running.", 45)
            elif name not in running and name in self._active:
                notify("Process Watch", f"{name} stopped")
        self._active = {n for n in self.names if n in running}


class SystemBrain:
    """Tracks trends, network, and generates actionable insights."""

    HIST_LEN = 40

    def __init__(self):
        self.cpu_hist = []
        self.ram_hist = []
        self._net_snap = None
        self._net_time = None
        self.net_down = 0.0
        self.net_up = 0.0
        self.load_avg = None
        self.swap_pct = None
        self.uptime_h = 0.0
        self.top_ram_name = "—"
        self.top_ram_pid = 0
        self.top_ram_pct = 0.0
        self.insight = "Watching your system…"
        self.insight_level = "ok"
        self._prev_cpu_hog = None
        self._work_start = time.time()
        self._last_break_nudge = 0.0
        self.gpu_line = None
        self.wifi_line = None
        self.weather = None
        self.volume = None
        self.brightness = None
        self._weather_at = 0.0

    def tick(self, pet):
        self.cpu_hist.append(pet.cpu)
        self.ram_hist.append(pet.ram)
        if len(self.cpu_hist) > self.HIST_LEN:
            self.cpu_hist.pop(0)
            self.ram_hist.pop(0)

        try:
            self.load_avg = os.getloadavg()
        except Exception:
            self.load_avg = None
        try:
            sw = psutil.swap_memory()
            self.swap_pct = sw.percent
        except Exception:
            self.swap_pct = None
        try:
            self.uptime_h = (time.time() - psutil.boot_time()) / 3600
        except Exception:
            self.uptime_h = 0.0

        try:
            io = psutil.net_io_counters()
            now = time.time()
            if self._net_snap and self._net_time:
                dt = max(0.5, now - self._net_time)
                self.net_down = max(0, (io.bytes_recv - self._net_snap.bytes_recv) / dt)
                self.net_up = max(0, (io.bytes_sent - self._net_snap.bytes_sent) / dt)
            self._net_snap = io
            self._net_time = now
        except Exception:
            pass

        name, pid, pct = get_top_ram_proc()
        self.top_ram_name = name
        self.top_ram_pid = pid
        self.top_ram_pct = pct

        self.gpu_line = get_gpu_info()
        self.wifi_line = get_wifi_status()
        self.volume = get_volume()
        self.brightness = get_brightness()
        if time.time() - self._weather_at > 900:
            self._weather_at = time.time()
            city = pet.util.get("weather_city", "")

            def _bg():
                w = fetch_weather(city)
                if w:
                    pet.brain.weather = w

            threading.Thread(target=_bg, daemon=True).start()

        self._compute_insight(pet)
        self._check_work_break(pet)
        pet.watcher.set_names(pet.util.get("process_watch", []))
        pet.watcher.check(pet)

    def _compute_insight(self, pet):
        tips = []
        cpu_avg = sum(self.cpu_hist[-8:]) / max(1, len(self.cpu_hist[-8:]))
        ram_avg = sum(self.ram_hist[-8:]) / max(1, len(self.ram_hist[-8:]))

        if pet.cpu >= pet.util.get("cpu_alert", 90) - 5:
            tips.append((
                "warn",
                f"{pet.top_cpu_name} is hammering CPU ({pet.top_cpu_pct:.0f}%). "
                "Kill hog or close heavy tabs.",
            ))
        elif cpu_avg > 65 and len(self.cpu_hist) >= 6:
            rising = self.cpu_hist[-1] > self.cpu_hist[-6]
            if rising:
                tips.append((
                    "warn",
                    f"CPU climbing (avg {cpu_avg:.0f}%). "
                    f"Watch {pet.top_cpu_name}.",
                ))

        if pet.ram >= pet.util.get("ram_alert", 92) - 5:
            tips.append((
                "warn",
                f"RAM tight — {self.top_ram_name} uses {self.top_ram_pct:.0f}%. "
                "Close unused apps.",
            ))
        elif self.swap_pct and self.swap_pct > 40:
            tips.append((
                "warn",
                f"Swap {self.swap_pct:.0f}% — system is memory-starved.",
            ))

        if pet.temp and pet.temp >= pet.util.get("temp_alert", 85) - 5:
            tips.append(("warn", f"CPU hot ({pet.temp:.0f}°C). Check fans/load."))

        if pet.disk and pet.disk >= pet.util.get("disk_alert", 90) - 5:
            tips.append((
                "warn",
                f"Disk {pet.disk:.0f}% full. Run: du -sh ~/* | sort -h",
            ))

        if pet.battery is not None and not pet.battery_plug:
            if pet.battery <= pet.util.get("battery_alert", 15) + 5:
                tips.append(("warn", f"Battery {pet.battery:.0f}% — plug in soon."))

        if self._prev_cpu_hog and self._prev_cpu_hog != pet.top_cpu_name:
            if pet.top_cpu_pct > 25:
                tips.append((
                    "info",
                    f"New CPU hog: {pet.top_cpu_name} ({pet.top_cpu_pct:.0f}%).",
                ))
        self._prev_cpu_hog = pet.top_cpu_name

        if pet.activity.started and pet.recent_keys > 8:
            tips.append(("info", "You're on a roll — stay hydrated."))

        if not tips:
            if cpu_avg < 25 and ram_avg < 60:
                self.insight = "System healthy. Smooth sailing."
                self.insight_level = "ok"
            else:
                self.insight = (
                    f"Load OK — CPU ~{cpu_avg:.0f}%, RAM ~{ram_avg:.0f}%."
                )
                self.insight_level = "ok"
            return

        level, msg = tips[0]
        self.insight = msg
        self.insight_level = level

    def _check_work_break(self, pet):
        if pet.util.get("dnd", False) or not pet.util.get("smart_tips", True):
            return
        mins = pet.util.get("break_reminder_min", 90)
        elapsed = (time.time() - self._work_start) / 60
        if elapsed < mins:
            return
        if time.time() - self._last_break_nudge < mins * 60:
            return
        if pet.activity.started and pet.recent_keys < 3:
            return
        self._last_break_nudge = time.time()
        self._work_start = time.time()
        notify("Break time?", f"You've been active ~{mins:.0f}m. Stretch!")
        if pet.state not in (pet.S_TALK,):
            pet.say_raw(f"Mrrp! {mins:.0f}m straight — stretch break?", 50)

    def detail_line(self):
        parts = []
        if self.net_down or self.net_up:
            parts.append(f"↓{fmt_rate(self.net_down)} ↑{fmt_rate(self.net_up)}")
        if self.load_avg:
            parts.append(f"load {self.load_avg[0]:.2f}")
        if self.uptime_h:
            parts.append(f"up {self.uptime_h:.1f}h")
        if self.swap_pct is not None:
            parts.append(f"swap {self.swap_pct:.0f}%")
        return "  ·  ".join(parts) if parts else ""

    def trend_summary(self, pet):
        if len(self.cpu_hist) < 4:
            return "Still gathering data…"
        cpu_d = self.cpu_hist[-1] - self.cpu_hist[-4]
        ram_d = self.ram_hist[-1] - self.ram_hist[-4]
        arrow = lambda d: "↑" if d > 5 else "↓" if d < -5 else "→"
        return (
            f"Trends: CPU {arrow(cpu_d)} RAM {arrow(ram_d)} · "
            f"hog {pet.top_cpu_name} · RAM hog {self.top_ram_name}"
        )


# ═══════════════════════════════════════════════════════════════
#  ACTIVITY MONITOR
# ═══════════════════════════════════════════════════════════════
class ActivityMonitor:
    def __init__(self):
        self.key_count = 0
        self.mouse_count = 0
        self.lock = threading.Lock()
        self.last_activity = time.time()
        self.started = False
        if HAS_PYNPUT:
            try:
                kl = pynput_keyboard.Listener(on_press=self._k)
                ml = pynput_mouse.Listener(on_move=self._mm, on_click=self._mc)
                kl.daemon = ml.daemon = True
                kl.start()
                ml.start()
                self.started = True
            except Exception:
                pass

    def _k(self, _):
        with self.lock:
            self.key_count += 1
            self.last_activity = time.time()

    def _mm(self, *_):
        with self.lock:
            self.mouse_count += 1
            self.last_activity = time.time()

    def _mc(self, *_):
        with self.lock:
            self.mouse_count += 2
            self.last_activity = time.time()

    def pop(self):
        with self.lock:
            k, m = self.key_count, self.mouse_count
            self.key_count = self.mouse_count = 0
            return k, m, time.time() - self.last_activity


class QuitHotkey:
    """Global shortcut to quit: Super+C (Ctrl+Shift+C fallback)."""

    def __init__(self, callback):
        self._callback = callback
        self._listener = None
        if not HAS_PYNPUT:
            return
        try:
            self._listener = pynput_keyboard.GlobalHotKeys({
                "<cmd>+c": self._fire,
                "<ctrl>+<shift>+c": self._fire,
            })
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            self._listener = None

    def _fire(self):
        QTimer.singleShot(0, self._callback)

    def stop(self):
        if self._listener is None:
            return
        try:
            self._listener.stop()
        except Exception:
            pass
        self._listener = None


# ═══════════════════════════════════════════════════════════════
#  PET STATS
# ═══════════════════════════════════════════════════════════════
class CatStats:
    def __init__(self):
        self.name = "Shadow"
        self.level = 1
        self.xp = 0
        self.xp_next = 40
        self.happiness = 80
        self.hunger = 30
        self.energy = 90
        self.affection = 20
        self.times_fed = 0
        self.times_petted = 0
        self.times_talked = 0
        self.times_played = 0
        self.uptime_min = 0
        self._load()

    def _load(self):
        if SAVE_PATH.exists():
            try:
                d = json.loads(SAVE_PATH.read_text())
                for k, v in d.items():
                    if hasattr(self, k):
                        setattr(self, k, v)
            except Exception:
                pass

    def save(self):
        try:
            d = {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
            SAVE_PATH.write_text(json.dumps(d, indent=2))
        except Exception:
            pass

    def _c(self):
        for a in ("happiness", "hunger", "energy", "affection"):
            setattr(self, a, max(0, min(100, getattr(self, a))))

    def gain_xp(self, amt):
        self.xp += amt
        lv = False
        while self.xp >= self.xp_next:
            self.xp -= self.xp_next
            self.level += 1
            self.xp_next = int(self.xp_next * 1.35)
            lv = True
        return lv

    def feed(self):
        self.hunger = max(0, self.hunger - 30)
        self.happiness = min(100, self.happiness + 10)
        self.times_fed += 1
        self._c()
        return self.gain_xp(8)

    def pet(self):
        self.happiness = min(100, self.happiness + 6)
        self.affection = min(100, self.affection + 3)
        self.times_petted += 1
        self._c()
        return self.gain_xp(3)

    def play(self):
        self.happiness = min(100, self.happiness + 15)
        self.energy = max(0, self.energy - 8)
        self.times_played += 1
        self._c()
        return self.gain_xp(10)

    def talk(self):
        self.happiness = min(100, self.happiness + 4)
        self.affection = min(100, self.affection + 1)
        self.times_talked += 1
        self._c()
        return self.gain_xp(4)

    def decay(self):
        self.hunger = min(100, self.hunger + 0.12)
        self.energy = max(0, self.energy - 0.06)
        self._c()

    def rest(self):
        self.energy = min(100, self.energy + 0.5)
        self._c()


# ═══════════════════════════════════════════════════════════════
#  DIALOGS
# ═══════════════════════════════════════════════════════════════
class TopProcsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Top Processes")
        self.setMinimumSize(480, 400)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("CPU:"))
        self.cpu_list = QListWidget()
        self.cpu_list.setStyleSheet("font-family:monospace;font-size:11px;")
        lay.addWidget(self.cpu_list)
        lay.addWidget(QLabel("RAM:"))
        self.ram_list = QListWidget()
        self.ram_list.setStyleSheet("font-family:monospace;font-size:11px;")
        lay.addWidget(self.ram_list)
        row = QHBoxLayout()
        rb = QPushButton("Refresh")
        rb.clicked.connect(self.refresh)
        kb = QPushButton("Kill Selected")
        kb.clicked.connect(self.kill_sel)
        row.addWidget(rb)
        row.addWidget(kb)
        lay.addLayout(row)
        self.refresh()

    def refresh(self):
        for p in psutil.process_iter():
            try:
                p.cpu_percent(None)
            except Exception:
                pass
        QTimer.singleShot(300, self._fill)

    def _fill(self):
        by_cpu, by_ram = get_top_procs(8)
        self.cpu_list.clear()
        for p in by_cpu:
            self.cpu_list.addItem(
                f'{p["pid"]:>6}  {p["name"]:<20} {p.get("cpu_percent", 0):5.1f}% CPU')
        self.ram_list.clear()
        for p in by_ram:
            self.ram_list.addItem(
                f'{p["pid"]:>6}  {p["name"]:<20} {p.get("memory_percent", 0):5.1f}% RAM')

    def kill_sel(self):
        item = self.cpu_list.currentItem()
        if not item:
            return
        try:
            pid = int(item.text().split()[0])
            psutil.Process(pid).terminate()
            QTimer.singleShot(500, self.refresh)
        except Exception:
            pass


class StatusDialog(QDialog):
    def __init__(self, stats, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{stats.name} — Status")
        self.setMinimumWidth(300)
        lay = QVBoxLayout(self)
        info = QGroupBox(f"{stats.name}  Lv.{stats.level}")
        gl = QGridLayout(info)
        bars = [
            ("Happiness", stats.happiness, 100, "#FF69B4"),
            ("Hunger", stats.hunger, 100, "#FF8C00"),
            ("Energy", stats.energy, 100, "#40CC40"),
            ("Affection", stats.affection, 100, "#FF6090"),
            ("XP", stats.xp, stats.xp_next, "#4488FF"),
        ]
        for i, (lbl, val, mx, col) in enumerate(bars):
            gl.addWidget(QLabel(lbl + ":"), i, 0)
            bar = QProgressBar()
            bar.setRange(0, int(mx))
            bar.setValue(int(val))
            bar.setStyleSheet(f"QProgressBar::chunk{{background:{col};}}")
            gl.addWidget(bar, i, 1)
        lay.addWidget(info)
        hist = QGroupBox("Lifetime")
        hl = QGridLayout(hist)
        hl.addWidget(QLabel(f"Fed: {stats.times_fed}"), 0, 0)
        hl.addWidget(QLabel(f"Petted: {stats.times_petted}"), 0, 1)
        hl.addWidget(QLabel(f"Talked: {stats.times_talked}"), 1, 0)
        hl.addWidget(QLabel(f"Played: {stats.times_played}"), 1, 1)
        hl.addWidget(QLabel(f"Uptime: {stats.uptime_min}m"), 2, 0)
        lay.addWidget(hist)


PANEL_STYLE = f"""
    QWidget#CatPanel {{
        background: {UI['bg']};
        border: 1px solid {UI['rule']};
        border-radius: 10px;
    }}
    QLabel {{ color: {UI['text']}; font-size: 12px; }}
    QFrame#header_bar {{
        background: transparent;
        border-bottom: 1px solid {UI['rule']};
    }}
    QLabel#header {{
        font-size: 14px; font-weight: 700; color: {UI['heading']};
        padding: 2px 0; background: transparent;
    }}
    QLabel#subtitle {{ color: {UI['muted']}; font-size: 11px; }}
    QLabel#chip {{
        background: {UI['surface']}; color: {UI['text']};
        border: 1px solid {UI['rule']}; border-radius: 6px;
        padding: 3px 8px; font-size: 10px; font-weight: 600;
    }}
    QLabel#chip_warn {{
        background: {UI['surface']}; color: {UI['accent']};
        border: 1px solid {UI['accent']}; border-radius: 6px;
        padding: 3px 8px; font-size: 10px; font-weight: 600;
    }}
    QFrame#insight_card {{
        background: {UI['surface']};
        border: 1px solid {UI['rule']};
        border-left: 3px solid {UI['link']};
        border-radius: 8px;
    }}
    QLabel#section {{
        color: {UI['muted']}; font-size: 10px; font-weight: 700;
        letter-spacing: 0.5px; padding-top: 4px;
    }}
    QPushButton {{
        background: {UI['surface']}; color: {UI['heading']};
        border: 1px solid {UI['rule']}; border-radius: 8px;
        padding: 8px 12px; font-size: 11px; font-weight: 500;
    }}
    QPushButton:hover {{ border-color: {UI['ghost']}; }}
    QPushButton:pressed {{ background: {UI['inset']}; }}
    QPushButton#close_btn {{
        background: transparent; color: {UI['muted']};
        border: 1px solid {UI['rule']}; border-radius: 6px;
        padding: 0; font-size: 14px;
        min-width: 24px; max-width: 24px; min-height: 24px; max-height: 24px;
    }}
    QPushButton#close_btn:hover {{ color: {UI['heading']}; border-color: {UI['ghost']}; }}
    QPushButton[btn="primary"], QPushButton[btn="accent"] {{
        background: {UI['heading']}; color: {UI['bg']};
        border: 1px solid {UI['heading']}; font-weight: 600;
    }}
    QPushButton[btn="primary"]:hover, QPushButton[btn="accent"]:hover {{
        background: {UI['text']}; border-color: {UI['text']};
    }}
    QPushButton[btn="ghost"] {{
        background: transparent; color: {UI['muted']};
    }}
    QPushButton[btn="ghost"]:hover {{
        color: {UI['heading']}; background: {UI['surface']};
    }}
    QPushButton[btn="danger"] {{
        background: transparent; color: {UI['bad']};
        border-color: {UI['bad']};
    }}
    QPushButton[btn="toggle"]:checked {{
        background: {UI['surface']}; border-color: {UI['good']};
        color: {UI['good']};
    }}
    QProgressBar {{
        background: {UI['inset']}; border: none; border-radius: 4px;
        height: 10px; text-align: center; color: {UI['muted']}; font-size: 9px;
    }}
    QLineEdit#cmd, QTextEdit#notes, QLineEdit {{
        background: {UI['inset']}; color: {UI['text']};
        border: 1px solid {UI['border']}; border-radius: 8px;
        padding: 8px 10px; font-size: 12px;
        selection-background-color: {UI['surface']};
    }}
    QLineEdit#cmd:focus, QTextEdit#notes:focus {{ border-color: {UI['link']}; }}
    QTabWidget::pane {{
        border: 1px solid {UI['rule']}; border-radius: 8px;
        background: {UI['surface']}; top: -1px;
    }}
    QTabBar::tab {{
        background: {UI['bg']}; color: {UI['muted']};
        padding: 8px 14px; margin-right: 2px;
        border-top-left-radius: 6px; border-top-right-radius: 6px;
        font-weight: 600; font-size: 11px;
    }}
    QTabBar::tab:selected {{
        background: {UI['surface']}; color: {UI['heading']};
        border-bottom: 2px solid {UI['accent']};
    }}
    QTabBar::tab:hover:!selected {{ color: {UI['text']}; }}
    QGroupBox {{
        color: {UI['muted']}; border: 1px solid {UI['rule']};
        border-radius: 8px; margin-top: 8px; padding-top: 14px;
        font-weight: 600; font-size: 11px;
    }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
    QListWidget {{
        background: {UI['inset']}; color: {UI['text']};
        border: 1px solid {UI['border']}; border-radius: 8px;
        font-size: 10px; padding: 2px;
    }}
    QListWidget::item {{ padding: 5px 6px; border-radius: 4px; }}
    QListWidget::item:hover {{ background: {UI['surface']}; }}
    QListWidget::item:selected {{ background: {UI['border']}; color: {UI['heading']}; }}
    QSlider::groove:horizontal {{
        height: 6px; background: {UI['inset']}; border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {UI['heading']}; width: 14px; margin: -4px 0;
        border-radius: 7px; border: 1px solid {UI['rule']};
    }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{ background: {UI['bg']}; width: 8px; }}
    QScrollBar::handle:vertical {{
        background: #484848; border-radius: 4px; min-height: 20px;
    }}
    QScrollBar::handle:vertical:hover {{ background: #626262; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""


def _panel_btn(text, fn, kind="ghost"):
    b = QPushButton(text)
    b.setProperty("btn", kind)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(fn)
    return b


def _repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


class CatPanel(QWidget):
    """Everything lives here — left-click the cat to open."""

    def __init__(self, pet):
        super().__init__(
            pet,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint,
        )
        self.pet = pet
        self.setObjectName("CatPanel")
        self.setFixedWidth(PANEL_WIDTH)
        self._apply_max_height()
        self.setStyleSheet(PANEL_STYLE)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating, False)
        self.setAttribute(Qt.WA_DeleteOnClose, False)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)

        header_bar = QFrame()
        header_bar.setObjectName("header_bar")
        hb = QHBoxLayout(header_bar)
        hb.setContentsMargins(0, 0, 0, 8)
        hb.setSpacing(6)
        self.header = QLabel("Desktop Cat")
        self.header.setObjectName("header")
        hb.addWidget(self.header, 1)
        close_btn = QPushButton("×")
        close_btn.setObjectName("close_btn")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        hb.addWidget(close_btn, 0, Qt.AlignVCenter)
        lay.addWidget(header_bar)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chip_cpu = QLabel()
        self.chip_cpu.setObjectName("chip")
        self.chip_ram = QLabel()
        self.chip_ram.setObjectName("chip")
        self.chip_extra = QLabel()
        self.chip_extra.setObjectName("chip")
        for c in (self.chip_cpu, self.chip_ram, self.chip_extra):
            chips.addWidget(c)
        chips.addStretch()
        lay.addLayout(chips)

        self.cmd = QLineEdit()
        self.cmd.setObjectName("cmd")
        self.cmd.setPlaceholderText("command…  (help)")
        self.cmd.returnPressed.connect(self._run_cmd)
        lay.addWidget(self.cmd)

        self.tabs = QTabWidget()
        self.tabs.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        lay.addWidget(self.tabs, 1)

        # ── Dashboard ──
        dash_scroll = QScrollArea()
        dash_scroll.setWidgetResizable(True)
        dash = QWidget()
        dl = QVBoxLayout(dash)
        dl.setSpacing(8)

        self.insight_card = QFrame()
        self.insight_card.setObjectName("insight_card")
        cl = QVBoxLayout(self.insight_card)
        self.insight = QLabel()
        self.insight.setWordWrap(True)
        cl.addWidget(self.insight)
        dl.addWidget(self.insight_card)

        self.extra = QLabel()
        self.extra.setObjectName("subtitle")
        self.extra.setWordWrap(True)
        dl.addWidget(self.extra)

        stats = QGroupBox("Live Stats")
        gl = QGridLayout(stats)
        gl.setSpacing(8)
        self.bars = {}
        self.stat_labels = {}
        for i, key in enumerate(("cpu", "ram", "temp", "disk", "battery")):
            lbl = QLabel(key.upper())
            gl.addWidget(lbl, i, 0)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(True)
            gl.addWidget(bar, i, 1)
            self.bars[key] = bar
            self.stat_labels[key] = lbl
        dl.addWidget(stats)

        self.hog = QLabel()
        self.hog.setObjectName("chip_warn")
        dl.addWidget(self.hog)
        self.ram_hog = QLabel()
        self.ram_hog.setObjectName("chip_warn")
        dl.addWidget(self.ram_hog)
        self.timer_lbl = QLabel()
        self.timer_lbl.setObjectName("subtitle")
        dl.addWidget(self.timer_lbl)

        qa_lbl = QLabel("Actions")
        qa_lbl.setObjectName("section")
        dl.addWidget(qa_lbl)
        dl.addWidget(self._btn_grid([
            ("Copy report", pet.copy_system_report, "ghost"),
            ("Kill CPU", pet.kill_top_cpu, "danger"),
            ("Media", pet.toggle_media, "ghost"),
            ("Processes", pet.open_top_procs, "ghost"),
            ("Focus 25m", lambda: pet.start_focus(25, "focus"), "primary"),
            ("Insight", pet.show_insight, "ghost"),
            ("Lock", pet.lock_session, "ghost"),
            ("Mute", pet.toggle_mute_audio, "ghost"),
            ("Kill RAM", pet.kill_top_ram, "danger"),
        ]))
        dl.addStretch()
        dash_scroll.setWidget(dash)
        self.tabs.addTab(dash_scroll, "Dash")

        # ── Tools ──
        tools_scroll = QScrollArea()
        tools_scroll.setWidgetResizable(True)
        ext = QWidget()
        el = QVBoxLayout(ext)
        el.setSpacing(8)

        self.dnd_btn = _panel_btn("DND off", pet.toggle_dnd, "ghost")
        el.addWidget(self.dnd_btn)

        self.weather_lbl = QLabel("Weather…")
        self.weather_lbl.setWordWrap(True)
        el.addWidget(self.weather_lbl)
        el.addWidget(_panel_btn("Refresh weather", pet.refresh_weather, "ghost"))

        self.gpu_lbl = QLabel()
        self.wifi_lbl = QLabel()
        el.addWidget(self.gpu_lbl)
        el.addWidget(self.wifi_lbl)

        vol_lbl = QLabel("Volume")
        vol_lbl.setObjectName("section")
        el.addWidget(vol_lbl)
        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.valueChanged.connect(pet.set_volume_pct)
        el.addWidget(self.vol_slider)

        brit = QHBoxLayout()
        brit.addWidget(_panel_btn("Brighter", pet.brightness_up, "ghost"))
        brit.addWidget(_panel_btn("Dimmer", pet.brightness_down, "ghost"))
        self.bright_lbl = QLabel()
        self.bright_lbl.setObjectName("subtitle")
        brit.addWidget(self.bright_lbl)
        el.addLayout(brit)

        watch_lbl = QLabel("Process watch")
        watch_lbl.setObjectName("section")
        el.addWidget(watch_lbl)
        wr = QHBoxLayout()
        self.watch_in = QLineEdit()
        self.watch_in.setPlaceholderText("process name…")
        wr.addWidget(self.watch_in)
        wr.addWidget(_panel_btn("Add", self._add_watch, "primary"))
        el.addLayout(wr)
        self.watch_lbl = QLabel()
        self.watch_lbl.setObjectName("subtitle")
        self.watch_lbl.setWordWrap(True)
        el.addWidget(self.watch_lbl)

        el.addWidget(self._btn_grid([
            ("Suspend", pet.suspend_pc, "ghost"),
            ("WiFi", pet.show_wifi, "ghost"),
            ("GPU", pet.show_gpu, "ghost"),
        ]))
        el.addStretch()
        tools_scroll.setWidget(ext)
        self.tabs.addTab(tools_scroll, "Tools")

        # ── Clipboard ──
        clip_scroll = QScrollArea()
        clip_scroll.setWidgetResizable(True)
        clip = QWidget()
        cl = QVBoxLayout(clip)
        cl.setSpacing(8)
        clip_hint = QLabel("Click to copy back to clipboard")
        clip_hint.setObjectName("subtitle")
        cl.addWidget(clip_hint)
        self.clip_list = QListWidget()
        self.clip_list.itemClicked.connect(self._paste_clip)
        cl.addWidget(self.clip_list, 1)
        cl.addStretch()
        clip_scroll.setWidget(clip)
        self.tabs.addTab(clip_scroll, "Clipboard")

        # ── Notes ──
        self.notes_edit = QTextEdit()
        self.notes_edit.setObjectName("notes")
        self.notes_edit.setPlaceholderText("Notes…")
        try:
            if NOTES_PATH.exists():
                self.notes_edit.setPlainText(NOTES_PATH.read_text())
        except Exception:
            pass
        self.notes_edit.textChanged.connect(self._schedule_notes_save)
        self.tabs.addTab(self.notes_edit, "Notes")

        # ── More (former right-click menu) ──
        more_scroll = QScrollArea()
        more_scroll.setWidgetResizable(True)
        more = QWidget()
        ml = QVBoxLayout(more)
        ml.setSpacing(6)

        def _section(title):
            lb = QLabel(title)
            lb.setObjectName("section")
            ml.addWidget(lb)

        _section("Focus")
        ml.addWidget(self._btn_grid([
            ("25 min", lambda: pet.start_focus(25, "focus"), "primary"),
            ("5 min break", lambda: pet.start_focus(5, "break"), "ghost"),
            ("Custom", pet.open_custom_focus, "ghost"),
            ("Stop", pet.stop_focus, "ghost"),
        ]))

        _section("Launch")
        ml.addWidget(self._btn_grid([
            ("Terminal", launch_terminal, "ghost"),
            ("Files", launch_files, "ghost"),
            ("Browser", launch_browser, "ghost"),
        ]))

        _section("Cat")
        ml.addWidget(self._btn_grid([
            ("Talk", pet.open_talk, "ghost"),
            ("Feed", pet.feed, "ghost"),
            ("Status", pet.open_status, "ghost"),
            ("Rename", pet.rename, "ghost"),
            ("Size", pet.open_size, "ghost"),
            ("Reset pos", pet.reset_position, "ghost"),
        ]))

        _section("Settings")
        toggles = QHBoxLayout()
        self.hud_btn = QPushButton("HUD")
        self.hud_btn.setProperty("btn", "toggle")
        self.hud_btn.setCheckable(True)
        self.hud_btn.toggled.connect(lambda v: pet._set_util("hud", v))
        self.alert_btn = QPushButton("Alerts")
        self.alert_btn.setProperty("btn", "toggle")
        self.alert_btn.setCheckable(True)
        self.alert_btn.toggled.connect(lambda v: pet._set_util("alerts", v))
        toggles.addWidget(self.hud_btn)
        toggles.addWidget(self.alert_btn)
        ml.addLayout(toggles)
        ml.addWidget(self._btn_grid([
            ("Switch edge", pet._switch_edge, "ghost"),
            ("Reminder", pet.open_reminder, "ghost"),
        ]))

        ml.addWidget(_panel_btn("Quit", pet.shutdown, "danger"))
        ml.addStretch()
        more_scroll.setWidget(more)
        self.tabs.addTab(more_scroll, "More")

        self._notes_timer = QTimer(self)
        self._notes_timer.setSingleShot(True)
        self._notes_timer.timeout.connect(self._save_notes)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)

    def _btn_grid(self, specs):
        """2-column button grid from (label, callback, kind) tuples."""
        w = QWidget()
        g = QGridLayout(w)
        g.setSpacing(6)
        for i, (label, fn, kind) in enumerate(specs):
            g.addWidget(_panel_btn(label, fn, kind), i // 2, i % 2)
        return w

    def _apply_max_height(self):
        area = work_area()
        self.setMaximumHeight(min(PANEL_MAX_HEIGHT, area.height() - 48))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(e)

    def _run_cmd(self):
        text = self.cmd.text().strip()
        if text:
            self.pet.exec_command(text)
        self.cmd.clear()

    def _schedule_notes_save(self):
        self._notes_timer.start(600)

    def _save_notes(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            NOTES_PATH.write_text(self.notes_edit.toPlainText())
        except Exception:
            pass

    def _paste_clip(self, item):
        idx = self.clip_list.row(item)
        hist = self.pet.clipboard.history
        if 0 <= idx < len(hist):
            self.pet.paste_clip(hist[idx])

    def _add_watch(self):
        name = self.watch_in.text().strip()
        if name:
            self.pet.add_process_watch(name)
            self.watch_in.clear()

    def refresh(self):
        p = self.pet
        b = p.brain
        dnd = p.util.get("dnd", False)
        mode = " · DND" if dnd else ""
        self.header.setText(f"{p.stats.name}{mode}")
        self.chip_cpu.setText(f"CPU {p.cpu:.0f}%")
        self.chip_ram.setText(f"RAM {p.ram:.0f}%")
        chip3 = b.detail_line() or (f"Lv.{p.stats.level}" if not p.focus_active else "")
        if p.focus_active:
            mm, ss = divmod(max(0, p.focus_secs), 60)
            label = "Focus" if p.focus_mode == "focus" else "Break"
            chip3 = f"{label} {mm:02d}:{ss:02d}"
        self.chip_extra.setText(chip3[:28] if chip3 else "—")
        cpu_hi = p.cpu >= p.util.get("cpu_alert", 90) - 15
        ram_hi = p.ram >= p.util.get("ram_alert", 92) - 15
        self.chip_cpu.setObjectName("chip_warn" if cpu_hi else "chip")
        self.chip_ram.setObjectName("chip_warn" if ram_hi else "chip")
        _repolish(self.chip_cpu)
        _repolish(self.chip_ram)

        extra = b.detail_line()
        if extra:
            self.extra.setText(extra)
            self.extra.show()
        else:
            self.extra.hide()

        lvl = b.insight_level
        accent = {
            "ok": UI["good"], "warn": UI["accent"], "info": UI["link"],
        }.get(lvl, UI["text"])
        self.insight.setStyleSheet(
            f"color: {UI['text']}; font-size: 12px; padding: 6px;")
        self.insight_card.setStyleSheet(
            f"QFrame#insight_card {{ background: {UI['surface']}; "
            f"border-radius: 8px; border: 1px solid {UI['rule']}; "
            f"border-left: 3px solid {accent}; }}")
        self.insight.setText(b.insight)

        self._set_bar("cpu", p.cpu, p.util.get("cpu_alert", 90))
        self._set_bar("ram", p.ram, p.util.get("ram_alert", 92))
        self._set_bar("temp", p.temp or 0, p.util.get("temp_alert", 85),
                      visible=p.temp is not None, suffix="°C")
        self._set_bar("disk", p.disk or 0, p.util.get("disk_alert", 90),
                      visible=p.disk is not None)
        bat_vis = p.battery is not None
        self._set_bar("battery", p.battery or 0, p.util.get("battery_alert", 15),
                      visible=bat_vis, invert=True)

        if p.top_cpu_pct > 1:
            self.hog.setText(f"CPU hog: {p.top_cpu_name}  ({p.top_cpu_pct:.0f}%)")
            self.hog.show()
        else:
            self.hog.hide()
        if b.top_ram_pct > 1:
            self.ram_hog.setText(f"RAM hog: {b.top_ram_name}  ({b.top_ram_pct:.0f}%)")
            self.ram_hog.show()
        else:
            self.ram_hog.hide()
        if p.focus_active:
            mm, ss = divmod(max(0, p.focus_secs), 60)
            label = "Focus" if p.focus_mode == "focus" else "Break"
            self.timer_lbl.setText(f"{label}  {mm:02d}:{ss:02d}")
            self.timer_lbl.show()
        else:
            self.timer_lbl.hide()

        self.dnd_btn.setText(f"DND {'on' if dnd else 'off'}")
        self.dnd_btn.setProperty("btn", "danger" if dnd else "ghost")
        _repolish(self.dnd_btn)
        self.hud_btn.blockSignals(True)
        self.hud_btn.setChecked(p.util.get("hud", False))
        self.hud_btn.blockSignals(False)
        self.alert_btn.blockSignals(True)
        self.alert_btn.setChecked(p.util.get("alerts", True))
        self.alert_btn.blockSignals(False)
        self.weather_lbl.setText(b.weather or "Weather unavailable")
        if b.gpu_line:
            self.gpu_lbl.setText(b.gpu_line)
            self.gpu_lbl.show()
        else:
            self.gpu_lbl.hide()
        if b.wifi_line:
            self.wifi_lbl.setText(b.wifi_line)
            self.wifi_lbl.show()
        else:
            self.wifi_lbl.hide()
        if b.volume is not None:
            self.vol_slider.blockSignals(True)
            self.vol_slider.setValue(b.volume)
            self.vol_slider.blockSignals(False)
        if b.brightness is not None:
            self.bright_lbl.setText(f"Brightness {b.brightness}%")

        hist = p.clipboard.history
        self.clip_list.clear()
        if hist:
            for item in hist:
                self.clip_list.addItem(item)
        else:
            empty = QListWidgetItem("(empty)")
            empty.setFlags(Qt.NoItemFlags)
            empty.setForeground(QBrush(QColor(UI["ghost"])))
            self.clip_list.addItem(empty)

        watches = p.util.get("process_watch", [])
        self.watch_lbl.setText(
            "Watching: " + ", ".join(watches) if watches else "No watches set")

    def _set_bar(self, key, val, alert_at, visible=True, suffix="%", invert=False):
        bar = self.bars[key]
        lbl = self.stat_labels[key]
        bar.setVisible(visible)
        lbl.setVisible(visible)
        if not visible:
            return
        pct = max(0, min(100, int(val)))
        if invert:
            bar.setValue(pct)
            bar.setFormat(f"{pct:.0f}{suffix}")
            warn = val <= alert_at
        else:
            bar.setValue(pct)
            bar.setFormat(f"{pct:.0f}{suffix}")
            warn = val >= alert_at
        if warn:
            chunk = UI["bad"]
        elif (not invert and val >= alert_at * 0.75) or (
                invert and val <= alert_at * 1.25):
            chunk = UI["accent"]
        else:
            chunk = UI["good"]
        bar.setStyleSheet(
            f"QProgressBar::chunk {{ background: {chunk}; border-radius: 4px; }}"
            f"QProgressBar {{ background: {UI['inset']}; border-radius: 4px; }}")

    def show_near_pet(self):
        self._apply_max_height()
        self.refresh()
        self.adjustSize()
        area = work_area()
        geo = self.pet.frameGeometry()
        edge = self.pet.util.get("edge", "right")
        if edge == "left":
            x = geo.right() + 10
            if x + self.width() > area.x() + area.width():
                x = geo.x() - self.width() - 10
        else:
            x = geo.x() - self.width() - 10
            if x < area.x():
                x = geo.right() + 10
        y = max(area.y(), min(geo.y(), area.y() + area.height() - self.height()))
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        apply_overlay_props(self)
        if self.pet._workspace:
            self.pet._workspace.sync(force=True)
        self._timer.start(1500)

    def showEvent(self, e):
        super().showEvent(e)
        apply_overlay_props(self)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)


class SizeDialog(QDialog):
    def __init__(self, current_scale, callback, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cat Size")
        self.callback = callback
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Drag to resize your cat:"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(MIN_SCALE * 100), int(MAX_SCALE * 100))
        self.slider.setValue(int(current_scale * 100))
        self.slider.valueChanged.connect(self._changed)
        lay.addWidget(self.slider)
        self.label = QLabel(f"Size: {current_scale:.1f}x")
        self.label.setStyleSheet("font-size:14px; font-weight:bold;")
        lay.addWidget(self.label)
        row = QHBoxLayout()
        for txt, val in [("Tiny", 0.4), ("Small", 0.7), ("Normal", 1.0),
                         ("Big", 1.6), ("Chonker", 2.2), ("MEGA", 3.2)]:
            b = QPushButton(txt)
            b.clicked.connect(lambda _, v=val: self._set(v))
            row.addWidget(b)
        lay.addLayout(row)

    def _changed(self, v):
        s = v / 100.0
        self.label.setText(f"Size: {s:.1f}x")
        self.callback(s)

    def _set(self, v):
        self.slider.setValue(int(v * 100))


# ═══════════════════════════════════════════════════════════════
#  FISH TREAT
# ═══════════════════════════════════════════════════════════════
class TreatIcon(QWidget):
    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(56, 40)
        self._home = QPoint()
        self._drag_start = QPoint()
        self._dragging = False
        self.reposition()
        self.show()

    def reposition(self):
        area = work_area()
        self._home = QPoint(
            area.x() + area.width() - self.width() - 20,
            area.y() + area.height() - self.height() - 14,
        )
        if not self._dragging:
            self.move(self._home)

    def _reset(self):
        self._dragging = False
        self.reposition()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        # fish shadow
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(0, 0, 0, 20)))
        p.drawEllipse(QPointF(26, 22), 18, 6)

        # fish body
        body = QPainterPath()
        body.moveTo(10, 18)
        body.cubicTo(14, 6, 36, 6, 40, 18)
        body.cubicTo(36, 30, 14, 30, 10, 18)
        p.setPen(QPen(QColor(30, 70, 110), 1.8))
        p.setBrush(QBrush(QColor(90, 155, 210)))
        p.drawPath(body)

        # scales shimmer
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(120, 180, 235, 80)))
        p.drawEllipse(QPointF(22, 14), 8, 4)
        p.drawEllipse(QPointF(28, 20), 6, 3)

        # tail fin
        tail = QPainterPath()
        tail.moveTo(10, 18)
        tail.lineTo(1, 9)
        tail.cubicTo(3, 15, 3, 21, 1, 27)
        tail.closeSubpath()
        p.setPen(QPen(QColor(30, 70, 110), 1.5))
        p.setBrush(QBrush(QColor(70, 135, 190)))
        p.drawPath(tail)

        # dorsal fin
        dfin = QPainterPath()
        dfin.moveTo(20, 10)
        dfin.cubicTo(22, 4, 30, 4, 32, 10)
        p.setBrush(QBrush(QColor(80, 145, 200)))
        p.drawPath(dfin)

        # eye
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(255, 255, 255, 220)))
        p.drawEllipse(QPointF(35, 15), 3, 3)
        p.setBrush(QBrush(QColor(15, 15, 15)))
        p.drawEllipse(QPointF(35.5, 15), 1.5, 1.5)

        # belly highlight
        p.setBrush(QBrush(QColor(170, 210, 240, 90)))
        p.drawEllipse(QPointF(25, 22), 10, 4)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_start = e.globalPos() - self.pos()

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self.move(e.globalPos() - self._drag_start)

    def mouseReleaseEvent(self, _):
        treat_global = QRect(self.mapToGlobal(QPoint(0, 0)), self.size())
        if treat_global.intersects(self.pet.hit_rect_global()):
            self.pet.feed()
        self._reset()


# Cat drawing lives in cat_design.py — CatDraw, make_tray_icon

# ═══════════════════════════════════════════════════════════════
#  MAIN PET WIDGET
# ═══════════════════════════════════════════════════════════════
class Pet(QWidget):
    S_IDLE = "idle"
    S_WALK = "walk"
    S_HAPPY = "happy"
    S_STRESSED = "stressed"
    S_SLEEPY = "sleepy"
    S_SLEEP = "sleep"
    S_SIT = "sit"
    S_PETTED = "petted"
    S_PLAYING = "playing"
    S_EATING = "eating"
    S_ALERT = "alert"
    S_TALK = "talk"
    S_GROOM = "groom"
    S_STRETCH = "stretch"
    S_POUNCE = "pounce"

    def __init__(self):
        super().__init__()

        # Frameless always-on-top — no X11Bypass (breaks mouse input on XWayland)
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setStyleSheet("background:transparent;")

        self.scale = DEFAULT_SCALE
        self._saved_x = None
        self._saved_y = None
        self.treat = None
        self.tray = None
        self.panel = None
        self._last_area = None
        self.util = dict(DEFAULT_UTIL)
        self._alert_times = {}
        self._press_global = QPoint()
        self._maybe_drag = False
        self._load_settings()
        self._apply_size()

        self.screen_rect = work_area()
        self._place_sidebar()

        # state
        self.state = self.S_SIT
        self.facing = 1
        self.frame = 0
        self.idle_ticks = 0
        self.dragging = False
        self.drag_offset = QPoint()
        self.hover = False

        # animation
        self.tail_phase = 0.0
        self.tail_moving = False
        self.tail_move_timer = random.randint(120, 280)
        self.breath_phase = 0.0
        self.blink_timer = random.randint(40, 120)
        self.blinking = False
        self.ear_twitch = 0.0
        self.ear_twitch_timer = random.randint(60, 180)
        self.head_tilt = 0.0
        self.purring = False

        self.transient_timer = 0
        self.talk_text = ""
        self.click_times: list[float] = []

        # system
        self.cpu = 0.0
        self.ram = 0.0
        self.temp = None
        self.disk = None
        self.battery = None
        self.battery_plug = None
        self.top_cpu_name = "—"
        self.top_cpu_pid = 0
        self.top_cpu_pct = 0.0

        self.stats = CatStats()
        self.brain = SystemBrain()
        self.clipboard = ClipboardTracker()
        self.watcher = ProcessWatcher()
        self.watcher.set_names(self.util.get("process_watch", []))
        self.activity = ActivityMonitor()
        self.recent_keys = 0
        self.recent_mouse = 0
        self.real_idle = 0.0

        # focus timer
        self.focus_active = False
        self.focus_mode = None
        self.focus_secs = 0
        self.focus_timer = QTimer(self)
        self.focus_timer.timeout.connect(self._focus_tick)

        if self.util.get("sidebar", True):
            self.facing = -1 if self.util.get("edge", "right") == "right" else 1

        # setup timers
        self._mk_timer(self._update_sys, 2000)
        self._mk_timer(self._update_tray_tooltip, 2000)
        self._mk_timer(self._sync_screen, 1500)
        self._workspace = WorkspaceFollower(self)
        self._mk_timer(self._follow_workspace, 350)
        self._mk_timer(self.stats.decay, 30000)
        self._mk_timer(self._save_settings, 45000)
        self._mk_timer(self.stats.save, 60000)
        self._mk_timer(self._uptime, 60000)

        self._anim = QTimer(self)
        self._anim.timeout.connect(self.tick)
        self._anim.start(TICK_MS)

        self._update_sys()
        app = QApplication.instance()
        if app:
            app.installEventFilter(self)
        self.show()
        QTimer.singleShot(400, lambda: self._workspace.sync(force=True))

    def showEvent(self, e):
        super().showEvent(e)
        apply_overlay_props(self)
        if self._workspace:
            self._workspace.sync(force=True)

    def _follow_workspace(self):
        if self._workspace:
            self._workspace.sync()

    def _mk_timer(self, fn, ms):
        t = QTimer(self)
        t.timeout.connect(fn)
        t.start(ms)
        return t

    def ground_line_y(self):
        """Y coordinate (in widget space) where cat paws touch the ground."""
        foot = SIDEBAR_FOOT_PAD if self.util.get("sidebar", True) else FOOT_PAD
        status = 0 if self.util.get("sidebar", True) and not self.util.get("hud", False) else STATUS_BAR_H
        return self.height() - foot - status

    def _sidebar_x(self):
        area = self.screen_rect
        if self.util.get("edge", "right") == "left":
            return area.x() + SIDEBAR_MARGIN
        return area.x() + area.width() - self.width() - SIDEBAR_MARGIN

    def _clamp_sidebar_y(self, y):
        area = self.screen_rect
        lo = area.y() + EDGE_MARGIN
        hi = area.y() + area.height() - self.height() - EDGE_MARGIN
        return max(lo, min(int(y), max(lo, hi)))

    def _place_sidebar(self):
        area = work_area()
        self.screen_rect = area
        x = self._sidebar_x()
        if self._saved_y is not None:
            y = self._clamp_sidebar_y(self._saved_y)
        else:
            y = area.y() + (area.height() - self.height()) // 2
        self.move(x, y)
        self.facing = -1 if self.util.get("edge", "right") == "right" else 1

    def _bubble_pad(self):
        if self.util.get("sidebar", True):
            return SIDEBAR_BUBBLE_PAD
        return BUBBLE_PAD

    def _apply_size(self):
        bp = self._bubble_pad()
        sidebar = self.util.get("sidebar", True)
        side = SIDEBAR_SIDE_PAD if sidebar else SIDE_PAD
        foot = SIDEBAR_FOOT_PAD if sidebar else FOOT_PAD
        status = 0 if sidebar and not self.util.get("hud", False) else STATUS_BAR_H
        w = int(CAT_LOGIC_W * self.scale) + side * 2
        h = int(CAT_LOGIC_H * self.scale) + bp + foot + status
        self.resize(max(80, w), max(72, h))

    def set_scale(self, s):
        self.scale = max(MIN_SCALE, min(MAX_SCALE, s))
        cy = self.y() + self.height() // 2
        self._apply_size()
        self.move(self._sidebar_x(), self._clamp_sidebar_y(cy - self.height() // 2))
        self._save_settings()
        self.update()

    def _load_settings(self):
        if SETTINGS_PATH.exists():
            try:
                d = json.loads(SETTINGS_PATH.read_text())
                self.scale = d.get("scale", DEFAULT_SCALE)
                if "sidebar_y" in d:
                    self._saved_y = int(d["sidebar_y"])
                elif "y" in d:
                    self._saved_y = int(d["y"])
                for k, v in d.get("util", {}).items():
                    if k in DEFAULT_UTIL:
                        self.util[k] = v
            except Exception:
                pass

    def _save_settings(self):
        try:
            SETTINGS_PATH.write_text(json.dumps({
                "scale": self.scale,
                "sidebar_y": self.y(),
                "util": self.util,
            }, indent=2))
        except Exception:
            pass

    def _sync_screen(self):
        area = work_area()
        if self._last_area and area == self._last_area:
            return
        self._last_area = area
        self.screen_rect = area
        self.move(self._sidebar_x(), self._clamp_sidebar_y(self.y()))
        if self._panel_is_visible():
            self._safe_panel().show_near_pet()

    def hit_rect_global(self):
        """Body hit box for feeding — center of widget, not full transparent bounds."""
        r = self.rect()
        margin_x = int(r.width() * 0.14)
        top = int(r.height() * 0.10)
        bottom = int(self.ground_line_y() + 6)
        local = QRect(margin_x, top, r.width() - margin_x * 2, bottom - top)
        return QRect(self.mapToGlobal(local.topLeft()), local.size())

    def reset_position(self):
        self._saved_y = None
        self._place_sidebar()
        self._save_settings()
        if self._panel_is_visible():
            self._safe_panel().show_near_pet()

    def _uptime(self):
        self.stats.uptime_min += 1

    def _safe_panel(self):
        p = self.panel
        if p is None:
            return None
        try:
            p.isVisible()
            return p
        except RuntimeError:
            self.panel = None
            return None

    def _panel_is_visible(self):
        p = self._safe_panel()
        return p is not None and p.isVisible()

    def _update_sys(self):
        self.cpu = psutil.cpu_percent(interval=None)
        self.ram = psutil.virtual_memory().percent
        self.temp = get_cpu_temp()
        self.disk = get_disk_usage()
        self.battery, self.battery_plug = get_battery()
        name, pid, pct = get_top_cpu_proc()
        self.top_cpu_name = name
        self.top_cpu_pid = pid
        self.top_cpu_pct = pct
        self.clipboard.poll()
        self.brain.tick(self)
        self._check_alerts()
        self._update_tray_tooltip()
        if self._panel_is_visible():
            self._safe_panel().refresh()
        self.update()

    def _status_line_short(self):
        parts = [f"CPU {self.cpu:.0f}%", f"RAM {self.ram:.0f}%"]
        if self.temp is not None:
            parts.append(f"{self.temp:.0f}°C")
        if self.disk is not None:
            parts.append(f"disk {self.disk:.0f}%")
        if self.battery is not None:
            plug = "plugged" if self.battery_plug else "battery"
            parts.append(f"{plug} {self.battery:.0f}%")
        return "  ".join(parts)

    def _build_system_report(self):
        lines = [
            f"Desktop Cat — {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
            self._status_line_short(),
            f"Top CPU: {self.top_cpu_name} (pid {self.top_cpu_pid}, {self.top_cpu_pct:.1f}%)",
            "",
        ]
        by_cpu, by_ram = get_top_procs(5)
        lines.append("Top CPU:")
        for p in by_cpu:
            lines.append(
                f"  {p['pid']:>6}  {p['name']:<18} {p.get('cpu_percent', 0):5.1f}%")
        lines.append("Top RAM:")
        for p in by_ram:
            lines.append(
                f"  {p['pid']:>6}  {p['name']:<18} {p.get('memory_percent', 0):5.1f}%")
        if self.focus_active:
            mm, ss = divmod(max(0, self.focus_secs), 60)
            label = "Focus" if self.focus_mode == "focus" else "Break"
            lines.append(f"\nTimer: {label} {mm:02d}:{ss:02d}")
        lines.append(f"\nInsight: {self.brain.insight}")
        det = self.brain.detail_line()
        if det:
            lines.append(det)
        lines.append(self.brain.trend_summary(self))
        return "\n".join(lines)

    def _update_tray_tooltip(self):
        if not self.tray:
            return
        tip = f"{self.stats.name} — {self._status_line_short()}"
        if self.brain.insight_level != "ok":
            tip += f"\n💡 {self.brain.insight}"
        if self.focus_active:
            mm, ss = divmod(max(0, self.focus_secs), 60)
            label = "Focus" if self.focus_mode == "focus" else "Break"
            tip += f"\n{label} {mm:02d}:{ss:02d}"
        self.tray.setToolTip(tip)

    def _check_alerts(self):
        if self.util.get("dnd", False) or not self.util.get("alerts", True):
            return
        now = time.time()
        cd = self.util.get("alert_cooldown", 300)

        def fire(key, condition, title, body, bubble=None):
            if not condition:
                return
            if now - self._alert_times.get(key, 0) < cd:
                return
            self._alert_times[key] = now
            notify(title, body)
            if bubble and self.state not in (self.S_TALK,):
                self.say_raw(bubble, 55)

        cpu_thr = self.util.get("cpu_alert", 90)
        ram_thr = self.util.get("ram_alert", 92)
        sustained = (
            len(self.brain.cpu_hist) >= 6
            and sum(self.brain.cpu_hist[-6:]) / 6 >= cpu_thr - 8
        )
        if sustained and self.cpu >= cpu_thr - 10:
            fire(
                "cpu_trend",
                True,
                "Sustained High CPU",
                f"CPU averaged high — {self.top_cpu_name}",
                self.brain.insight if self.brain.insight_level == "warn" else None,
            )
        if self.cpu >= cpu_thr:
            fire(
                "cpu",
                True,
                "High CPU",
                f"CPU {self.cpu:.0f}% — {self.top_cpu_name} ({self.top_cpu_pct:.0f}%)",
                f"CPU {self.cpu:.0f}%! {self.top_cpu_name} is hogging it.",
            )
        if self.ram >= ram_thr:
            fire(
                "ram",
                True,
                "High RAM",
                f"RAM {self.ram:.0f}%",
                f"RAM {self.ram:.0f}% — memory is tight!",
            )
        temp_thr = self.util.get("temp_alert", 85)
        if self.temp is not None and self.temp >= temp_thr:
            fire(
                "temp",
                True,
                "High Temperature",
                f"CPU {self.temp:.0f}°C",
                f"It's {self.temp:.0f}°C — running hot!",
            )
        disk_thr = self.util.get("disk_alert", 90)
        if self.disk is not None and self.disk >= disk_thr:
            fire(
                "disk",
                True,
                "Disk Almost Full",
                f"Root disk {self.disk:.0f}% used",
                f"Disk {self.disk:.0f}% full — clean up soon!",
            )
        bat_thr = self.util.get("battery_alert", 15)
        if (self.battery is not None and not self.battery_plug
                and self.battery <= bat_thr):
            fire(
                "battery",
                True,
                "Low Battery",
                f"Battery {self.battery:.0f}%",
                f"Battery {self.battery:.0f}% — plug in!",
            )

    def copy_system_report(self):
        QApplication.clipboard().setText(self._build_system_report())
        self.say_raw("System report copied!", 22)
        notify("Desktop Cat", "System report copied to clipboard")

    def kill_top_cpu(self):
        if self.top_cpu_pid <= 1:
            self.say_raw("No process to kill.", 20)
            return
        ans = QMessageBox.question(
            self,
            "Kill Top CPU Process",
            f"Terminate {self.top_cpu_name} (pid {self.top_cpu_pid}, "
            f"{self.top_cpu_pct:.1f}% CPU)?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        try:
            psutil.Process(self.top_cpu_pid).terminate()
            self.say_raw(f"Killed {self.top_cpu_name}.", 28)
            notify("Desktop Cat", f"Terminated {self.top_cpu_name}")
        except Exception as exc:
            self.say_raw(f"Couldn't kill it: {exc}", 30)

    def toggle_media(self):
        if media_toggle():
            self.say_raw("*tap* Media toggled.", 18)
        else:
            self.say_raw("No playerctl found.", 22)

    def lock_session(self):
        if lock_screen():
            self.say_raw("Locked. *stretches*", 18)
        else:
            self.say_raw("No lock command found.", 22)

    def toggle_mute_audio(self):
        if toggle_mute():
            self.say_raw("Audio toggled.", 16)
        else:
            self.say_raw("Install pactl/pamixer for mute.", 22)

    def kill_top_ram(self):
        pid = self.brain.top_ram_pid
        name = self.brain.top_ram_name
        pct = self.brain.top_ram_pct
        if pid <= 1:
            self.say_raw("No RAM hog found.", 20)
            return
        ans = QMessageBox.question(
            self, "Kill Top RAM Process",
            f"Terminate {name} (pid {pid}, {pct:.1f}% RAM)?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        try:
            psutil.Process(pid).terminate()
            self.say_raw(f"Killed {name}.", 28)
            notify("Desktop Cat", f"Terminated {name}")
        except Exception as exc:
            self.say_raw(f"Couldn't kill: {exc}", 30)

    def show_insight(self):
        self.say_raw(self.brain.insight, 55)
        if self.brain.insight_level == "warn":
            notify("Cat Insight", self.brain.insight)

    def toggle_dnd(self):
        self.util["dnd"] = not self.util.get("dnd", False)
        self._save_settings()
        state = "ON — alerts muted" if self.util["dnd"] else "OFF"
        self.say_raw(f"DND {state}", 25)
        notify("Desktop Cat", f"Do Not Disturb {state}")

    def set_volume_pct(self, pct):
        if set_volume(pct):
            self.brain.volume = pct

    def brightness_up(self):
        cur = self.brain.brightness or get_brightness() or 50
        if set_brightness(min(100, cur + 10)):
            self.brain.brightness = min(100, cur + 10)
            self.say_raw(f"Brightness {self.brain.brightness}%", 16)

    def brightness_down(self):
        cur = self.brain.brightness or get_brightness() or 50
        if set_brightness(max(5, cur - 10)):
            self.brain.brightness = max(5, cur - 10)
            self.say_raw(f"Brightness {self.brain.brightness}%", 16)

    def refresh_weather(self):
        self.brain._weather_at = 0
        w = fetch_weather(self.util.get("weather_city", ""))
        if w:
            self.brain.weather = w
            self.say_raw(w, 40)
        else:
            self.say_raw("Weather fetch failed (need curl).", 25)

    def show_wifi(self):
        w = self.brain.wifi_line or get_wifi_status()
        self.say_raw(w or "No WiFi info (need nmcli).", 30)

    def show_gpu(self):
        g = self.brain.gpu_line or get_gpu_info()
        self.say_raw(g or "No GPU stats (need nvidia-smi).", 30)

    def paste_clip(self, text):
        QApplication.clipboard().setText(text)
        self.say_raw("Pasted to clipboard.", 16)

    def add_process_watch(self, name):
        watches = list(self.util.get("process_watch", []))
        if name not in watches:
            watches.append(name)
            self.util["process_watch"] = watches
            self._save_settings()
            self.watcher.set_names(watches)
        self.say_raw(f"Watching {name}", 22)

    def suspend_pc(self):
        ans = QMessageBox.question(
            self, "Suspend", "Suspend the system?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ans == QMessageBox.Yes and suspend_system():
            self.shutdown()

    def exec_command(self, text):
        t = text.strip()
        if not t:
            return
        low = t.lower()

        if low in ("help", "?", "commands"):
            self.say_raw(
                "status · insight · lock · mute · dnd · weather · wifi · gpu · "
                "volume 50 · brightness · kill cpu/ram · watch docker · "
                "focus 25 · remind 10m · open app · suspend · copy",
                80,
            )
            return

        if low in ("insight", "advice", "tip", "tips", "why", "analyze"):
            self.show_insight()
            return

        if low in ("status", "report"):
            self.say_raw(self._status_line_short() + "\n" + self.brain.insight, 55)
            return

        if low in ("lock", "lock screen"):
            self.lock_session()
            return

        if low in ("mute", "unmute"):
            self.toggle_mute_audio()
            return

        if low in ("dnd", "do not disturb"):
            self.toggle_dnd()
            return

        if low in ("weather",):
            self.refresh_weather()
            return

        if low in ("wifi",):
            self.show_wifi()
            return

        if low in ("gpu",):
            self.show_gpu()
            return

        if low in ("suspend", "sleep"):
            self.suspend_pc()
            return

        m = re.match(r"volume\s+(\d+)", low)
        if m:
            self.set_volume_pct(int(m.group(1)))
            self.say_raw(f"Volume {m.group(1)}%", 16)
            return

        m = re.match(r"brightness\s+(\d+)", low)
        if m:
            set_brightness(int(m.group(1)))
            self.say_raw(f"Brightness {m.group(1)}%", 16)
            return

        m = re.match(r"watch\s+(\S+)", low)
        if m:
            self.add_process_watch(m.group(1))
            return

        m = re.match(r"city\s+(.+)", low)
        if m:
            self.util["weather_city"] = m.group(1).strip()
            self._save_settings()
            self.refresh_weather()
            return

        m = re.match(r"note\s+(.+)", low)
        if m:
            try:
                existing = NOTES_PATH.read_text() if NOTES_PATH.exists() else ""
                NOTES_PATH.write_text(existing + m.group(1) + "\n")
                self.say_raw("Note saved.", 16)
            except Exception:
                pass
            return

        if low in ("kill cpu", "kill hog", "kill"):
            self.kill_top_cpu()
            return

        if low in ("kill ram", "kill memory"):
            self.kill_top_ram()
            return

        if low in ("copy", "copy report"):
            self.copy_system_report()
            return

        if low in ("media", "play", "pause"):
            self.toggle_media()
            return

        m = re.match(r"focus\s+(\d+)", low)
        if m:
            self.start_focus(int(m.group(1)), "focus")
            return

        m = re.match(r"remind\s+(\d+(?:\.\d+)?)\s*m?\s+(.+)", low)
        if m:
            self.add_reminder(m.group(2).strip(), float(m.group(1)))
            return

        m = re.match(r"open\s+(\S+)", low)
        if m:
            app = m.group(1)
            if launch_by_name(app):
                self.say_raw(f"Opening {app}…", 20)
            else:
                self.say_raw(f"Can't find '{app}'.", 25)
            return

        m = re.match(r"launch\s+(\S+)", low)
        if m:
            app = m.group(1)
            if launch_by_name(app):
                self.say_raw(f"Launching {app}…", 20)
            else:
                self.say_raw(f"Can't find '{app}'.", 25)
            return

        self.say(t)

    def _set_util(self, key, value):
        self.util[key] = value
        self._save_settings()
        if self.tray:
            self.tray.setContextMenu(_tray_menu(self))
        self.update()

    def _switch_edge(self):
        edge = self.util.get("edge", "right")
        self.util["edge"] = "left" if edge == "right" else "right"
        self._place_sidebar()
        self._save_settings()
        if self._panel_is_visible():
            self._safe_panel().show_near_pet()

    def toggle_panel(self):
        p = self._safe_panel()
        if p is None:
            self.panel = CatPanel(self)
            p = self.panel
        if p.isVisible():
            p.hide()
        else:
            p.show_near_pet()

    def in_transient(self):
        return self.state in (
            self.S_PETTED, self.S_PLAYING, self.S_EATING,
            self.S_TALK, self.S_GROOM, self.S_STRETCH, self.S_POUNCE
        )

    def start_transient(self, state, ticks):
        self.state = state
        self.transient_timer = ticks
        self.idle_ticks = 0

    def tick(self):
        self.frame += 1
        self.breath_phase += 0.05

        # tail — occasional swish, not constant
        self.tail_move_timer -= 1
        if self.tail_move_timer <= 0:
            self.tail_moving = random.random() < 0.55
            self.tail_move_timer = (
                random.randint(35, 75) if self.tail_moving
                else random.randint(160, 380)
            )
        if self.tail_moving and self.state != self.S_SLEEP:
            self.tail_phase += 0.07

        # blink
        self.blink_timer -= 1
        if self.blink_timer <= 0:
            self.blinking = not self.blinking
            self.blink_timer = 4 if self.blinking else random.randint(50, 160)

        # ear twitch
        self.ear_twitch_timer -= 1
        if self.ear_twitch_timer <= 0:
            self.ear_twitch = random.uniform(-1, 1)
            self.ear_twitch_timer = random.randint(40, 140)
        else:
            self.ear_twitch *= 0.92

        # activity
        if self.activity.started:
            k, m, idle = self.activity.pop()
            self.recent_keys = k
            self.recent_mouse = m
            self.real_idle = idle

        # transient countdown
        if self.transient_timer > 0:
            self.transient_timer -= 1
            if self.transient_timer <= 0:
                self.state = self.S_SIT
        elif not self.dragging:
            self.decide_state()

        self.purring = self.state in (self.S_PETTED, self.S_HAPPY, self.S_SIT)

        self.update()

    def decide_state(self):
        if self.in_transient():
            return

        if self.activity.started and (self.recent_keys > 5 or self.recent_mouse > 12):
            self.state = self.S_ALERT
            return

        if self.cpu > 80 or self.ram > 88:
            self.state = self.S_STRESSED
            return

        real_idle = (not self.activity.started) or self.real_idle > 120
        if is_night() and self.idle_ticks > 70:
            self.state = self.S_SLEEP
            self.stats.rest()
            return
        if self.idle_ticks > 220 and real_idle:
            self.state = self.S_SLEEP
            self.stats.rest()
            return

        if self.idle_ticks > 110:
            self.state = self.S_SIT
            return

        if self.cpu < 20 and self.ram < 55:
            self.state = self.S_HAPPY
        else:
            self.state = self.S_SIT

        self.idle_ticks += 1

    # ── interactions ──
    def feed(self):
        leveled = self.stats.feed()
        self.start_transient(self.S_EATING, 35)
        if leveled:
            self.say_raw(f"*purrrr* Level {self.stats.level}!", 35)

    def say(self, text):
        self.stats.talk()
        self.talk_text = self._reply(text)
        self.start_transient(self.S_TALK, 45)

    def say_raw(self, text, ticks=35):
        self.talk_text = text
        self.start_transient(self.S_TALK, ticks)

    def _reply(self, text):
        t = text.lower()
        if any(k in t for k in ("cpu", "processor", "load")):
            msg = f"CPU {self.cpu:.0f}%"
            if self.top_cpu_pct > 5:
                msg += f" — {self.top_cpu_name} at {self.top_cpu_pct:.0f}%"
            return msg
        if any(k in t for k in ("ram", "memory", "mem")):
            return f"RAM {self.ram:.0f}%"
        if any(k in t for k in ("temp", "temperature", "hot", "heat")):
            if self.temp is not None:
                return f"CPU temp {self.temp:.0f}°C"
            return "No temp sensor found."
        if any(k in t for k in ("disk", "storage", "space")):
            if self.disk is not None:
                return f"Disk {self.disk:.0f}% used"
            return "Can't read disk usage."
        if any(k in t for k in ("battery", "power", "charge")):
            if self.battery is not None:
                plug = "plugged in" if self.battery_plug else "on battery"
                return f"{plug}, {self.battery:.0f}%"
            return "No battery info."
        if any(k in t for k in ("status", "system", "stats", "health", "report")):
            return f"{self._status_line_short()}\n{self.brain.insight}"
        if any(k in t for k in ("insight", "advice", "tip", "why", "slow", "lag")):
            return self.brain.insight
        if any(k in t for k in ("trend", "network", "net", "speed")):
            det = self.brain.detail_line()
            return det or "No network data yet."
        if any(k in t for k in ("hog", "process", "killer")):
            return (
                f"CPU: {self.top_cpu_name} ({self.top_cpu_pct:.0f}%) · "
                f"RAM: {self.brain.top_ram_name} ({self.brain.top_ram_pct:.0f}%)"
            )
        if any(k in t for k in ("swap",)):
            if self.brain.swap_pct is not None:
                return f"Swap {self.brain.swap_pct:.0f}%"
            return "No swap info."
        if any(k in t for k in ("uptime", "boot")):
            return f"System up {self.brain.uptime_h:.1f} hours"
        if any(k in t for k in ("weather",)):
            return self.brain.weather or "Fetching weather…"
        if any(k in t for k in ("wifi", "network name")):
            return self.brain.wifi_line or "No WiFi info"
        if any(k in t for k in ("gpu", "graphics", "vram")):
            return self.brain.gpu_line or "No GPU data"
        if any(k in t for k in ("volume", "loud")):
            v = self.brain.volume
            return f"Volume {v}%" if v is not None else "Unknown volume"
        for kws, reps in TALK_REPLIES:
            if any(k in t for k in kws):
                return random.choice(reps)
        return random.choice(DEFAULT_REPLIES)

    def register_click(self):
        now = time.time()
        self.click_times = [c for c in self.click_times if now - c < 1.3] + [now]
        if len(self.click_times) >= 4:
            lv = self.stats.play()
            self.start_transient(self.S_PLAYING, 30)
            self.click_times = []
            if lv:
                QTimer.singleShot(500, lambda: self.say_raw(
                    f"*MROW!* Level {self.stats.level}!", 35))
        else:
            self.stats.pet()
            self.start_transient(self.S_PETTED, 22)

    def start_focus(self, mins, mode):
        self.focus_active = True
        self.focus_mode = mode
        self.focus_secs = mins * 60
        self.focus_timer.start(1000)
        label = "Focus" if mode == "focus" else "Break"
        self.say_raw(f"Meow! {label}: {mins}m", 25)
        notify("Cat Timer", f"{label} started ({mins} min)")

    def stop_focus(self):
        self.focus_active = False
        self.focus_timer.stop()
        self.say_raw("Timer stopped.", 20)

    def _focus_tick(self):
        self.focus_secs -= 1
        self._update_tray_tooltip()
        if self._panel_is_visible():
            self._safe_panel().refresh()
        self.update()
        if self.focus_secs <= 0:
            self.focus_timer.stop()
            self.focus_active = False
            if self.focus_mode == "focus":
                notify("Cat Timer", "Focus done!")
                self.say_raw("MEOW! Break time!", 40)
            else:
                notify("Cat Timer", "Break over!")
                self.say_raw("Mrrp! Back to work!", 30)

    def add_reminder(self, text, mins):
        ms = max(1000, int(mins * 60 * 1000))
        QTimer.singleShot(ms, lambda: self._fire_reminder(text))
        self.say_raw(f"Reminder in {mins:g}m", 22)

    def _fire_reminder(self, text):
        notify("Cat Reminder", text)
        self.say_raw(f"MEOW! {text}", 50)

    def eventFilter(self, obj, event):
        p = self._safe_panel()
        if p is not None and p.isVisible():
            if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
                p.hide()
                return True
            if event.type() == QEvent.MouseButtonPress:
                gp = event.globalPos()
                if (not p.frameGeometry().contains(gp)
                        and not self.frameGeometry().contains(gp)):
                    p.hide()
        return False

    # ── mouse events ──
    def mousePressEvent(self, e):
        e.accept()
        self.raise_()
        self.activateWindow()
        if e.button() != Qt.LeftButton:
            return
        self._press_global = e.globalPos()
        self._maybe_drag = True
        self.dragging = False
        self._suppress_toggle = False
        self.drag_offset = e.globalPos() - self.pos()
        if self._panel_is_visible():
            self._safe_panel().hide()
            self._suppress_toggle = True

    def mouseMoveEvent(self, e):
        e.accept()
        if self._maybe_drag and (e.globalPos() - self._press_global).manhattanLength() > CLICK_SLOP:
            self.dragging = True
            self.grabMouse()
        if self.dragging:
            y = self._clamp_sidebar_y(e.globalPos().y() - self.drag_offset.y())
            self.move(self._sidebar_x(), y)
            if self._panel_is_visible():
                self._safe_panel().show_near_pet()

    def mouseReleaseEvent(self, e):
        e.accept()
        if e.button() != Qt.LeftButton:
            return
        if QWidget.mouseGrabber() is self:
            self.releaseMouse()
        if not self.dragging and not self._suppress_toggle:
            self.toggle_panel()
            self.stats.pet()
            self.start_transient(self.S_PETTED, 14)
        elif self.dragging:
            self._save_settings()
        self.dragging = False
        self._maybe_drag = False

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def contextMenuEvent(self, e):
        e.accept()

    # ── dialogs ──
    def open_talk(self):
        text, ok = QInputDialog.getText(
            self, f"Talk to {self.stats.name}", "Say:", QLineEdit.Normal, "")
        if ok and text.strip():
            self.say(text.strip())

    def open_reminder(self):
        text, ok = QInputDialog.getText(
            self, "Reminder", "Remind me to:", QLineEdit.Normal, "")
        if not (ok and text.strip()):
            return
        mins, ok2 = QInputDialog.getDouble(
            self, "Reminder", "In how many minutes?", 5, 0.1, 1440, 1)
        if ok2:
            self.add_reminder(text.strip(), mins)

    def open_custom_focus(self):
        mins, ok = QInputDialog.getInt(
            self, "Focus Timer", "Minutes:", 25, 1, 240, 1)
        if ok:
            self.start_focus(mins, "focus")

    def open_status(self):
        StatusDialog(self.stats).exec_()

    def open_top_procs(self):
        TopProcsDialog().exec_()

    def open_size(self):
        SizeDialog(self.scale, self.set_scale).exec_()

    def rename(self):
        name, ok = QInputDialog.getText(
            self, "Rename", "New name:", QLineEdit.Normal, self.stats.name)
        if ok and name.strip():
            self.stats.name = name.strip()
            self.say_raw(f"I'm {self.stats.name} now! *purrs*", 25)
            self.stats.save()

    def shutdown(self):
        try:
            self.stats.save()
        except Exception:
            pass
        p = self._safe_panel()
        if p is not None:
            try:
                p.hide()
            except RuntimeError:
                pass
        self.panel = None
        app = QApplication.instance()
        if app:
            app.removeEventFilter(self)
        if self.tray:
            self.tray.hide()
        hk = getattr(self, "_quit_hotkey", None)
        if hk:
            hk.stop()
        QApplication.quit()

    def _quit(self):
        self.shutdown()

    def closeEvent(self, e):
        self.stats.save()
        super().closeEvent(e)

    # ── painting — cat on pure transparent background ──
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        ground = float(self.ground_line_y())

        sleeping = self.state == self.S_SLEEP
        loafing = sleeping
        sitting = not sleeping

        anim = {
            "walk": 0.0,
            "tail": self.tail_phase,
            "blink": self.blinking,
            "ear_tw": self.ear_twitch,
            "breath": self.breath_phase,
            "head_tilt": self.head_tilt,
            "crouch": 0.0,
            "sleeping": sleeping,
            "sitting": sitting,
            "loafing": loafing,
            "mouth": self.state in (self.S_EATING, self.S_TALK, self.S_STRESSED),
            "purr": self.purring,
            "happy_eyes": self.state in (self.S_HAPPY, self.S_PETTED,
                                          self.S_PLAYING, self.S_EATING),
            "alert_eyes": self.state in (self.S_ALERT, self.S_STRESSED),
            "grooming": 0.0,
            "stretching": 0.0,
        }

        CatDraw.draw_cat(p, self.scale, self.facing, ground, cx, anim)

        if self.state == self.S_TALK and self.talk_text:
            self._draw_bubble(p, cx, self.talk_text)
        elif self.hover and not self._panel_is_visible():
            self._draw_hover(p, cx)

        if self.focus_active:
            mm, ss = divmod(max(0, self.focus_secs), 60)
            label = "Focus" if self.focus_mode == "focus" else "Break"
            color = QColor(UI["accent"] if self.focus_mode == "focus" else UI["good"])
            p.setPen(color)
            p.setFont(QFont("Sans", 9, QFont.Bold))
            p.drawText(QRect(0, 2, w, 16), Qt.AlignCenter,
                       f"{label} {mm:02d}:{ss:02d}")

        if self.util.get("hud", False):
            self._draw_hud(p, w, h)
        elif not self.util.get("sidebar", True):
            self._draw_pet_bars(p, cx, ground)

    def _draw_bubble(self, p, cx, text):
        p.setFont(QFont("Sans", 9))
        fm = p.fontMetrics()
        tw = min(fm.width(text) + 22, min(260, self.width() - 12))
        th = 28
        bx = int(max(6, min(cx - tw / 2, self.width() - tw - 6)))
        head_top = self.ground_line_y() - int(72 * self.scale)
        by = max(6, head_top - th - 14)

        p.setPen(QPen(QColor(50, 50, 65, 200), 1.5))
        p.setBrush(QBrush(QColor(255, 255, 255, 235)))
        p.drawRoundedRect(bx, by, tw, th, 10, 10)

        tail = QPolygonF([
            QPointF(cx - 6, by + th),
            QPointF(cx, by + th + 10),
            QPointF(cx + 6, by + th),
        ])
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(255, 255, 255, 235)))
        p.drawPolygon(tail)
        p.setPen(QPen(QColor(50, 50, 65, 200), 1.5))
        p.drawLine(tail[0], tail[1])
        p.drawLine(tail[1], tail[2])

        p.setPen(QColor(30, 30, 30))
        p.drawText(QRect(bx, by, tw, th), Qt.AlignCenter, text)

    def _draw_hud(self, p, w, h):
        hud_h = STATUS_BAR_H - 2
        y = h - hud_h - 1
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(10, 10, 20, 200)))
        p.drawRoundedRect(2, y, w - 4, hud_h, 4, 4)

        segments = [
            ("CPU", self.cpu, self.util.get("cpu_alert", 90) - 10),
            ("RAM", self.ram, self.util.get("ram_alert", 92) - 10),
        ]
        if self.temp is not None:
            segments.append(("°C", self.temp, self.util.get("temp_alert", 85) - 10))
        if self.disk is not None:
            segments.append(("DSK", self.disk, self.util.get("disk_alert", 90) - 10))

        p.setFont(QFont("Monospace", 8, QFont.Bold))
        slot_w = (w - 8) / max(1, len(segments))
        for i, (label, val, warn_at) in enumerate(segments):
            x = 4 + int(i * slot_w)
            col = stat_color(val, warn=warn_at, crit=warn_at + 10)
            p.setPen(col)
            if label == "°C":
                text = f"{val:.0f}°C"
            else:
                text = f"{label} {val:.0f}%"
            p.drawText(QRect(x, y, int(slot_w), hud_h), Qt.AlignCenter, text)

        if self.battery is not None:
            bat_x = w - 36
            plug = "+" if self.battery_plug else ""
            bat_col = stat_color(
                100 - self.battery,
                warn=100 - self.util.get("battery_alert", 15) - 20,
                crit=100 - self.util.get("battery_alert", 15),
            )
            p.setPen(bat_col)
            p.drawText(QRect(bat_x, y, 32, hud_h), Qt.AlignCenter,
                       f"{plug}{self.battery:.0f}%")

    def _draw_pet_bars(self, p, cx, ground):
        bar_w = int(40 * self.scale)
        bar_h = max(2, int(2.5 * self.scale))
        bar_x = int(cx - bar_w / 2)
        bar_y = int(ground + 4)

        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(30, 30, 30, 80)))
        p.drawRoundedRect(bar_x, bar_y, bar_w, bar_h, 1, 1)
        frac = self.stats.happiness / 100.0
        p.setBrush(QBrush(QColor("#FF69B4") if frac > 0.4 else QColor("#FF4040")))
        p.drawRoundedRect(bar_x, bar_y, max(1, int(bar_w * frac)), bar_h, 1, 1)
        bar_y2 = bar_y + bar_h + 2
        p.setBrush(QBrush(QColor(30, 30, 30, 80)))
        p.drawRoundedRect(bar_x, bar_y2, bar_w, bar_h, 1, 1)
        xf = self.stats.xp / max(1, self.stats.xp_next)
        p.setBrush(QBrush(QColor("#4488FF")))
        p.drawRoundedRect(bar_x, bar_y2, max(1, int(bar_w * xf)), bar_h, 1, 1)

    def _draw_hover(self, p, cx):
        text = "click"
        p.setFont(QFont("Sans", 8, QFont.DemiBold))
        fm = p.fontMetrics()
        tw = fm.width(text) + 16
        th = 18
        head_top = self.ground_line_y() - int(72 * self.scale)
        bx = int(max(6, min(cx - tw / 2, self.width() - tw - 6)))
        by = max(4, head_top - th - 6)

        p.setPen(QPen(QColor(UI["rule"])))
        p.setBrush(QBrush(QColor(UI["surface"])))
        p.drawRoundedRect(bx, by, tw, th, 6, 6)
        p.setPen(QColor(UI["muted"]))
        p.drawText(QRect(bx, by, tw, th), Qt.AlignCenter, text)


def _tray_menu(pet):
    """Minimal tray — everything else is in the left-click panel."""
    m = QMenu()
    m.setStyleSheet(f"""
        QMenu {{ background: {UI['bg']}; color: {UI['text']};
                border: 1px solid {UI['rule']}; padding: 4px; border-radius: 8px; }}
        QMenu::item {{ padding: 8px 20px; border-radius: 4px; }}
        QMenu::item:selected {{ background: {UI['surface']}; color: {UI['heading']}; }}
    """)
    open_a = QAction("Open panel", m)
    open_a.triggered.connect(pet.toggle_panel)
    m.addAction(open_a)
    quit_a = QAction("Quit", m)
    quit_a.triggered.connect(pet.shutdown)
    m.addAction(quit_a)
    return m





# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════
def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Desktop Cat")

    pet = Pet()
    pet._quit_hotkey = QuitHotkey(pet.shutdown)

    tray = QSystemTrayIcon(make_tray_icon(), app)
    pet.tray = tray
    tray.setContextMenu(_tray_menu(pet))
    pet._update_tray_tooltip()
    tray.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()