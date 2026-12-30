"""Abertura do Bridge. O painel já está montado atrás da animação."""
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from app.ui import theme
from app.ui.illustration import paint_bridge


class BridgeIntro(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.setAccessibleName("Abertura do JH Bridge. Pressione Esc para pular.")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setGeometry(owner.rect())
        owner.installEventFilter(self)
        self.progress = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(1640)
        self.anim.valueChanged.connect(self.frame)
        self.anim.finished.connect(self.finish)
        self.show()
        self.raise_()
        self.setFocus()
        self.anim.start()

    def frame(self, value):
        self.progress = value
        self.update()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def finish(self):
        self.anim.stop()
        self.parentWidget().removeEventFilter(self)
        self.hide()
        self.deleteLater()

    def mousePressEvent(self, event):
        self.finish()

    def keyPressEvent(self, event):
        self.finish()

    def paintEvent(self, event):
        def ease(a, b):
            t = min(1., max(0., (self.progress - a) / (b - a)))
            return t * t * (3 - 2 * t)

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        visible = 1 - ease(.81, 1)
        p.setOpacity(visible)
        p.fillRect(self.rect(), QColor(theme.DEEP))
        # O cenário sobe em planos enquanto o traço da marca se completa.
        p.save()
        reveal = ease(0, .64)
        p.setOpacity(visible * reveal)
        scale = min(self.width()/560, self.height()/455)
        p.translate(self.width() - 420*scale, self.height() - (183 + 17*reveal)*scale)
        p.scale(scale, scale)
        paint_bridge(p, reveal)
        p.restore()
        p.translate(self.width()/2, self.height()/2 - 40 - 10*ease(.81, 1))
        p.setPen(QPen(QColor(theme.IVORY), 5, Qt.SolidLine, Qt.RoundCap))
        width = 64 * ease(0, .32)
        p.drawLine(QPointF(-width, 0), QPointF(width, 0))
        for x in (-46, 46):
            p.drawLine(QPointF(x, 0), QPointF(x, 21 * ease(.15, .34)))
        arc = QPainterPath(QPointF(-46, 0))
        arc.quadTo(0, -80, 46, 0)
        t = ease(.18, .59)
        path = QPainterPath(arc.pointAtPercent(0))
        for i in range(1, 61):
            path.lineTo(arc.pointAtPercent(i*t/60))
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#F1C073"))
        r = 9 * ease(.32, .55)
        p.drawEllipse(QPointF(0, -40 - 24*(1 - ease(.28, .55))), r, r)
        for text, font, y, a in [
            ("JH Bridge", QFont(theme.serif_family(), 39, QFont.Bold), 23, .27),
            ("Seu trabalho, mais claro.", QFont(theme.sans_family(), 12), 87, .44),
        ]:
            k = ease(a, a+.24)
            p.setOpacity(visible*k)
            p.setFont(font)
            p.setPen(QColor(theme.IVORY if y == 23 else "#D1DFCF"))
            p.drawText(QRectF(-260, y + 10*(1-k), 520, 72 if y == 23 else 36), Qt.AlignCenter, text)
        p.resetTransform()
        p.setOpacity(visible * ease(.36, .6))
        p.setPen(QColor("#CBDBD0"))
        p.setFont(theme.sans_font(9))
        p.drawText(28, self.height()-26, "Esc para pular")
        p.end()
