"""Componentes próprios do JH Bridge (desenho leve com QPainter e widgets Qt)."""
from __future__ import annotations

from PySide6.QtCore import Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QToolTip, QVBoxLayout, QWidget,
)

from app.core.money import format_brl, format_percent
from app.ui import theme


# ------------------------------------------------------------------ marca
class BridgeMark(QWidget):
    """Símbolo vetorial da marca: uma ponte mínima (ligação entre dois lados)."""

    def __init__(self, size: int = 34, color: str | None = None, parent=None):
        super().__init__(parent)
        self._size = size
        self._color = color or theme.FOREST
        self.setFixedSize(size, int(size * 0.72))
        self.setAccessibleName("Símbolo do JH Bridge: uma ponte")

    def sizeHint(self) -> QSize:
        return QSize(self._size, int(self._size * 0.72))

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(self._color))
        pen.setWidthF(max(1.8, self._size / 17))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)

        deck_y = h * 0.70
        left_x, right_x = w * 0.16, w * 0.84
        # tabuleiro
        p.drawLine(QPointF(w * 0.03, deck_y), QPointF(w * 0.97, deck_y))
        # arco da ponte
        path = QPainterPath()
        path.moveTo(QPointF(left_x, deck_y))
        path.quadTo(QPointF(w * 0.5, h * 0.02), QPointF(right_x, deck_y))
        p.drawPath(path)
        # pilares
        p.drawLine(QPointF(left_x, deck_y), QPointF(left_x, h * 0.96))
        p.drawLine(QPointF(right_x, deck_y), QPointF(right_x, h * 0.96))
        # ponto de conexão (âmbar)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.GOLD_DOT))
        r = max(2.0, self._size * 0.075)
        p.drawEllipse(QPointF(w * 0.5, h * 0.27), r, r)
        p.end()


class HeaderCombo(QComboBox):
    """Seletor nativo com os símbolos do cabeçalho em coordenadas lógicas."""

    def __init__(self, name: str, tooltip: str, *, calendar: bool = False):
        super().__init__()
        self._calendar = calendar
        self.setObjectName("HeaderCombo")
        self.setAccessibleName(name)
        self.setToolTip(tooltip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.setMinimumWidth(184 if calendar else 190)
        self.setMaximumWidth(184 if calendar else 248)
        self.setFixedHeight(34)

    def showPopup(self):
        # O menu também precisa acomodar os nomes longos e as ações de cadastro.
        content_width = self.view().sizeHintForColumn(0) + 28
        self.view().setMinimumWidth(max(self.width(), min(content_width, 520)))
        super().showPopup()

    def initStyleOption(self, option):
        super().initStyleOption(option)
        option.currentText = self.fontMetrics().elidedText(
            option.currentText, Qt.ElideRight, max(0, self.width() - 54))

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = theme.FOREST if self.isEnabled() else theme.NEUTRAL
        p.setPen(QPen(QColor(color), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.translate(8, (self.height() - 16) / 2)
        if self._calendar:
            p.drawRoundedRect(QRectF(1.5, 3, 13, 11.5), 1.5, 1.5)
            p.drawLine(2, 6, 14, 6)
            for x in (5, 11):
                p.drawLine(x, 1, x, 4)
            p.drawLine(5, 10, 7, 10)
        else:
            # Fachada, toldo e porta.
            shop = QPainterPath(QPointF(2.5, 8))
            for x, y in [(2.5, 14), (6.5, 14), (6.5, 10), (9.5, 10),
                         (9.5, 14), (13.5, 14), (13.5, 8)]:
                shop.lineTo(x, y)
            shop.moveTo(1, 6)
            shop.lineTo(3, 2)
            shop.lineTo(13, 2)
            shop.lineTo(15, 6)
            for x in (15, 10.33, 5.66):
                shop.cubicTo(x, 9, x - 4.66, 9, x - 4.66, 6)
            p.drawPath(shop)
        p.translate(self.width() - 23, 8)
        if self.view().isVisible():
            p.scale(1, -1)
        p.drawLine(-4, -2, 0, 2)
        p.drawLine(0, 2, 4, -2)
        p.end()


class BrandLockup(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(BridgeMark(40, theme.IVORY))
        word = QLabel("JH Bridge")
        word.setObjectName("BrandWord")
        dot = QLabel(".")
        dot.setObjectName("BrandDot")
        lay.addWidget(word)
        lay.addWidget(dot)
        lay.setAlignment(Qt.AlignVCenter)


# ------------------------------------------------------------------ primitivos
def btn(text: str, kind: str = "Ghost", tooltip: str | None = None) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.StrongFocus)
    if tooltip:
        b.setToolTip(tooltip)
    return b


def hline(soft: bool = False) -> QFrame:
    f = QFrame()
    f.setObjectName("RuleSoft" if soft else "Rule")
    f.setFrameShape(QFrame.NoFrame)
    f.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return f


def label(text: str, object_name: str = "Body", wrap: bool = True, rich: bool = False) -> QLabel:
    lb = QLabel(text)
    lb.setObjectName(object_name)
    lb.setWordWrap(wrap)
    lb.setTextFormat(Qt.RichText if rich else Qt.PlainText)
    lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lb


class PageHeader(QWidget):
    def __init__(self, eyebrow: str, title: str, lead: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        lay.setSpacing(4)
        eb = label(eyebrow.upper(), "Eyebrow", wrap=False)
        t = label(title, "PageTitle", wrap=True)
        lay.addWidget(eb)
        lay.addWidget(t)
        if lead:
            lay.addWidget(label(lead, "PageLead"))


class SectionTitle(QWidget):
    def __init__(self, title: str, kicker: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 2)
        lay.setSpacing(2)
        if kicker:
            lay.addWidget(label(kicker.upper(), "SubTitle", wrap=False))
        lay.addWidget(label(title, "SectionTitle"))


class MetricBlock(QWidget):
    """Indicador integrado ao texto: rótulo pequeno, número serifado, observação."""

    def __init__(self, title: str, value: str, note: str = "", negative: bool = False,
                 status: str | None = None, parent=None):
        super().__init__(parent)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 2, 4, 2)
        self.lay.setAlignment(Qt.AlignTop)
        self.lay.setSpacing(5)
        self.title_label = label(title.upper(), "SubTitle", wrap=True)
        self.value_label = label(value, "SerifNumberNeg" if negative else "SerifNumber", wrap=False)
        self.lay.addWidget(self.title_label)
        self.lay.addWidget(self.value_label)
        if note:
            self.note_label = label(note, "Small", wrap=True)
            self.lay.addWidget(self.note_label)
        else:
            self.note_label = None
        if status:
            self.status_label = label(status, "Small", wrap=True)
            self.lay.addWidget(self.status_label)
        else:
            self.status_label = None

    def set_value(self, value: str, negative: bool = False):
        self.value_label.setText(value)
        self.value_label.setObjectName("SerifNumberNeg" if negative else "SerifNumber")
        self.value_label.style().unpolish(self.value_label)
        self.value_label.style().polish(self.value_label)


class Pill(QLabel):
    """Etiqueta de estado. Sempre usa texto e símbolo, não só cor."""

    STYLES = {
        "good": (f"color:{theme.FOREST}; background:{theme.SAGE};", "● "),
        "warn": (f"color:{theme.AMBER}; background:{theme.AMBER_BG};", "▲ "),
        "bad": (f"color:{theme.RED}; background:{theme.RED_BG};", "■ "),
        "info": (f"color:{theme.INK}; background:#ECEAE0;", "○ "),
        "neutral": (f"color:{theme.NEUTRAL}; background:transparent; border:1px solid {theme.BORDER};", ""),
    }

    def __init__(self, text: str, kind: str = "info", parent=None):
        super().__init__(parent)
        self.setObjectName("Pill")
        self.set_kind(text, kind)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setWordWrap(False)
        self.setTextFormat(Qt.PlainText)

    def set_kind(self, text: str, kind: str):
        style, glyph = self.STYLES.get(kind, self.STYLES["info"])
        self.setText(glyph + text)
        self.setStyleSheet(
            f"QLabel#Pill {{ {style} font-size:11px; font-weight:600; padding:3px 9px; border-radius:9px; }}"
        )


class InfoNote(QFrame):
    def __init__(self, text: str, kind: str = "info", title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName({"info": "Inset", "warn": "InsetAmber", "bad": "InsetRed"}.get(kind, "Inset"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(3)
        if title:
            lay.addWidget(label(title, "SectionTitle"))
        self.body = label(text, "Body")
        lay.addWidget(self.body)


class EmptyState(QWidget):
    def __init__(self, title: str, text: str, action_text: str | None = None, on_action=None, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 26, 0, 20)
        lay.setSpacing(8)
        t = label(title, "BigStatement")
        t.setWordWrap(True)
        lay.addWidget(t)
        lay.addWidget(label(text, "Body"))
        if action_text and on_action:
            b = btn(action_text, "Primary")
            b.clicked.connect(on_action)
            row = QHBoxLayout()
            row.addWidget(b)
            row.addStretch(1)
            lay.addLayout(row)


class Expandable(QWidget):
    """Revelação suave de detalhes ('Como chegamos a essa conclusão')."""

    def __init__(self, title: str, content: QWidget | None = None, parent=None):
        super().__init__(parent)
        self._open = False
        self._height = QPropertyAnimation(self, b"maximumHeight", self)
        self._height.setDuration(185)
        self._height.setEasingCurve(QEasingCurve.OutCubic)
        self._height.finished.connect(self._settled)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(4)
        self.toggle = QPushButton("＋  " + title)
        self.toggle.setObjectName("Quiet")
        self.toggle.setCursor(Qt.PointingHandCursor)
        self.toggle.setStyleSheet(
            f"QPushButton#Quiet {{ text-align:left; padding:4px 0; font-size:12px; font-weight:600; }}"
        )
        self.toggle.clicked.connect(self.toggle_open)
        lay.addWidget(self.toggle, alignment=Qt.AlignLeft)
        self.content = content or QWidget()
        self.content.setVisible(False)
        lay.addWidget(self.content)
        self._content_layout = QVBoxLayout(self.content)
        self._content_layout.setContentsMargins(16, 2, 0, 6)
        self._content_layout.setSpacing(4)

    def add_widget(self, w: QWidget):
        self._content_layout.addWidget(w)

    def set_open(self, is_open: bool):
        if is_open == self._open:
            return
        self._open = is_open
        base = self.toggle.text()[3:].strip()
        self.toggle.setText(("－  " if is_open else "＋  ") + base)
        self._height.stop()
        start = self.height()
        self.content.show()
        if not theme.Motion.enabled or not self.isVisible():
            self._settled()
            return
        self.layout().activate()
        end = self.layout().totalHeightForWidth(self.width()) if is_open else self.toggle.height() + 8
        if end <= 0:
            end = self.sizeHint().height()
        self._height.setStartValue(start)
        self._height.setEndValue(end)
        self._height.start()

    def _settled(self):
        self.content.setVisible(self._open)
        self.setMaximumHeight(16777215)

    def toggle_open(self):
        self.set_open(not self._open)


# ------------------------------------------------------------------ barras e gráficos
class AnimatedBar(QWidget):
    """Barra horizontal com preenchimento animado (120-200 ms)."""

    def __init__(self, value: float = 0.0, height: int = 8, color: str | None = None,
                 track: str = theme.SAGE, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._target = max(0.0, min(1.0, float(value)))
        self._color = QColor(color or theme.FOREST)
        self._track = QColor(track)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._anim: QPropertyAnimation | None = None
        if theme.Motion.enabled and self._target > 0:
            self.animate_to(self._target)
        else:
            self._value = self._target

    def get_value(self) -> float:
        return self._value

    def set_value(self, v: float):
        self._value = max(0.0, min(1.0, float(v)))
        self.update()

    value = Property(float, get_value, set_value)

    def animate_to(self, target: float, duration: int = theme.DURATION_MS):
        target = max(0.0, min(1.0, float(target)))
        if not theme.Motion.enabled:
            self.set_value(target)
            return
        anim = QPropertyAnimation(self, b"value", self)
        anim.setDuration(duration)
        anim.setStartValue(self._value)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim = anim
        anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(self._track)
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        fw = w * self._value
        if fw > 0.5:
            p.setBrush(self._color)
            p.drawRoundedRect(QRectF(0, 0, max(fw, h), h), h / 2, h / 2)
        p.end()


class RevealChart(QWidget):
    """O desenho acompanha a entrada da página. Os dados nunca são interpolados."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.progress = 1.0
        self._reveal = QVariantAnimation(self)
        self._reveal.setDuration(200)
        self._reveal.setStartValue(0.)
        self._reveal.setEndValue(1.)
        self._reveal.setEasingCurve(QEasingCurve.OutCubic)
        self._reveal.valueChanged.connect(self._frame)

    def _frame(self, progress):
        self.progress = progress
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._reveal.stop()
        self.progress = 1.
        if theme.Motion.enabled:
            self.progress = 0.
            self._reveal.start()


class MonthlyChart(RevealChart):
    """Evolução mensal: barras de faturamento com marca de resultado. Sem biblioteca pesada."""

    def __init__(self, data: list[dict], height: int = 190, parent=None):
        super().__init__(parent)
        self.data = data or []
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self._bar_rects: list[tuple[QRectF, dict]] = []
        self.setAccessibleName("Gráfico de evolução mensal: faturamento e resultado estimado")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        left, right, top, bottom = 8, 8, 24, 26
        plot_w, plot_h = w - left - right, h - top - bottom
        p.fillRect(self.rect(), QColor(theme.PAPER))
        p.setPen(QPen(QColor(theme.BORDER_SOFT), 1))
        high = max([max(d.get("revenue_cents") or 0, d.get("result_cents") or 0) for d in self.data] + [0])
        low = min([d.get("result_cents") or 0 for d in self.data] + [0])
        span = max(1, high-low)
        base_y = top + plot_h * (1 + low/span)
        for j in range(1, 4):
            y = int(top + plot_h*j/4)
            p.drawLine(left, y, w-right, y)
        p.setPen(QPen(QColor(theme.BORDER), 1.2))
        p.drawLine(left, int(base_y), w-right, int(base_y))
        n = max(1, len(self.data))
        slot = plot_w / n
        bar_w = min(34.0, slot * 0.42)
        self._bar_rects = []
        small = QFont(theme.sans_family())
        small.setPointSizeF(8.5)
        val_font = QFont(theme.serif_family())
        val_font.setPointSizeF(9)
        p.setFont(small)
        for i, d in enumerate(self.data):
            cx = left + slot * i + slot / 2
            p.setPen(QColor(theme.NEUTRAL))
            p.drawText(QRectF(cx - slot / 2, top + plot_h + 6, slot, 18), Qt.AlignHCenter | Qt.AlignTop, d.get("label", ""))
            if not d.get("has_data"):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#EFECE1"))
                p.drawRoundedRect(QRectF(cx - bar_w / 2, base_y - 4, bar_w, 4), 2, 2)
                continue
            rev = max(d.get("revenue_cents") or 0, 0)
            res = d.get("result_cents") or 0
            t = max(0., min(1., self.progress*1.36 - .36*i/max(1, n-1)))
            rev_h = plot_h * (rev/span) * t
            r1 = QRectF(cx - bar_w / 2, base_y - rev_h, bar_w, rev_h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.SAGE_DEEP if res >= 0 else "#E5D7D3"))
            p.drawRoundedRect(r1, 1.5, 1.5)
            res_h = plot_h * (res/span) * t
            if res:
                r2 = QRectF(cx - bar_w/2, base_y - max(0, res_h), bar_w, abs(res_h))
                p.setBrush(QColor(theme.FOREST if res > 0 else theme.RED))
                p.drawRoundedRect(r2, 1.5, 1.5)
            self._bar_rects.append((QRectF(cx - slot / 2, top, slot, plot_h), d))
            # valor de faturamento no topo da barra
            p.setOpacity(t)
            p.setFont(val_font)
            p.setPen(QColor(theme.FOREST))
            txt = format_brl(rev).replace("R$ ", "")
            p.drawText(QRectF(cx - slot / 2, base_y - max(rev_h, res_h) - 18, slot, 16), Qt.AlignHCenter | Qt.AlignBottom, txt)
            p.setOpacity(1.)
            p.setFont(small)
        p.end()

    def mouseMoveEvent(self, event):
        pos = event.position()
        for rect, d in self._bar_rects:
            if rect.contains(pos):
                if d.get("has_data"):
                    tip = (f"{d.get('label')}\nFaturamento: {format_brl(d.get('revenue_cents'))}\n"
                           f"Resultado estimado: {format_brl(d.get('result_cents'))}\n"
                           f"Despesas: {format_brl(d.get('expenses_cents'))}")
                else:
                    tip = f"{d.get('label')}\nSem registros"
                QToolTip.showText(event.globalPosition().toPoint(), tip, self)
                return
        QToolTip.hideText()


class DistributionBar(RevealChart):
    """Distribuição do faturamento: custos variáveis, despesas fixas e resultado.

    Usada na educação contextual (R$ 100 vendidos) e na página Meu dinheiro.
    """

    COLORS = {"variable": "#8FA893", "fixed": theme.FOREST, "result": theme.GOLD_DOT, "negative": theme.RED}

    def __init__(self, segments: list[dict] | None = None, height: int = 34, parent=None):
        super().__init__(parent)
        self.segments = segments or []
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("Barra de distribuição das vendas")

    def set_segments(self, segments: list[dict]):
        self.segments = segments
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if not self.segments:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.SAGE))
            p.drawRoundedRect(QRectF(0, 2, w, h - 4), 3, 3)
            p.end()
            return
        total = sum(max(s.get("share", 0), 0) for s in self.segments) or 1
        x = 0.0
        font = QFont(theme.sans_family())
        font.setPointSizeF(8.5)
        font.setBold(True)
        p.setFont(font)
        p.setClipRect(QRectF(0, 0, w*self.progress, h))
        for s in self.segments:
            sw = w * (max(s.get("share", 0), 0) / total)
            if sw <= 0:
                continue
            color = QColor(s.get("color") or self.COLORS.get(s.get("kind", "variable"), "#8FA893"))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRect(QRectF(x, 2, max(sw - 1.5, 1), h - 4))
            label_txt = s.get("label", "")
            if label_txt and sw > p.fontMetrics().horizontalAdvance(label_txt) + 12:
                p.setPen(QColor(theme.IVORY if s.get("kind") in {"fixed", "negative"} else theme.INK))
                p.drawText(QRectF(x + 6, 2, sw - 12, h - 4), Qt.AlignVCenter | Qt.AlignLeft, label_txt)
            x += sw
        p.end()


# ------------------------------------------------------------------ página com rolagem
class ScrollPage(QScrollArea):
    """Página com área ampla de leitura. Conteúdo centralizado em coluna de até 1220 px."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PageScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        inner = QWidget()
        inner.setObjectName("ScrollInner")
        hl = QHBoxLayout(inner)
        hl.setContentsMargins(24, 22, 24, 44)
        hl.setSpacing(0)
        hl.addStretch(1)
        self.content = QWidget()
        self.content.setObjectName("PageRoot")
        self.content.setMaximumWidth(1220)
        self.content.setFixedWidth(1220)
        self.content.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.v = QVBoxLayout(self.content)
        self.v.setContentsMargins(2, 0, 2, 0)
        self.v.setSpacing(14)
        hl.addWidget(self.content, 0, Qt.AlignTop)
        hl.addStretch(1)
        self.setWidget(inner)

    def _fit_content(self):
        avail = self.viewport().width() - 48
        self.content.setFixedWidth(max(320, self.v.minimumSize().width(), min(1220, avail)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "content"):
            self._fit_content()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "content"):
            self._fit_content()

    def clear(self):
        while self.v.count():
            item = self.v.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                _clear_layout(item.layout())


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


class Toast(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setTextFormat(Qt.PlainText)
        self.setMaximumWidth(640)
        self.setWordWrap(True)
        self.setVisible(False)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._hide)

    def show_message(self, text: str, msec: int = 3600):
        self.setText(text)
        self.adjustSize()
        self.setVisible(True)
        theme.fade_in(self, 150)
        self.raise_()
        self._timer.start(msec)

    def _hide(self):
        if theme.Motion.enabled:
            eff = self.graphicsEffect()
            if eff is not None:
                anim = QPropertyAnimation(eff, b"opacity", self)
                anim.setDuration(150)
                anim.setStartValue(eff.opacity())
                anim.setEndValue(0.0)
                anim.finished.connect(self._finish_hide)
                self._anim = anim
                anim.start()
                return
        self._finish_hide()

    def _finish_hide(self):
        self.setVisible(False)
        self.setGraphicsEffect(None)
