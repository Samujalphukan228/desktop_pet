#!/usr/bin/env python3
"""
Desktop Cat Pet — A beautifully drawn black cat that walks on your desktop.
NO background. NO box. Just a cat on your screen.
"""

import sys
import os
import json
import math
import time
import random
import threading
import subprocess
import shutil
import webbrowser
from datetime import datetime
from pathlib import Path

import psutil

from PyQt5.QtWidgets import (
    QApplication, QWidget, QSystemTrayIcon, QMenu, QAction,
    QInputDialog, QLineEdit, QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QListWidget, QPushButton, QProgressBar, QGroupBox,
    QGridLayout, QSlider
)
from PyQt5.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF
from PyQt5.QtGui import (
    QPainter, QColor, QBrush, QPen, QFont, QFontMetrics,
    QIcon, QPixmap, QPainterPath, QPolygonF, QRadialGradient
)

try:
    from pynput import mouse as pynput_mouse, keyboard as pynput_keyboard
    HAS_PYNPUT = True
except Exception:
    HAS_PYNPUT = False

DEFAULT_SCALE = 1.0
MIN_SCALE = 0.3
MAX_SCALE = 3.5
GROUND_MARGIN = 46
TICK_MS = 33
SAVE_PATH = Path.home() / ".cat_pet_save.json"
SETTINGS_PATH = Path.home() / ".cat_pet_settings.json"


# ═══════════════════════════════════════════════════════════════
#  COLORS
# ═══════════════════════════════════════════════════════════════
class C:
    BG            = QColor(0, 0, 0, 0)          # fully transparent
    FUR_BASE      = QColor(30, 28, 32)
    FUR_DARK      = QColor(18, 16, 20)
    FUR_MID       = QColor(42, 40, 48)
    FUR_LIGHT     = QColor(62, 58, 68)
    FUR_HIGHLIGHT = QColor(85, 80, 95)
    FUR_EDGE      = QColor(12, 10, 14)
    BELLY         = QColor(52, 48, 58)
    CHEST_WHITE   = QColor(210, 205, 215, 100)
    EYE_OUTER     = QColor(50, 180, 80)
    EYE_INNER     = QColor(100, 240, 130)
    EYE_PUPIL     = QColor(5, 5, 5)
    EYE_SHINE     = QColor(255, 255, 255, 230)
    EYE_SHINE2    = QColor(255, 255, 255, 100)
    NOSE          = QColor(175, 115, 115)
    NOSE_SHINE    = QColor(220, 170, 170, 120)
    MOUTH         = QColor(140, 95, 95)
    WHISKER       = QColor(190, 190, 200, 140)
    INNER_EAR     = QColor(145, 105, 115)
    INNER_EAR2    = QColor(165, 120, 130, 180)
    PAW_PAD       = QColor(110, 80, 90)
    PAW_BEAN      = QColor(130, 95, 105)
    TONGUE        = QColor(215, 125, 130)
    COLLAR        = QColor(180, 50, 50)
    COLLAR_DARK   = QColor(140, 35, 35)
    BELL          = QColor(240, 215, 70)
    BELL_SHINE    = QColor(255, 250, 180)
    TAIL_TIP      = QColor(55, 50, 60)
    SHADOW        = QColor(0, 0, 0, 25)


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
        self.hunger = min(100, self.hunger + 0.4)
        self.energy = max(0, self.energy - 0.2)
        if self.hunger > 70:
            self.happiness = max(0, self.happiness - 0.3)
        if self.energy < 15:
            self.happiness = max(0, self.happiness - 0.2)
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
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(52, 36)
        self._home = QPoint()
        self._drag_start = QPoint()
        self._reset()
        self.show()

    def _reset(self):
        s = QApplication.primaryScreen().geometry()
        self._home = QPoint(s.width() - 85, s.height() - 85)
        self.move(self._home)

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
            self._drag_start = e.globalPos() - self.pos()

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self.move(e.globalPos() - self._drag_start)

    def mouseReleaseEvent(self, _):
        pet_rect = QRect(self.pet.pos(), self.pet.size())
        if pet_rect.contains(self.pos() + QPoint(26, 18)):
            self.pet.feed()
        self._reset()


# ═══════════════════════════════════════════════════════════════
#  CAT RENDERER — draws a beautiful anatomical cat
# ═══════════════════════════════════════════════════════════════
class CatDraw:

    @staticmethod
    def draw_cat(p, scale, facing, ground_y, cx, anim):
        p.save()
        p.translate(cx, ground_y)
        sf = scale * facing
        p.scale(sf, scale)

        walk      = anim.get("walk", 0.0)
        tail_ph   = anim.get("tail", 0.0)
        blink     = anim.get("blink", False)
        ear_tw    = anim.get("ear_tw", 0.0)
        breath    = math.sin(anim.get("breath", 0.0)) * 1.2
        head_tilt = anim.get("head_tilt", 0.0)
        crouch    = anim.get("crouch", 0.0)
        sleeping  = anim.get("sleeping", False)
        sitting   = anim.get("sitting", False)
        loafing   = anim.get("loafing", False)
        mouth     = anim.get("mouth", False)
        purr      = anim.get("purr", False)
        happy_eyes = anim.get("happy_eyes", False)
        alert_eyes = anim.get("alert_eyes", False)
        grooming  = anim.get("grooming", 0.0)
        stretching = anim.get("stretching", 0.0)

        if loafing or sleeping:
            CatDraw._loaf(p, tail_ph, blink, breath, sleeping, happy_eyes)
        elif sitting:
            CatDraw._sit(p, tail_ph, blink, ear_tw, breath, head_tilt,
                         purr, mouth, happy_eyes, alert_eyes, grooming)
        else:
            CatDraw._stand(p, walk, tail_ph, blink, ear_tw, breath,
                           head_tilt, crouch, mouth, purr, happy_eyes,
                           alert_eyes, grooming, stretching)

        p.restore()

    # ── STANDING / WALKING ──
    @staticmethod
    def _stand(p, walk, tail_ph, blink, ear_tw, breath, head_tilt,
               crouch, mouth, purr, happy_eyes, alert_eyes, grooming, stretching):

        body_len = 58 + stretching * 18
        body_y = -24 - breath + crouch * 10
        body_h = 19 + breath * 0.3

        # shadow
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.SHADOW))
        p.drawEllipse(QPointF(0, 2), body_len * 0.4, 5)

        # tail (behind)
        CatDraw._tail(p, -body_len * 0.42, body_y - 4, tail_ph)

        # back legs
        back_x = -body_len * 0.26
        front_x = body_len * 0.30
        leg_h = 24 - crouch * 10

        phases = [
            math.sin(walk) * 9,
            math.sin(walk + math.pi) * 9,
            math.sin(walk + math.pi * 0.5) * 9,
            math.sin(walk + math.pi * 1.5) * 9,
        ]

        # back legs (behind body)
        CatDraw._leg(p, back_x - 6, body_y + body_h * 0.55, leg_h, phases[0], True)
        CatDraw._leg(p, back_x + 4, body_y + body_h * 0.55, leg_h, phases[1], True)

        # === BODY ===
        bp = QPainterPath()
        bx1 = -body_len * 0.46
        bx2 = body_len * 0.46

        # top line (back arch)
        bp.moveTo(bx1, body_y + 2)
        bp.cubicTo(bx1 - 2, body_y - body_h * 0.9,
                   bx2 + 2, body_y - body_h * 0.9,
                   bx2, body_y + 2)
        # bottom line (belly)
        bp.cubicTo(bx2, body_y + body_h * 1.15,
                   bx1, body_y + body_h * 1.15,
                   bx1, body_y + 2)

        # body gradient
        body_grad = QRadialGradient(0, body_y - 5, body_len * 0.5)
        body_grad.setColorAt(0.0, C.FUR_LIGHT)
        body_grad.setColorAt(0.4, C.FUR_MID)
        body_grad.setColorAt(0.8, C.FUR_BASE)
        body_grad.setColorAt(1.0, C.FUR_DARK)

        p.setPen(QPen(C.FUR_EDGE, 1.8))
        p.setBrush(QBrush(body_grad))
        p.drawPath(bp)

        # belly fur lighter patch
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.BELLY))
        belly_path = QPainterPath()
        belly_path.addEllipse(QPointF(2, body_y + body_h * 0.45),
                              body_len * 0.22, body_h * 0.42)
        p.drawPath(belly_path)

        # chest white patch
        p.setBrush(QBrush(C.CHEST_WHITE))
        p.drawEllipse(QPointF(body_len * 0.28, body_y + 2), 8, 6)

        # spine stripe
        p.setPen(QPen(C.FUR_DARK, 1.8))
        p.setBrush(Qt.NoBrush)
        sp = QPainterPath()
        sp.moveTo(bx1 + 14, body_y - body_h * 0.45)
        sp.cubicTo(-5, body_y - body_h * 0.65,
                   5, body_y - body_h * 0.65,
                   bx2 - 14, body_y - body_h * 0.45)
        p.drawPath(sp)

        # subtle fur texture lines
        p.setPen(QPen(C.FUR_HIGHLIGHT, 0.6))
        for i in range(5):
            fx = bx1 + 15 + i * (body_len * 0.15)
            fy = body_y - body_h * 0.3 + random.uniform(-0.1, 0.1)
            p.drawLine(QPointF(fx, fy), QPointF(fx + 4, fy + 3))

        # collar
        collar_x = body_len * 0.33
        collar_y = body_y + 1
        p.setPen(QPen(C.COLLAR_DARK, 1))
        p.setBrush(QBrush(C.COLLAR))
        cp = QPainterPath()
        cp.moveTo(collar_x - 8, collar_y - 4)
        cp.cubicTo(collar_x - 2, collar_y - 7,
                   collar_x + 8, collar_y - 7,
                   collar_x + 12, collar_y - 3)
        cp.cubicTo(collar_x + 8, collar_y + 1,
                   collar_x - 2, collar_y + 1,
                   collar_x - 8, collar_y - 2)
        p.drawPath(cp)

        # bell
        p.setPen(QPen(C.BELL.darker(140), 0.8))
        p.setBrush(QBrush(C.BELL))
        p.drawEllipse(QPointF(collar_x + 3, collar_y + 1), 3.5, 3.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.BELL_SHINE))
        p.drawEllipse(QPointF(collar_x + 2, collar_y - 0.5), 1.2, 1.2)
        p.setPen(QPen(C.COLLAR_DARK, 0.8))
        p.drawLine(QPointF(collar_x + 1.5, collar_y + 1),
                   QPointF(collar_x + 4.5, collar_y + 1))

        # front legs (in front of body)
        CatDraw._leg(p, front_x - 6, body_y + body_h * 0.55, leg_h, phases[2], False)
        CatDraw._leg(p, front_x + 4, body_y + body_h * 0.55, leg_h, phases[3], False)

        # grooming paw raised
        if grooming > 0:
            paw_y = body_y - 8 - math.sin(grooming * 3) * 5
            p.setPen(QPen(C.FUR_EDGE, 1.2))
            p.setBrush(QBrush(C.FUR_MID))
            p.drawEllipse(QPointF(front_x + 14, paw_y), 5, 4)

        # head
        head_x = body_len * 0.40
        head_y = body_y - body_h * 0.25 + head_tilt * 2
        CatDraw._head(p, head_x, head_y, blink, ear_tw, head_tilt,
                       purr, mouth, happy_eyes, alert_eyes, grooming)

    # ── SITTING ──
    @staticmethod
    def _sit(p, tail_ph, blink, ear_tw, breath, head_tilt,
             purr, mouth, happy_eyes, alert_eyes, grooming):

        body_y = -20 - breath

        # shadow
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.SHADOW))
        p.drawEllipse(QPointF(0, 3), 24, 5)

        # tail wrapping around
        CatDraw._sit_tail(p, tail_ph)

        # body (oval, upright-ish)
        body_grad = QRadialGradient(-3, body_y - 6, 30)
        body_grad.setColorAt(0.0, C.FUR_LIGHT)
        body_grad.setColorAt(0.5, C.FUR_MID)
        body_grad.setColorAt(1.0, C.FUR_BASE)

        p.setPen(QPen(C.FUR_EDGE, 1.8))
        p.setBrush(QBrush(body_grad))
        body_path = QPainterPath()
        body_path.addEllipse(QPointF(0, body_y), 22, 24 + breath * 0.3)
        p.drawPath(body_path)

        # belly
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.BELLY))
        p.drawEllipse(QPointF(3, body_y + 6), 12, 11)

        # chest patch
        p.setBrush(QBrush(C.CHEST_WHITE))
        p.drawEllipse(QPointF(3, body_y - 6), 7, 5)

        # front paws
        p.setPen(QPen(C.FUR_EDGE, 1.2))
        p.setBrush(QBrush(C.FUR_MID))
        p.drawEllipse(QPointF(-9, body_y + 20), 7, 5)
        p.drawEllipse(QPointF(9, body_y + 20), 7, 5)

        # paw pads
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.PAW_PAD))
        p.drawEllipse(QPointF(-9, body_y + 21), 3.5, 2.5)
        p.drawEllipse(QPointF(9, body_y + 21), 3.5, 2.5)

        # toe beans
        for ox in [-9, 9]:
            for bx, by in [(-1.5, -1), (0, -2), (1.5, -1)]:
                p.setBrush(QBrush(C.PAW_BEAN))
                p.drawEllipse(QPointF(ox + bx, body_y + 20 + by), 1.2, 1)

        # collar
        p.setPen(QPen(C.COLLAR_DARK, 1))
        p.setBrush(QBrush(C.COLLAR))
        p.drawRoundedRect(QRectF(-11, body_y - 12, 22, 5), 2.5, 2.5)
        p.setBrush(QBrush(C.BELL))
        p.drawEllipse(QPointF(0, body_y - 8), 3.5, 3.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.BELL_SHINE))
        p.drawEllipse(QPointF(-1, body_y - 9.5), 1, 1)

        # head
        CatDraw._head(p, 0, body_y - 28, blink, ear_tw, head_tilt,
                       purr, mouth, happy_eyes, alert_eyes, grooming)

    # ── LOAF / SLEEP ──
    @staticmethod
    def _loaf(p, tail_ph, blink, breath, sleeping, happy_eyes):
        body_y = -12 - breath * 0.4

        # shadow
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.SHADOW))
        p.drawEllipse(QPointF(0, 3), 30, 5)

        # tail curled
        tw = math.sin(tail_ph * 0.4) * 6
        tp = QPainterPath()
        tp.moveTo(-24, body_y + 6)
        tp.cubicTo(-32, body_y + 10 + tw,
                   -30, 5,
                   -16, 3)
        tp.cubicTo(-6, 1, 8, -1, 22, 1)
        p.setPen(QPen(C.FUR_EDGE, 7, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        p.setPen(QPen(C.FUR_MID, 5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        p.setPen(QPen(C.TAIL_TIP, 3.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPoint(tp.pointAtPercent(1.0))

        # loaf body
        body_grad = QRadialGradient(-2, body_y - 4, 35)
        body_grad.setColorAt(0.0, C.FUR_LIGHT)
        body_grad.setColorAt(0.5, C.FUR_MID)
        body_grad.setColorAt(1.0, C.FUR_BASE)

        bp = QPainterPath()
        bp.addRoundedRect(QRectF(-28, body_y - 10, 56, 24), 12, 12)
        p.setPen(QPen(C.FUR_EDGE, 1.8))
        p.setBrush(QBrush(body_grad))
        p.drawPath(bp)

        # paws peeking
        p.setBrush(QBrush(C.FUR_LIGHT))
        p.setPen(QPen(C.FUR_EDGE, 1))
        p.drawEllipse(QPointF(20, body_y + 11), 6, 3.5)
        p.drawEllipse(QPointF(24, body_y + 9), 5, 3)

        # head tucked
        head_y = body_y - 18
        head_x = 8
        CatDraw._head(p, head_x, head_y, blink or sleeping,
                       0, -0.15 if sleeping else 0,
                       False, False, happy_eyes, False, 0)

        # zzz
        if sleeping:
            p.setPen(QPen(QColor(160, 155, 210, 170), 1.8))
            offsets = [(24, -30, 10), (30, -38, 8), (35, -44, 7)]
            for dx, dy, sz in offsets:
                p.setFont(QFont("Sans", sz, QFont.Bold))
                bob = math.sin(tail_ph + dx * 0.1) * 2
                p.drawText(QPointF(head_x + dx, head_y + dy + bob), "z")

    # ── HEAD ──
    @staticmethod
    def _head(p, hx, hy, blink, ear_tw, tilt, purr, mouth_open,
              happy_eyes, alert_eyes, grooming):
        p.save()
        p.translate(hx, hy)
        p.rotate(tilt * 10)

        # head shape
        head_grad = QRadialGradient(-2, -3, 20)
        head_grad.setColorAt(0.0, C.FUR_LIGHT)
        head_grad.setColorAt(0.5, C.FUR_MID)
        head_grad.setColorAt(1.0, C.FUR_BASE)

        hp = QPainterPath()
        hp.addEllipse(QPointF(0, 0), 17, 15)
        p.setPen(QPen(C.FUR_EDGE, 1.8))
        p.setBrush(QBrush(head_grad))
        p.drawPath(hp)

        # forehead fur tuft
        p.setPen(QPen(C.FUR_DARK, 1.2))
        p.setBrush(Qt.NoBrush)
        for dx in [-3, 0, 3]:
            p.drawLine(QPointF(dx - 1, -14), QPointF(dx, -17))

        # cheek fur (fluffy sides)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.FUR_LIGHT))
        p.drawEllipse(QPointF(-10, 5), 7, 5)
        p.drawEllipse(QPointF(10, 5), 7, 5)

        # EARS
        for side in [-1, 1]:
            ex = side * 12
            ey = -13
            tw = ear_tw * side * 4

            # outer ear
            ear = QPainterPath()
            ear.moveTo(ex - 6 * side, ey + 5)
            ear.cubicTo(ex - 4 * side, ey - 8 + tw,
                        ex + 1 * side, ey - 14 + tw,
                        ex + 2 * side + tw, ey - 16 + tw)
            ear.cubicTo(ex + 5 * side + tw, ey - 14 + tw,
                        ex + 8 * side, ey - 6 + tw,
                        ex + 7 * side, ey + 5)
            ear.closeSubpath()

            p.setPen(QPen(C.FUR_EDGE, 1.5))
            p.setBrush(QBrush(C.FUR_DARK))
            p.drawPath(ear)

            # inner ear
            inner = QPainterPath()
            inner.moveTo(ex - 4 * side, ey + 3)
            inner.cubicTo(ex - 2 * side, ey - 5 + tw,
                          ex + 1 * side, ey - 10 + tw,
                          ex + 2 * side + tw * 0.7, ey - 12 + tw)
            inner.cubicTo(ex + 4 * side + tw * 0.7, ey - 10 + tw,
                          ex + 6 * side, ey - 4 + tw,
                          ex + 5 * side, ey + 3)
            inner.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(C.INNER_EAR))
            p.drawPath(inner)

            # inner ear highlight
            p.setBrush(QBrush(C.INNER_EAR2))
            p.drawEllipse(QPointF(ex + 1 * side, ey - 4 + tw * 0.5), 3, 4)

        # EYES
        eye_y = -2
        for side in [-1, 1]:
            ex = side * 6.5

            if blink:
                p.setPen(QPen(C.FUR_DARK, 2))
                p.setBrush(Qt.NoBrush)
                p.drawArc(QRectF(ex - 4, eye_y - 2, 8, 5), 0, 180 * 16)
            elif happy_eyes:
                p.setPen(QPen(C.FUR_DARK, 2))
                p.setBrush(Qt.NoBrush)
                p.drawArc(QRectF(ex - 4, eye_y - 4, 8, 6), 0, 180 * 16)
            else:
                # eye white
                p.setPen(QPen(C.FUR_EDGE, 1.2))
                eye_shape = QPainterPath()
                eye_shape.moveTo(ex - 5, eye_y)
                eye_shape.cubicTo(ex - 5, eye_y - 5, ex + 5, eye_y - 5, ex + 5, eye_y)
                eye_shape.cubicTo(ex + 5, eye_y + 4, ex - 5, eye_y + 4, ex - 5, eye_y)
                p.setBrush(QBrush(QColor(240, 240, 235)))
                p.drawPath(eye_shape)

                # iris
                iris_grad = QRadialGradient(ex - 0.5, eye_y - 0.5, 4)
                iris_grad.setColorAt(0.0, C.EYE_INNER)
                iris_grad.setColorAt(0.6, C.EYE_OUTER)
                iris_grad.setColorAt(1.0, C.EYE_OUTER.darker(130))

                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(iris_grad))
                iris_size = 3.2 if not alert_eyes else 4.0
                p.drawEllipse(QPointF(ex, eye_y), iris_size, iris_size + 0.5)

                # pupil slit
                p.setBrush(QBrush(C.EYE_PUPIL))
                pw = 1.2 if not alert_eyes else 2.0
                p.drawEllipse(QPointF(ex, eye_y), pw, iris_size + 0.3)

                # shine
                p.setBrush(QBrush(C.EYE_SHINE))
                p.drawEllipse(QPointF(ex - 1.8, eye_y - 2), 1.3, 1.3)
                p.setBrush(QBrush(C.EYE_SHINE2))
                p.drawEllipse(QPointF(ex + 1.2, eye_y + 1), 0.8, 0.8)

        # NOSE
        p.setPen(QPen(C.FUR_EDGE, 0.8))
        p.setBrush(QBrush(C.NOSE))
        nose_path = QPainterPath()
        nose_path.moveTo(0, 4)
        nose_path.cubicTo(-1, 3.2, -3, 2, -2.8, 1.5)
        nose_path.cubicTo(-2.5, 1, 0, 2, 0, 2)
        nose_path.cubicTo(0, 2, 2.5, 1, 2.8, 1.5)
        nose_path.cubicTo(3, 2, 1, 3.2, 0, 4)
        p.drawPath(nose_path)

        # nose shine
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(C.NOSE_SHINE))
        p.drawEllipse(QPointF(-0.8, 2.2), 1, 0.7)

        # MOUTH
        p.setPen(QPen(C.MOUTH, 1.2))
        p.setBrush(Qt.NoBrush)
        if mouth_open:
            # open mouth
            p.drawArc(QRectF(-4, 4, 8, 6), 200 * 16, 140 * 16)
            # tongue
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(C.TONGUE))
            p.drawEllipse(QPointF(0, 8), 2.5, 1.8)
        else:
            # closed Y-shaped mouth
            p.drawLine(QPointF(0, 4.5), QPointF(-3.5, 7.5))
            p.drawLine(QPointF(0, 4.5), QPointF(3.5, 7.5))

        # WHISKERS
        p.setPen(QPen(C.WHISKER, 0.7))
        for side in [-1, 1]:
            base_x = side * 9
            for i, (angle, length) in enumerate([(-8, 20), (0, 22), (8, 18)]):
                wy = 3 + angle * 0.15
                p.drawLine(QPointF(base_x, wy),
                           QPointF(base_x + side * length, wy + angle * 0.3))

        # purr vibration lines
        if purr:
            p.setPen(QPen(QColor(200, 195, 220, 80), 0.7))
            for side in [-1, 1]:
                for i in range(3):
                    px = side * (20 + i * 3)
                    py = -2 + i * 4
                    p.drawArc(QRectF(px - 2, py - 2, 4, 4),
                              (90 + side * 40) * 16, 100 * 16)

        p.restore()

    # ── TAIL ──
    @staticmethod
    def _tail(p, bx, by, phase):
        w1 = math.sin(phase) * 28
        w2 = math.sin(phase * 0.7 + 1.2) * 18

        tp = QPainterPath()
        tp.moveTo(bx, by)
        tp.cubicTo(bx - 12, by - 22 + w1 * 0.4,
                   bx - 22, by - 42 + w2,
                   bx - 18, by - 58 + w1 * 0.6)

        # thick outline
        p.setPen(QPen(C.FUR_EDGE, 8, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(tp)
        # fur color
        p.setPen(QPen(C.FUR_MID, 6, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        # highlight
        p.setPen(QPen(C.FUR_LIGHT, 3, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        # tip
        end = tp.pointAtPercent(1.0)
        p.setPen(QPen(C.TAIL_TIP, 4, Qt.SolidLine, Qt.RoundCap))
        p.drawPoint(end)

    @staticmethod
    def _sit_tail(p, phase):
        tw = math.sin(phase) * 12
        tp = QPainterPath()
        tp.moveTo(-20, -8)
        tp.cubicTo(-28, -4 + tw, -30, 6, -18, 4)
        tp.cubicTo(-8, 2, 6, 0, 22, 2)

        p.setPen(QPen(C.FUR_EDGE, 7, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(tp)
        p.setPen(QPen(C.FUR_MID, 5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        end = tp.pointAtPercent(1.0)
        p.setPen(QPen(C.TAIL_TIP, 3.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPoint(end)

    # ── LEG ──
    @staticmethod
    def _leg(p, lx, ly, length, phase, is_back):
        knee_y = ly + length * 0.45
        paw_x = lx + phase
        paw_y = 0

        # thigh
        thigh_c = C.FUR_DARK if is_back else C.FUR_BASE
        p.setPen(QPen(C.FUR_EDGE, 7 if is_back else 7.5, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(lx, ly), QPointF(lx + phase * 0.25, knee_y))

        # inner thigh color
        p.setPen(QPen(thigh_c, 5 if is_back else 5.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(lx, ly), QPointF(lx + phase * 0.25, knee_y))

        # shin
        shin_c = C.FUR_DARK.lighter(110) if is_back else C.FUR_MID
        p.setPen(QPen(C.FUR_EDGE, 6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(lx + phase * 0.25, knee_y), QPointF(paw_x, paw_y))
        p.setPen(QPen(shin_c, 4.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(lx + phase * 0.25, knee_y), QPointF(paw_x, paw_y))

        # paw
        p.setPen(QPen(C.FUR_EDGE, 1.2))
        paw_c = C.FUR_LIGHT if not is_back else C.FUR_MID
        p.setBrush(QBrush(paw_c))
        p.drawEllipse(QPointF(paw_x, paw_y), 5, 3)

        # paw pads
        if not is_back:
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(C.PAW_PAD))
            p.drawEllipse(QPointF(paw_x, paw_y + 0.8), 2.8, 1.5)
            # toe beans
            for bx in [-1.5, 0, 1.5]:
                p.setBrush(QBrush(C.PAW_BEAN))
                p.drawEllipse(QPointF(paw_x + bx, paw_y - 0.8), 1, 0.8)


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

        # CRITICAL: transparent, frameless, always-on-top, no taskbar
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.X11BypassWindowManagerHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setStyleSheet("background:transparent;")

        self.scale = DEFAULT_SCALE
        self._load_settings()
        self._apply_size()

        screen = QApplication.primaryScreen().geometry()
        self.screen_rect = screen
        self.move(random.randint(100, screen.width() - 300), self._ground_y_pos())

        # state
        self.state = self.S_IDLE
        self.facing = 1
        self.frame = 0
        self.idle_ticks = 0
        self.dragging = False
        self.drag_offset = QPoint()
        self.hover = False

        # animation
        self.walk_phase = 0.0
        self.tail_phase = 0.0
        self.breath_phase = 0.0
        self.blink_timer = random.randint(40, 120)
        self.blinking = False
        self.ear_twitch = 0.0
        self.ear_twitch_timer = random.randint(60, 180)
        self.head_tilt = 0.0
        self.groom_phase = 0.0
        self.stretch_phase = 0.0
        self.purring = False

        self.transient_timer = 0
        self.next_action_at = random.randint(100, 280)
        self.calm_ticks = 0
        self.talk_text = ""
        self.click_times: list[float] = []

        # system
        self.cpu = 0.0
        self.ram = 0.0
        self.temp = None
        self.battery = None
        self.battery_plug = None
        self.last_stress_notify = 0.0

        self.stats = CatStats()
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

        self.target_x = float(self.x())
        self.pick_target()

        # setup timers
        self._mk_timer(self._update_sys, 2500)
        self._mk_timer(self.stats.decay, 30000)
        self._mk_timer(self.stats.save, 60000)
        self._mk_timer(self._uptime, 60000)

        self._anim = QTimer(self)
        self._anim.timeout.connect(self.tick)
        self._anim.start(TICK_MS)

        self._update_sys()
        self.show()

    def _mk_timer(self, fn, ms):
        t = QTimer(self)
        t.timeout.connect(fn)
        t.start(ms)
        return t

    def _ground_y_pos(self):
        cat_h = int(70 * self.scale)
        return self.screen_rect.height() - cat_h - GROUND_MARGIN

    def _apply_size(self):
        w = int(180 * self.scale) + 40
        h = int(140 * self.scale) + 70
        self.resize(max(80, w), max(60, h))

    def set_scale(self, s):
        self.scale = max(MIN_SCALE, min(MAX_SCALE, s))
        self._apply_size()
        self.move(self.x(), self._ground_y_pos())
        self._save_settings()
        self.update()

    def _load_settings(self):
        if SETTINGS_PATH.exists():
            try:
                d = json.loads(SETTINGS_PATH.read_text())
                self.scale = d.get("scale", DEFAULT_SCALE)
            except Exception:
                pass

    def _save_settings(self):
        try:
            SETTINGS_PATH.write_text(json.dumps({"scale": self.scale}))
        except Exception:
            pass

    def _uptime(self):
        self.stats.uptime_min += 1

    def _update_sys(self):
        self.cpu = psutil.cpu_percent(interval=None)
        self.ram = psutil.virtual_memory().percent
        self.temp = get_cpu_temp()
        self.battery, self.battery_plug = get_battery()

    def pick_target(self):
        margin = 80
        mx = max(margin + 1, self.screen_rect.width() - self.width() - margin)
        self.target_x = float(random.randint(margin, mx))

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
        self.breath_phase += 0.07
        self.tail_phase += 0.09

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
            if self.state == self.S_GROOM:
                self.groom_phase += 0.12
            elif self.state == self.S_STRETCH:
                self.stretch_phase = min(1.0, self.stretch_phase + 0.04)
            if self.transient_timer <= 0:
                self.groom_phase = 0
                self.stretch_phase = 0
                self.state = self.S_IDLE
        elif not self.dragging:
            self.decide_state()
            self.move_step()

        # walk animation
        if self.state == self.S_WALK:
            self.walk_phase += 0.2
        elif self.state == self.S_POUNCE:
            self.walk_phase += 0.4
        else:
            self.walk_phase *= 0.88

        self.purring = self.state in (self.S_PETTED, self.S_HAPPY, self.S_SIT)

        self.update()

    def decide_state(self):
        if self.in_transient():
            return

        if self.activity.started and (self.recent_keys > 5 or self.recent_mouse > 12):
            self.state = self.S_ALERT
            self.calm_ticks = 0
            return

        if self.cpu > 80 or self.ram > 88:
            self.state = self.S_STRESSED
            now = time.time()
            if (self.cpu > 90 or self.ram > 92) and now - self.last_stress_notify > 300:
                self.last_stress_notify = now
                notify("Cat Alert", f"CPU {self.cpu:.0f}%  RAM {self.ram:.0f}%")
            return

        if self.stats.hunger > 75:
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

        if self.cpu < 20 and self.ram < 55 and self.stats.happiness > 60:
            self.state = self.S_HAPPY
        elif abs(self.x() - self.target_x) > 8:
            self.state = self.S_WALK
        else:
            self.state = self.S_IDLE

        self.calm_ticks += 1
        if self.calm_ticks > self.next_action_at and self.state in (
                self.S_IDLE, self.S_HAPPY, self.S_SIT):
            action = random.choice(["groom", "stretch", "pounce", "sit", "walk", "walk"])
            if action == "groom":
                self.start_transient(self.S_GROOM, 35)
            elif action == "stretch":
                self.start_transient(self.S_STRETCH, 28)
            elif action == "pounce":
                self.start_transient(self.S_POUNCE, 16)
            elif action == "sit":
                self.state = self.S_SIT
            else:
                self.pick_target()
                self.state = self.S_WALK
            self.calm_ticks = 0
            self.next_action_at = random.randint(130, 380)

    def move_step(self):
        dx = self.target_x - self.x()
        if abs(dx) <= 8:
            self.idle_ticks += 1
            if self.idle_ticks > 100 and random.random() < 0.02:
                self.pick_target()
                self.idle_ticks = 0
            return
        self.idle_ticks = 0
        speed = 2.5
        if self.state == self.S_STRESSED:
            speed = 4
        elif self.state == self.S_POUNCE:
            speed = 7
        elif self.state == self.S_HAPPY:
            speed = 3.2
        self.facing = 1 if dx > 0 else -1
        nx = max(5, min(self.x() + speed * self.facing,
                        self.screen_rect.width() - self.width() - 5))
        self.move(int(nx), self.y())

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

    # ── mouse events ──
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.dragging = True
            self.drag_offset = e.globalPos() - self.pos()
            self.register_click()

    def mouseMoveEvent(self, e):
        if self.dragging:
            self.move(e.globalPos() - self.drag_offset)

    def mouseReleaseEvent(self, _):
        self.dragging = False
        self.move(self.x(), self._ground_y_pos())
        self.pick_target()

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def contextMenuEvent(self, e):
        self._build_menu(self).exec_(e.globalPos())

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

    def _quit(self):
        self.stats.save()
        QApplication.quit()

    def closeEvent(self, e):
        self.stats.save()
        super().closeEvent(e)

    def _build_menu(self, parent=None):
        m = QMenu(parent)
        ss = """
            QMenu {
                background: #1a1a28;
                color: #d0d0e0;
                border: 1px solid #3a3a50;
                padding: 4px;
                font-size: 12px;
            }
            QMenu::item { padding: 6px 28px; }
            QMenu::item:selected { background: #3a3a58; }
            QMenu::item:disabled { color: #5a5a70; }
            QMenu::separator { height: 1px; background: #3a3a50; margin: 3px 10px; }
        """
        m.setStyleSheet(ss)

        h = QAction(f"{self.stats.name}  Lv.{self.stats.level}  "
                     f"♥{self.stats.happiness:.0f}", m)
        h.setEnabled(False)
        m.addAction(h)
        m.addSeparator()

        for txt, fn in [
            ("Talk...", self.open_talk),
            ("Feed Fish", self.feed),
            ("Status", self.open_status),
            ("Rename...", self.rename),
            ("Resize Cat...", self.open_size),
        ]:
            a = QAction(txt, m)
            a.triggered.connect(fn)
            m.addAction(a)

        m.addSeparator()

        fm = m.addMenu("Focus Timer")
        fm.setStyleSheet(ss)
        for txt, fn in [
            ("25 min Focus", lambda: self.start_focus(25, "focus")),
            ("5 min Break", lambda: self.start_focus(5, "break")),
            ("Custom...", self.open_custom_focus),
            ("Stop", self.stop_focus),
        ]:
            a = QAction(txt, fm)
            a.triggered.connect(fn)
            fm.addAction(a)

        lm = m.addMenu("Launch")
        lm.setStyleSheet(ss)
        for txt, fn in [
            ("Terminal", launch_terminal),
            ("Files", launch_files),
            ("Browser", launch_browser)
        ]:
            a = QAction(txt, lm)
            a.triggered.connect(fn)
            lm.addAction(a)

        m.addSeparator()

        a = QAction("Reminder...", m)
        a.triggered.connect(self.open_reminder)
        m.addAction(a)

        a = QAction("Top Processes", m)
        a.triggered.connect(self.open_top_procs)
        m.addAction(a)

        m.addSeparator()

        a = QAction("Quit", m)
        a.triggered.connect(self._quit)
        m.addAction(a)

        return m

    # ══════════════════════════════════════════════════════════
    #  PAINTING — cat on pure transparent background
    # ══════════════════════════════════════════════════════════
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        # DO NOT fill background — it must stay transparent
        # p.fillRect(...) is intentionally absent

        w = self.width()
        h = self.height()
        cx = w / 2.0
        ground = h - 20.0

        # determine pose flags
        sleeping = self.state == self.S_SLEEP
        sitting = self.state in (self.S_SIT, self.S_GROOM, self.S_PETTED,
                                  self.S_EATING, self.S_TALK, self.S_HAPPY)
        loafing = sleeping

        anim = {
            "walk": self.walk_phase,
            "tail": self.tail_phase,
            "blink": self.blinking,
            "ear_tw": self.ear_twitch,
            "breath": self.breath_phase,
            "head_tilt": self.head_tilt,
            "crouch": 0.5 if self.state == self.S_POUNCE else 0.0,
            "sleeping": sleeping,
            "sitting": sitting and not loafing,
            "loafing": loafing,
            "mouth": self.state in (self.S_EATING, self.S_TALK, self.S_STRESSED),
            "purr": self.purring,
            "happy_eyes": self.state in (self.S_HAPPY, self.S_PETTED,
                                          self.S_PLAYING, self.S_EATING),
            "alert_eyes": self.state in (self.S_ALERT, self.S_STRESSED),
            "grooming": self.groom_phase,
            "stretching": self.stretch_phase,
        }

        CatDraw.draw_cat(p, self.scale, self.facing, ground, cx, anim)

        # ── talk bubble ──
        if self.state == self.S_TALK and self.talk_text:
            self._draw_bubble(p, cx, self.talk_text)
        # ── hover stats ──
        elif self.hover:
            self._draw_hover(p, cx)

        # ── focus timer ──
        if self.focus_active and self.hover:
            mm, ss = divmod(max(0, self.focus_secs), 60)
            label = "Focus" if self.focus_mode == "focus" else "Break"
            p.setPen(QColor(255, 215, 0))
            p.setFont(QFont("Sans", 9, QFont.Bold))
            p.drawText(QRect(0, 0, w, 16), Qt.AlignCenter,
                       f"{label} {mm:02d}:{ss:02d}")

        # ── tiny status bars ──
        bar_w = int(40 * self.scale)
        bar_h = max(2, int(2.5 * self.scale))
        bar_x = int(cx - bar_w / 2)
        bar_y = int(ground + 6)

        p.setPen(Qt.NoPen)
        # happiness
        p.setBrush(QBrush(QColor(30, 30, 30, 80)))
        p.drawRoundedRect(bar_x, bar_y, bar_w, bar_h, 1, 1)
        frac = self.stats.happiness / 100.0
        p.setBrush(QBrush(QColor("#FF69B4") if frac > 0.4 else QColor("#FF4040")))
        p.drawRoundedRect(bar_x, bar_y, max(1, int(bar_w * frac)), bar_h, 1, 1)
        # xp
        bar_y2 = bar_y + bar_h + 2
        p.setBrush(QBrush(QColor(30, 30, 30, 80)))
        p.drawRoundedRect(bar_x, bar_y2, bar_w, bar_h, 1, 1)
        xf = self.stats.xp / max(1, self.stats.xp_next)
        p.setBrush(QBrush(QColor("#4488FF")))
        p.drawRoundedRect(bar_x, bar_y2, max(1, int(bar_w * xf)), bar_h, 1, 1)

    def _draw_bubble(self, p, cx, text):
        p.setFont(QFont("Sans", 9))
        fm = p.fontMetrics()
        tw = min(fm.width(text) + 22, 240)
        th = 28
        bx = int(cx - tw / 2)
        by = 10

        # bubble
        p.setPen(QPen(QColor(50, 50, 65, 200), 1.5))
        p.setBrush(QBrush(QColor(255, 255, 255, 235)))
        p.drawRoundedRect(bx, by, tw, th, 10, 10)

        # tail triangle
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

    def _draw_hover(self, p, cx):
        lines = [f"CPU {self.cpu:.0f}%  RAM {self.ram:.0f}%"]
        if self.temp:
            lines[0] += f"  {self.temp:.0f}°C"
        if self.battery is not None:
            plug = "⚡" if self.battery_plug else "🔋"
            lines.append(f"{plug} {self.battery:.0f}%")
        lines.append(
            f"♥{self.stats.happiness:.0f}  "
            f"🐟{100 - self.stats.hunger:.0f}  "
            f"⚡{self.stats.energy:.0f}"
        )

        p.setFont(QFont("Sans", 8))
        fm = p.fontMetrics()
        max_w = max(fm.width(l) for l in lines) + 18
        total_h = len(lines) * 15 + 10
        bx = int(cx - max_w / 2)
        by = 5

        p.setPen(QPen(QColor(50, 50, 65, 180), 1))
        p.setBrush(QBrush(QColor(20, 20, 35, 210)))
        p.drawRoundedRect(bx, by, max_w, total_h, 8, 8)

        p.setPen(QColor(210, 210, 230))
        for i, line in enumerate(lines):
            p.drawText(QRect(bx, by + 5 + i * 15, max_w, 15),
                       Qt.AlignCenter, line)


# ═══════════════════════════════════════════════════════════════
#  TRAY ICON
# ═══════════════════════════════════════════════════════════════
def make_tray_icon():
    sz = 32
    pix = QPixmap(sz, sz)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)

    # head
    p.setPen(QPen(QColor(12, 10, 14), 1.5))
    head_grad = QRadialGradient(14, 18, 14)
    head_grad.setColorAt(0.0, QColor(62, 58, 68))
    head_grad.setColorAt(1.0, QColor(30, 28, 32))
    p.setBrush(QBrush(head_grad))
    p.drawEllipse(QPointF(16, 19), 13, 11)

    # ears
    for side in [-1, 1]:
        ear = QPainterPath()
        ear.moveTo(16 + side * 7, 10)
        ear.lineTo(16 + side * 13, 1)
        ear.lineTo(16 + side * 15, 11)
        ear.closeSubpath()
        p.setBrush(QBrush(QColor(30, 28, 32)))
        p.drawPath(ear)
        inner = QPainterPath()
        inner.moveTo(16 + side * 8, 11)
        inner.lineTo(16 + side * 12, 4)
        inner.lineTo(16 + side * 14, 11)
        inner.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(145, 105, 115)))
        p.drawPath(inner)
        p.setPen(QPen(QColor(12, 10, 14), 1.5))

    # eyes
    for side in [-1, 1]:
        ex = 16 + side * 5
        # iris
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(80, 220, 100)))
        p.drawEllipse(QPointF(ex, 18), 3.5, 4)
        # pupil
        p.setBrush(QBrush(QColor(5, 5, 5)))
        p.drawEllipse(QPointF(ex, 18), 1.2, 3.5)
        # shine
        p.setBrush(QBrush(QColor(255, 255, 255, 200)))
        p.drawEllipse(QPointF(ex - 1.2, 16), 1, 1)

    # nose
    p.setBrush(QBrush(QColor(175, 115, 115)))
    p.setPen(QPen(QColor(12, 10, 14), 0.6))
    nose = QPainterPath()
    nose.moveTo(16, 22)
    nose.lineTo(14.5, 20.5)
    nose.lineTo(17.5, 20.5)
    nose.closeSubpath()
    p.drawPath(nose)

    # mouth
    p.setPen(QPen(QColor(140, 95, 95), 0.8))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(16, 22.5), QPointF(14, 24.5))
    p.drawLine(QPointF(16, 22.5), QPointF(18, 24.5))

    # whiskers
    p.setPen(QPen(QColor(190, 190, 200, 130), 0.5))
    for side in [-1, 1]:
        bx = 16 + side * 8
        p.drawLine(QPointF(bx, 19), QPointF(bx + side * 10, 17))
        p.drawLine(QPointF(bx, 21), QPointF(bx + side * 10, 21))
        p.drawLine(QPointF(bx, 23), QPointF(bx + side * 10, 25))

    p.end()
    return QIcon(pix)


# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════
def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    app.setApplicationName("Desktop Cat")

    pet = Pet()
    treat = TreatIcon(pet)

    tray = QSystemTrayIcon(make_tray_icon(), app)
    tray.setContextMenu(pet._build_menu())
    tray.setToolTip(f"{pet.stats.name} — Desktop Cat")
    tray.show()

    hour = datetime.now().hour
    if hour < 6:
        g = "*yawns* ...it's so late..."
    elif hour < 12:
        g = "*stretches* Good morning~"
    elif hour < 18:
        g = "Mrrp! Good afternoon!"
    else:
        g = "*purrs* Good evening~"
    QTimer.singleShot(1500, lambda: pet.say_raw(g, 40))

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()