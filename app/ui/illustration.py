"""Paisagem vetorial da marca e indicador deslizante da navegação."""
from __future__ import annotations

from math import sin

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from app.ui import theme


class BridgeLandscape(QWidget):
    """A ponte é desenhada em planos independentes, no espaço reservado pela página."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setMinimumHeight(146)
        self.progress = 1.
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(200)
        self.anim.setStartValue(0.)
        self.anim.setEndValue(1.)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._frame)

    def _frame(self, t):
        self.progress = t
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.anim.stop()
        self.progress = 0. if theme.Motion.enabled else 1.
        if theme.Motion.enabled:
            self.anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / 420, self.height() / 200)
        paint_bridge(p, self.progress, (self.height()/200)/(self.width()/420))
        p.end()


def paint_bridge(p: QPainter, t: float, ratio: float = 1.):
    """Coordenadas lógicas de 420 × 200. A paisagem dispensa arquivos externos."""
    p.save()
    p.setPen(Qt.NoPen)
    sky = QLinearGradient(0, 2, 0, 160)
    sky.setColorAt(0, QColor(theme.DEEP))
    sky.setColorAt(1, QColor("#4C7862"))
    p.fillRect(QRectF(0, 0, 420, 200), sky)
    p.setBrush(QColor("#F1C073"))
    p.drawEllipse(QPointF(296, 62 + 22 * (1-t)), 30*ratio, 30)
    p.setPen(QPen(QColor("#D7E3C8"), 1.35, Qt.SolidLine, Qt.RoundCap))
    for x, y in [(195, 49), (215, 36), (232, 55)]:
        x -= 15 * (1-t)
        bird = QPainterPath(QPointF(x, y))
        bird.quadTo(x+4, y, x+7, y+4)
        bird.quadTo(x+9, y, x+14, y-1)
        p.drawPath(bird)
    p.setPen(Qt.NoPen)
    for i, (color, y, a, b) in enumerate([
        ("#749882", 101, 24, 69), ("#487460", 112, 18, 47), ("#315D50", 128, 19, 54),
    ]):
        ridge = QPainterPath(QPointF(0, 154))
        for x in range(0, 426, 5):
            u = x + 53*i + 12*(i+1)*(1-t)
            ridge.lineTo(x, y + a*sin(u/b) + 5*sin(u/18) + 2*sin(u/9))
        ridge.lineTo(425, 154)
        p.fillPath(ridge, QColor(color))
    water = QLinearGradient(0, 141, 0, 200)
    water.setColorAt(0, QColor("#73988A"))
    water.setColorAt(1, QColor("#2D584C"))
    p.fillRect(QRectF(0, 141, 420, 59), water)
    for i in range(13):
        p.fillRect(QRectF(282 + 10*sin(i*2.3+t), 144+i*4, 32+18*sin(i*1.4), 1.4), QColor("#E4C58B"))
    for i in range(32):
        p.fillRect(QRectF((i*139)%417, 144+(i*23)%56, 9+(i*17)%32, 1), QColor("#77AC9C"))
    # Arcos vazados, com uma segunda face deslocada para sugerir profundidade.
    p.save()
    p.translate(0, 8*(1-t))
    for dx, dy, color in [(5, 4, "#163B33"), (0, 0, "#AEC3A0")]:
        p.save()
        p.translate(dx, dy)
        bridge = QPainterPath(QPointF(44, 149))
        for i in range(5):
            x = 44 + 80*i
            bridge.lineTo(x+6, 149)
            bridge.lineTo(x+6, 137)
            bridge.cubicTo(x+6, 77, x+74, 77, x+74, 137)
            bridge.lineTo(x+74, 149)
            bridge.lineTo(x+80, 149)
        bridge.lineTo(444, 82)
        bridge.lineTo(44, 82)
        bridge.closeSubpath()
        p.fillPath(bridge, QColor(color))
        p.restore()
    p.fillRect(QRectF(42, 81, 382, 4), QColor("#F0DDAC"))
    for i in range(39):
        p.fillRect(QRectF(44 + i*10, 75, 1.4, 6), QColor("#BDD0AF"))
    p.fillRect(QRectF(42, 75, 382, 1.5), QColor("#F0DDAC"))
    p.restore()
    for side in (0, 1):
        p.save()
        if side:
            p.translate(455, 27)
            p.scale(-.66, .86)
        bank = QPainterPath(QPointF(0, 61))
        bank.cubicTo(116, 70, 82, 177, 222, 189)
        bank.lineTo(254, 209)
        bank.lineTo(0, 209)
        p.fillPath(bank, QColor("#133E34"))
        p.restore()
    fade = QLinearGradient(0, 0, 148, 0)
    fade.setColorAt(0, QColor(theme.DEEP))
    fade.setColorAt(1, QColor(20, 58, 46, 0))
    p.fillRect(QRectF(0, 0, 148, 200), fade)
    p.restore()


class NavRail(QWidget):
    """Sublinhado que desliza entre as abas e acompanha redimensionamentos."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.target = None
        self.line = QRectF()
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(185)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self._move)

    def _move(self, rect):
        self.line = rect
        self.update()

    def select(self, button):
        self.anim.stop()
        self.target = button
        target = self._target_rect()
        if theme.Motion.enabled and self.isVisible() and not self.line.isEmpty() and button:
            self.anim.setStartValue(self.line)
            self.anim.setEndValue(target)
            self.anim.start()
        else:
            self._move(target)

    def _target_rect(self):
        if self.target is None:
            return QRectF()
        rect = self.target.geometry()
        return QRectF(rect.x()+8, self.height()-3, max(1, rect.width()-16), 3)

    def paintEvent(self, event):
        if not self.target:
            return
        if self.anim.state() == QVariantAnimation.Stopped:
            self.line = self._target_rect()
        p = QPainter(self)
        p.fillRect(self.line, QColor(theme.FOREST))
        p.end()
