"""
Cat appearance only — palette, poses, tray icon.

Edit this file to change how the cat looks. pet.py handles behavior and UI.
"""

import math

from PyQt5.QtCore import Qt, QPointF, QRectF
from PyQt5.QtGui import (
    QColor, QBrush, QPen, QFont, QIcon, QPixmap, QPainter,
    QPainterPath, QRadialGradient, QLinearGradient,
)


class CatPalette:
    FUR = QColor(24, 22, 28)
    FUR_DEEP = QColor(14, 13, 17)
    FUR_SOFT = QColor(42, 39, 50)
    FUR_GLOW = QColor(68, 64, 78)
    OUTLINE = QColor(10, 9, 12)

    BELLY = QColor(52, 48, 58)
    CHEST = QColor(210, 204, 218, 90)

    EYE_WHITE = QColor(248, 246, 242)
    EYE = QColor(58, 188, 108)
    EYE_BRIGHT = QColor(148, 255, 168)
    EYE_RING = QColor(24, 96, 58)
    PUPIL = QColor(6, 6, 10)
    SHINE = QColor(255, 255, 255, 240)

    NOSE = QColor(240, 150, 158)
    NOSE_SHADOW = QColor(168, 96, 104)
    MOUTH = QColor(108, 72, 78)
    WHISKER = QColor(210, 208, 220, 150)

    EAR_IN = QColor(248, 148, 158)
    EAR_INNER = QColor(188, 108, 118)

    PAW = QColor(34, 31, 40)
    PAD = QColor(118, 86, 96)

    TONGUE = QColor(228, 128, 136)
    COLLAR = QColor(196, 92, 0)
    COLLAR_SHADE = QColor(140, 58, 0)
    BELL = QColor(255, 224, 88)
    BELL_SHADE = QColor(196, 158, 42)

    TAIL_TIP = QColor(46, 42, 52)
    SHADOW = QColor(0, 0, 0, 38)


P = CatPalette


class CatDraw:
    """Clean vector cat — readable at desktop-pet scale."""

    @staticmethod
    def draw_cat(p, scale, facing, ground_y, cx, anim):
        p.save()
        p.translate(cx, ground_y)
        p.scale(scale * facing, scale)

        walk = anim.get("walk", 0.0)
        tail_ph = anim.get("tail", 0.0)
        blink = anim.get("blink", False)
        ear_tw = anim.get("ear_tw", 0.0)
        breath = math.sin(anim.get("breath", 0.0)) * 1.0
        head_tilt = anim.get("head_tilt", 0.0)
        crouch = anim.get("crouch", 0.0)
        sleeping = anim.get("sleeping", False)
        sitting = anim.get("sitting", False)
        loafing = anim.get("loafing", False)
        mouth = anim.get("mouth", False)
        purr = anim.get("purr", False)
        happy = anim.get("happy_eyes", False)
        alert = anim.get("alert_eyes", False)
        stretching = anim.get("stretching", 0.0)

        if loafing or sleeping:
            CatDraw._loaf(p, tail_ph, blink, breath, sleeping, happy)
        elif sitting:
            CatDraw._sit(p, tail_ph, blink, ear_tw, breath, head_tilt,
                         purr, mouth, happy, alert)
        else:
            CatDraw._stand(p, walk, tail_ph, blink, ear_tw, breath, head_tilt,
                           crouch, mouth, purr, happy, alert, stretching)
        p.restore()

    # ── primitives ──────────────────────────────────────────────

    @staticmethod
    def _shadow(p, rx, ry):
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(P.SHADOW))
        p.drawEllipse(QPointF(0, 2), rx, ry)

    @staticmethod
    def _fur(cx, cy, r):
        g = QRadialGradient(cx, cy, r)
        g.setColorAt(0.0, P.FUR_GLOW)
        g.setColorAt(0.45, P.FUR_SOFT)
        g.setColorAt(1.0, P.FUR)
        return g

    @staticmethod
    def _stroke_fill(p, path, width=1.8):
        p.setPen(QPen(P.OUTLINE, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QBrush(CatDraw._fur(0, -4, 22)))
        p.drawPath(path)

    @staticmethod
    def _front_paw(p, x, y, w=8, h=6):
        p.setPen(QPen(P.OUTLINE, 1.2))
        p.setBrush(QBrush(P.PAW))
        p.drawRoundedRect(QRectF(x - w / 2, y, w, h), 2.5, 2.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(P.PAD))
        p.drawEllipse(QPointF(x, y + h - 1), 3.2, 2.2)

    @staticmethod
    def _collar(p, y):
        g = QLinearGradient(-11, y, -11, y + 5)
        g.setColorAt(0, P.COLLAR)
        g.setColorAt(1, P.COLLAR_SHADE)
        p.setPen(QPen(P.OUTLINE, 0.8))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(-11, y, 22, 4.5), 2, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(P.BELL_SHADE))
        p.drawEllipse(QPointF(0, y + 5.5), 3.4, 3.4)
        p.setBrush(QBrush(P.BELL))
        p.drawEllipse(QPointF(-0.4, y + 5.1), 2.8, 2.8)
        p.setBrush(QBrush(P.SHINE))
        p.drawEllipse(QPointF(-1.2, y + 4.2), 0.8, 0.8)

    # ── head ────────────────────────────────────────────────────

    @staticmethod
    def _head(p, hx, hy, blink, ear_tw, tilt, purr, mouth_open, happy, alert):
        p.save()
        p.translate(hx, hy)
        p.rotate(tilt * 7)

        # face — wide cheeks, soft chin
        face = QPainterPath()
        face.moveTo(0, -14)
        face.cubicTo(13, -14, 17, -4, 15, 5)
        face.cubicTo(13, 12, 5, 13, 0, 12)
        face.cubicTo(-5, 13, -13, 12, -15, 5)
        face.cubicTo(-17, -4, -13, -14, 0, -14)
        CatDraw._stroke_fill(p, face, 1.7)

        # ears
        for side in (-1, 1):
            ex = side * 12
            tw = ear_tw * side * 4
            ear = QPainterPath()
            ear.moveTo(ex - 4 * side, -9)
            ear.lineTo(ex + 1 * side + tw, -21 + tw * 0.5)
            ear.lineTo(ex + 7 * side, -7)
            ear.closeSubpath()
            p.setPen(QPen(P.OUTLINE, 1.2))
            p.setBrush(QBrush(P.FUR_DEEP))
            p.drawPath(ear)
            inner = QPainterPath()
            inner.moveTo(ex - 2.5 * side, -8)
            inner.lineTo(ex + 0.5 * side + tw * 0.4, -17 + tw * 0.4)
            inner.lineTo(ex + 5 * side, -6)
            inner.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(P.EAR_IN))
            p.drawPath(inner)
            p.setBrush(QBrush(P.EAR_INNER))
            p.drawEllipse(QPointF(ex + 1.5 * side, -12 + tw * 0.2), 2.2, 3)

        # eyes
        ey = 0
        for side in (-1, 1):
            ex = side * 6.5
            if blink:
                p.setPen(QPen(P.FUR_DEEP, 2, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                p.drawLine(QPointF(ex - 4.5, ey), QPointF(ex + 4.5, ey))
            elif happy:
                p.setPen(QPen(P.FUR_DEEP, 2, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(QRectF(ex - 5, ey - 5, 10, 8), 0, 180 * 16)
            else:
                p.setPen(QPen(P.OUTLINE, 0.9))
                p.setBrush(QBrush(P.EYE_WHITE))
                p.drawEllipse(QPointF(ex, ey), 5.2, 5.8)
                r = 3.6 if not alert else 4.2
                iris = QRadialGradient(ex, ey - 0.8, r + 1)
                iris.setColorAt(0, P.EYE_BRIGHT)
                iris.setColorAt(0.55, P.EYE)
                iris.setColorAt(1, P.EYE_RING)
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(iris))
                p.drawEllipse(QPointF(ex, ey), r, r + 0.5)
                pw = 1.3 if not alert else 2.0
                pupil = QPainterPath()
                pupil.moveTo(ex, ey - r)
                pupil.cubicTo(ex + pw, ey - r * 0.35, ex + pw, ey + r * 0.35, ex, ey + r)
                pupil.cubicTo(ex - pw, ey + r * 0.35, ex - pw, ey - r * 0.35, ex, ey - r)
                p.setBrush(QBrush(P.PUPIL))
                p.drawPath(pupil)
                p.setBrush(QBrush(P.SHINE))
                p.drawEllipse(QPointF(ex - 1.8, ey - 2), 1.3, 1.3)

        # nose + mouth
        p.setPen(QPen(P.OUTLINE, 0.7))
        p.setBrush(QBrush(P.NOSE))
        nose = QPainterPath()
        nose.moveTo(0, 5.5)
        nose.lineTo(-2.4, 3.2)
        nose.lineTo(2.4, 3.2)
        nose.closeSubpath()
        p.drawPath(nose)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(P.NOSE_SHADOW))
        p.drawEllipse(QPointF(0, 4.2), 1.1, 0.7)

        p.setPen(QPen(P.MOUTH, 1.1, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(0, 5.5), QPointF(0, 6.4))
        if mouth_open:
            p.drawArc(QRectF(-3.8, 5.5, 7.6, 6), 200 * 16, 140 * 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(P.TONGUE))
            p.drawEllipse(QPointF(0, 8.8), 2.4, 1.8)
        else:
            p.drawLine(QPointF(0, 6.4), QPointF(-3.2, 8.8))
            p.drawLine(QPointF(0, 6.4), QPointF(3.2, 8.8))

        # whiskers — three per side, slight curve
        for side in (-1, 1):
            bx = side * 10
            p.setPen(QPen(P.WHISKER, 0.7, Qt.SolidLine, Qt.RoundCap))
            for dy, reach in ((-5, 17), (0, 19), (5, 16)):
                y0 = 3 + dy * 0.12
                wp = QPainterPath()
                wp.moveTo(bx, y0)
                wp.quadTo(bx + side * reach * 0.5, y0 - 1.2,
                          bx + side * reach, y0 + dy * 0.08)
                p.drawPath(wp)

        if purr:
            p.setPen(QPen(QColor(196, 92, 0, 70), 0.8))
            for side in (-1, 1):
                p.drawArc(QRectF(side * 20 - 2, 0, 4, 4), 90 * 16, 90 * 16)

        p.restore()

    # ── poses ───────────────────────────────────────────────────

    @staticmethod
    def _sit(p, tail_ph, blink, ear_tw, breath, head_tilt,
             purr, mouth, happy, alert):
        by = -18 - breath
        CatDraw._shadow(p, 21, 4.5)
        CatDraw._sit_tail(p, tail_ph)

        body = QPainterPath()
        body.addEllipse(QPointF(0, by), 21, 23 + breath * 0.2)
        CatDraw._stroke_fill(p, body, 1.6)

        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(P.BELLY))
        p.drawEllipse(QPointF(2, by + 5), 12, 10)
        p.setBrush(QBrush(P.CHEST))
        p.drawEllipse(QPointF(1, by - 5), 8, 5)

        CatDraw._front_paw(p, -8, by + 17)
        CatDraw._front_paw(p, 8, by + 17)
        CatDraw._collar(p, by - 11)
        CatDraw._head(p, 0, by - 28, blink, ear_tw, head_tilt,
                      purr, mouth, happy, alert)

    @staticmethod
    def _loaf(p, tail_ph, blink, breath, sleeping, happy):
        by = -10 - breath * 0.3
        CatDraw._shadow(p, 27, 4.5)

        tw = math.sin(tail_ph * 0.35) * 4
        tp = QPainterPath()
        tp.moveTo(-24, by + 4)
        tp.cubicTo(-32, by + 7 + tw, -30, by - 1, -16, 0)
        tp.cubicTo(-2, 1, 14, 0, 24, 2)
        p.setPen(QPen(P.OUTLINE, 5.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        p.setPen(QPen(P.FUR_SOFT, 3.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)

        loaf = QPainterPath()
        loaf.addRoundedRect(QRectF(-28, by - 8, 56, 24), 12, 12)
        CatDraw._stroke_fill(p, loaf, 1.6)

        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(P.BELLY))
        p.drawEllipse(QPointF(0, by + 3), 18, 6)

        CatDraw._front_paw(p, -10, by + 10, 7, 5)
        CatDraw._front_paw(p, 10, by + 10, 7, 5)

        tilt = -0.15 if sleeping else 0
        CatDraw._head(p, 4, by - 14, blink or sleeping, 0, tilt,
                      False, False, happy, False)

        if sleeping:
            p.setPen(QPen(QColor(170, 164, 220, 180), 1.4))
            for dx, dy, sz in ((20, -24, 9), (26, -32, 7), (31, -38, 6)):
                p.setFont(QFont("Sans", sz, QFont.Bold))
                p.drawText(QPointF(4 + dx, by - 14 + dy), "z")

    @staticmethod
    def _stand(p, walk, tail_ph, blink, ear_tw, breath, head_tilt,
               crouch, mouth, purr, happy, alert, stretching):
        blen = 52 + stretching * 12
        by = -20 - breath + crouch * 7
        bh = 17 + breath * 0.2
        CatDraw._shadow(p, blen * 0.36, 4.5)
        CatDraw._tail(p, -blen * 0.38, by - 2, tail_ph)

        phases = [math.sin(walk + o) * 7 for o in (0, math.pi, math.pi * 0.5, math.pi * 1.5)]
        bx = -blen * 0.4
        CatDraw._leg(p, bx - 3, by + bh * 0.45, 20 - crouch * 7, phases[0], True)
        CatDraw._leg(p, bx + 5, by + bh * 0.45, 20 - crouch * 7, phases[1], True)

        body = QPainterPath()
        body.moveTo(bx, by + 2)
        body.cubicTo(bx - 3, by - bh - 1, blen * 0.4, by - bh - 2, blen * 0.42, by + 1)
        body.cubicTo(blen * 0.42, by + bh + 1, bx, by + bh, bx, by + 2)
        p.setPen(QPen(P.OUTLINE, 1.6))
        g = CatDraw._fur(blen * 0.08, by - 4, blen * 0.42)
        p.setBrush(QBrush(g))
        p.drawPath(body)

        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(P.BELLY))
        p.drawEllipse(QPointF(blen * 0.05, by + bh * 0.35), blen * 0.16, bh * 0.35)

        fx = blen * 0.26
        CatDraw._leg(p, fx - 3, by + bh * 0.45, 20 - crouch * 7, phases[2], False)
        CatDraw._leg(p, fx + 5, by + bh * 0.45, 20 - crouch * 7, phases[3], False)

        CatDraw._head(p, blen * 0.34, by - bh * 0.15 + head_tilt * 2,
                      blink, ear_tw, head_tilt, purr, mouth, happy, alert)

    @staticmethod
    def _tail(p, bx, by, phase):
        w = math.sin(phase) * 22
        tp = QPainterPath()
        tp.moveTo(bx, by)
        tp.cubicTo(bx - 8, by - 16 + w * 0.25, bx - 16, by - 34 + w, bx - 12, by - 48)
        p.setPen(QPen(P.OUTLINE, 6.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        p.setPen(QPen(P.FUR_SOFT, 4.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        p.setPen(QPen(P.TAIL_TIP, 3, Qt.SolidLine, Qt.RoundCap))
        p.drawPoint(tp.pointAtPercent(1.0))

    @staticmethod
    def _sit_tail(p, phase):
        tw = math.sin(phase) * 9
        tp = QPainterPath()
        tp.moveTo(-17, -5)
        tp.cubicTo(-25, -1 + tw, -27, 9, -15, 7)
        tp.cubicTo(-3, 5, 12, 3, 22, 4)
        p.setPen(QPen(P.OUTLINE, 5.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)
        p.setPen(QPen(P.FUR_SOFT, 3.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tp)

    @staticmethod
    def _leg(p, lx, ly, length, phase, is_back):
        paw_x = lx + phase
        thick = 4.8 if is_back else 5.4
        col = P.FUR_DEEP if is_back else P.FUR_SOFT
        p.setPen(QPen(P.OUTLINE, thick + 1.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(lx, ly), QPointF(paw_x, 0))
        p.setPen(QPen(col, thick, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(lx, ly), QPointF(paw_x, 0))
        if not is_back:
            p.setPen(QPen(P.OUTLINE, 1))
            p.setBrush(QBrush(P.FUR_GLOW))
            p.drawEllipse(QPointF(paw_x, 0), 4.8, 2.6)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(P.PAD))
            p.drawEllipse(QPointF(paw_x, 0.4), 2.6, 1.5)


def make_tray_icon():
    sz = 32
    pix = QPixmap(sz, sz)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)

    # head
    g = QRadialGradient(16, 17, 14)
    g.setColorAt(0, P.FUR_GLOW)
    g.setColorAt(0.5, P.FUR_SOFT)
    g.setColorAt(1, P.FUR)
    p.setPen(QPen(P.OUTLINE, 1.2))
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(16, 19), 12, 10.5)

    for side in (-1, 1):
        ear = QPainterPath()
        ear.moveTo(16 + side * 6, 11)
        ear.lineTo(16 + side * 12, 2.5)
        ear.lineTo(16 + side * 14, 11)
        ear.closeSubpath()
        p.setBrush(QBrush(P.FUR_DEEP))
        p.drawPath(ear)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(P.EAR_IN))
        inner = QPainterPath()
        inner.moveTo(16 + side * 7, 10)
        inner.lineTo(16 + side * 11, 5)
        inner.lineTo(16 + side * 12.5, 10)
        inner.closeSubpath()
        p.drawPath(inner)
        p.setPen(QPen(P.OUTLINE, 1.2))

    # collar
    p.setPen(Qt.NoPen)
    cg = QLinearGradient(10, 24, 10, 27)
    cg.setColorAt(0, P.COLLAR)
    cg.setColorAt(1, P.COLLAR_SHADE)
    p.setBrush(QBrush(cg))
    p.drawRoundedRect(QRectF(9.5, 24, 13, 3), 1.5, 1.5)
    p.setBrush(QBrush(P.BELL))
    p.drawEllipse(QPointF(16, 27.5), 1.8, 1.8)

    # eyes
    for side in (-1, 1):
        ex = 16 + side * 5.2
        p.setBrush(QBrush(P.EYE_WHITE))
        p.setPen(QPen(P.OUTLINE, 0.6))
        p.drawEllipse(QPointF(ex, 18), 3.6, 4)
        eg = QRadialGradient(ex, 17.2, 3)
        eg.setColorAt(0, P.EYE_BRIGHT)
        eg.setColorAt(1, P.EYE)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(eg))
        p.drawEllipse(QPointF(ex, 18), 2.6, 3)
        pupil = QPainterPath()
        pupil.moveTo(ex, 15.8)
        pupil.cubicTo(ex + 0.7, 16.8, ex + 0.7, 19.2, ex, 20.2)
        pupil.cubicTo(ex - 0.7, 19.2, ex - 0.7, 16.8, ex, 15.8)
        p.setBrush(QBrush(P.PUPIL))
        p.drawPath(pupil)
        p.setBrush(QBrush(P.SHINE))
        p.drawEllipse(QPointF(ex - side * 0.8, 16.6), 0.55, 0.55)

    p.setBrush(QBrush(P.NOSE))
    p.setPen(QPen(P.OUTLINE, 0.5))
    nose = QPainterPath()
    nose.moveTo(16, 21.8)
    nose.lineTo(14.7, 20.3)
    nose.lineTo(17.3, 20.3)
    nose.closeSubpath()
    p.drawPath(nose)

    p.end()
    return QIcon(pix)