"""Identidade visual do JH Bridge: paleta editorial, tipografia, folha de estilo e movimento.

Direção: editorial, elegante, acolhedora. Marfim de fundo, verde-floresta para ação e
destaque, tipografia serifada nos títulos e números, sans-serif no corpo do texto.
Nada de menu lateral, cartões repetitivos ou ícones em excesso.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

# ------------------------------------------------------------------ paleta
IVORY = "#F7F6F0"
PAPER = "#FBFAF5"
DEEP = "#143A2E"
FOREST = "#25483B"
FOREST_DARK = "#1B372D"
GREEN2 = "#52735C"
SAGE = "#E8EEE7"
SAGE_DEEP = "#D6E1D8"
INK = "#252B28"
NEUTRAL = "#606E65"
BORDER = "#DAD6C6"
BORDER_SOFT = "#E7E3D5"
AMBER = "#895409"
AMBER_BG = "#F5EAD6"
RED = "#9B3B2E"
RED_BG = "#F4E2DE"
WHITE = "#FFFFFF"
GOLD_DOT = "#C28B2C"

DURATION_MS = 170


class Motion:
    """Controla animações. Pode ser desligado por configuração ou variável de ambiente."""

    enabled: bool = True

    @classmethod
    def init(cls, enabled: bool) -> None:
        env = os.environ.get("JHBRIDGE_REDUCE_MOTION")
        cls.enabled = bool(enabled) and env not in {"1", "true", "True"}


def serif_family() -> str:
    families = set(QFontDatabase.families())
    for name in ("Georgia", "Palatino Linotype", "Cambria"):
        if name in families:
            return name
    return "Times New Roman"


def sans_family() -> str:
    families = set(QFontDatabase.families())
    for name in ("Segoe UI", "Calibri", "Arial"):
        if name in families:
            return name
    return "Arial"


def app_font() -> QFont:
    f = QFont(sans_family(), 10)
    f.setStyleHint(QFont.SansSerif)
    return f


def serif_font(size_pt: float = 16, bold: bool = False, italic: bool = False) -> QFont:
    f = QFont(serif_family())
    f.setPointSizeF(size_pt)
    f.setBold(bold)
    f.setItalic(italic)
    return f


def sans_font(size_pt: float = 10, bold: bool = False, italic: bool = False) -> QFont:
    f = QFont(sans_family())
    f.setPointSizeF(size_pt)
    f.setBold(bold)
    f.setItalic(italic)
    return f


def build_stylesheet() -> str:
    serif = serif_family()
    sans = sans_family()
    return f"""
* {{ font-family: "{sans}"; }}
QMainWindow, QDialog, QWidget#PageRoot, QScrollArea#PageScroll, QWidget#ScrollInner {{
    background: {IVORY}; color: {INK};
}}
QWidget#PageRoot {{ background: {IVORY}; }}
QScrollArea {{ border: none; background: transparent; }}
QLabel {{ color: {INK}; background: transparent; }}
QLabel#Eyebrow {{ color: {NEUTRAL}; font-size: 10px; font-weight: 600; letter-spacing: 2px; }}
QLabel#PageTitle {{ font-family: "{serif}"; font-size: 31px; color: {FOREST_DARK}; }}
QLabel#PageLead {{ font-size: 14px; color: {NEUTRAL}; }}
QLabel#SectionTitle {{ font-family: "{serif}"; font-size: 18px; color: {FOREST}; font-weight: 600; }}
QLabel#SubTitle {{ color: {NEUTRAL}; font-size: 10px; font-weight: 600; letter-spacing: 1.5px; }}
QLabel#SerifNumber {{ font-family: "{serif}"; font-size: 23px; color: {FOREST}; }}
QLabel#SerifNumberNeg {{ font-family: "{serif}"; font-size: 23px; color: {RED}; }}
QLabel#BigStatement {{ font-family: "{serif}"; font-size: 19px; color: {INK}; }}
QLabel#Body {{ font-size: 13px; color: {INK}; line-height: 1.5; }}
QLabel#Muted {{ font-size: 12px; color: {NEUTRAL}; }}
QLabel#Small {{ font-size: 12px; color: {NEUTRAL}; }}
QLabel#BrandWord {{ font-family: "{serif}"; font-size: 22px; font-weight: 700; color: {FOREST}; }}
QLabel#BrandDot {{ font-family: "{serif}"; font-size: 22px; font-weight: 700; color: {GOLD_DOT}; }}
QLabel#StatusGood {{ color: {FOREST}; font-size: 12px; font-weight: 600; }}
QLabel#StatusWarn {{ color: {AMBER}; font-size: 12px; font-weight: 600; }}
QLabel#StatusBad {{ color: {RED}; font-size: 12px; font-weight: 600; }}
QLabel#Toast {{
    background: {FOREST}; color: {IVORY}; padding: 10px 16px; font-size: 12px;
    border-radius: 4px;
}}
QFrame#Rule {{ background: {BORDER}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#RuleSoft {{ background: {BORDER_SOFT}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#Block {{ background: {PAPER}; border: 1px solid {BORDER_SOFT}; border-radius: 4px; }}
QFrame#Inset {{ background: {SAGE}; border: none; border-left: 3px solid {FOREST}; }}
QFrame#InsetAmber {{ background: {AMBER_BG}; border: none; border-left: 3px solid {AMBER}; }}
QFrame#InsetRed {{ background: {RED_BG}; border: none; border-left: 3px solid {RED}; }}
QFrame#Header, QFrame#Hero {{ background: {DEEP}; border: none; }}
QFrame#Rail {{ background: {PAPER}; border-bottom: 1px solid {BORDER}; }}
QFrame#Hero {{ border-radius: 6px; }}
QFrame#Metrics {{ background: {PAPER}; border: 1px solid {BORDER}; border-radius: 6px; }}
QLabel#HeroTitle {{ font-family: "{serif}"; font-size: 29px; color: {IVORY}; }}
QLabel#HeroLead {{ font-size: 14px; color: #D8E7DB; }}
QLabel#HeroCaption {{ font-size: 11px; font-weight: 600; letter-spacing: 1.7px; color: #F1C073; }}
QFrame#Header QLabel#BrandWord {{ color: {IVORY}; font-size: 23px; }}
QFrame#Header QLabel#BrandDot {{ color: #F1C073; }}
QFrame#Header QPushButton#HeaderLink {{ color: #E2EDE5; font-size: 13px; padding: 7px 10px; }}
QFrame#Header QPushButton#HeaderLink:hover {{ background: #2C5748; }}
QFrame#Header QPushButton#HeaderLink:focus {{ border: 1px dotted #F1C073; }}
QPushButton#Gold {{ background: #F2C47F; color: {DEEP}; padding: 9px 17px; border: 1px solid #F2C47F; font-weight: 600; border-radius: 4px; }}
QPushButton#Gold:hover {{ background: #FFDB9F; }}
QPushButton#Gold:focus {{ border: 1px solid {WHITE}; }}
QPushButton#Gold:disabled {{ background: {BORDER}; color: {NEUTRAL}; }}
QLabel#FormLabel {{ font-size: 12px; font-weight: 600; color: {FOREST}; }}
QPlainTextEdit#Transcript {{ font-size: 15px; padding: 12px; }}
QFrame#ScanBed {{ background: #DDE6DE; border: 1px solid #C7D4CA; }}
QFrame#Drop {{ background: #EFF3EA; border: 1px dashed #87A393; border-radius: 6px; }}
QFrame#Drop[active="true"] {{ background: #D6E8D9; border: 2px solid {GREEN2}; }}
QFrame#Drop QLabel#SectionTitle {{ font-size: 20px; }}
QFrame#Metrics QLabel#SerifNumber, QFrame#Metrics QLabel#SerifNumberNeg {{ font-size: 24px; }}
QFrame#Metrics QLabel#SubTitle {{ color: {GREEN2}; letter-spacing: 1px; }}
QFrame#Footer {{ background: {IVORY}; border-top: 1px solid {BORDER_SOFT}; }}
QPushButton {{ font-size: 13px; }}
QPushButton#Primary {{
    background: {FOREST}; color: {IVORY}; border: 1px solid {FOREST}; padding: 8px 18px;
    font-weight: 600; border-radius: 4px;
}}
QPushButton#Primary:hover {{ background: {FOREST_DARK}; border-color: {FOREST_DARK}; }}
QPushButton#Primary:focus {{ border: 2px solid {GOLD_DOT}; }}
QPushButton#Primary:disabled {{ background: #9FB0A6; border-color: #9FB0A6; }}
QPushButton#Ghost {{
    background: transparent; color: {FOREST}; border: 1px solid #B9C6BD; padding: 7px 14px;
    border-radius: 4px;
}}
QPushButton#Ghost:hover {{ background: {SAGE}; }}
QPushButton#Ghost:focus {{ border: 2px solid {FOREST}; }}
QPushButton#Ghost:disabled {{ color: #A9AFA7; border-color: {BORDER}; }}
QPushButton#Quiet {{
    background: transparent; border: none; color: {FOREST}; padding: 4px 6px; text-decoration: underline;
}}
QPushButton#Quiet:hover {{ color: {FOREST_DARK}; }}
QPushButton#Quiet:focus {{ border: 1px dotted {FOREST}; }}
QPushButton#Danger {{
    background: transparent; color: {RED}; border: 1px solid #D8B4AC; padding: 6px 12px; border-radius: 4px;
}}
QPushButton#Danger:hover {{ background: {RED_BG}; }}
QPushButton#Danger:focus {{ border: 2px solid {RED}; }}
QPushButton#NavBtn {{
    background: transparent; border: none; padding: 9px 9px; font-size: 14px;
    color: {NEUTRAL}; font-weight: 600;
}}
QPushButton#NavBtn:hover {{ color: {FOREST}; background: {SAGE}; }}
QPushButton#NavBtn:checked {{ color: {DEEP}; font-weight: 600; }}
QPushButton#NavBtn:disabled {{ color: #899789; }}
QPushButton#NavBtn:focus {{ border: 1px dotted {GREEN2}; padding: 8px; }}
QPushButton#SubTab {{
    background: transparent; border: none; padding: 7px 2px; margin-right: 18px;
    color: {NEUTRAL}; font-size: 12px; border-bottom: 1px solid transparent;
}}
QPushButton#SubTab:checked {{ color: {FOREST}; font-weight: 600; border-bottom: 2px solid {FOREST}; }}
QPushButton#SubTab:hover {{ color: {FOREST}; }}
QPushButton#SubTab:focus {{ border-bottom: 2px dashed {GOLD_DOT}; }}
QPushButton#HeaderLink {{
    background: transparent; border: none; color: {NEUTRAL}; padding: 4px 8px; font-size: 12px;
}}
QPushButton#HeaderLink:hover {{ color: {FOREST}; }}
QPushButton#HeaderLink:focus {{ border: 1px dotted {FOREST}; }}
QComboBox, QLineEdit, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: {WHITE}; border: 1px solid #CFCBB9; border-radius: 4px; padding: 6px 8px;
    color: {INK}; selection-background-color: {FOREST}; selection-color: {IVORY};
}}
QComboBox:focus, QLineEdit:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {{
    border: 2px solid {FOREST}; padding: 5px 7px;
}}
QComboBox:disabled, QLineEdit:disabled {{ background: #EFEDE4; color: {NEUTRAL}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {WHITE}; border: 1px solid {BORDER}; selection-background-color: {SAGE};
    selection-color: {INK}; outline: none;
}}
QComboBox#HeaderCombo {{
    background: {PAPER}; border: 1px solid #B9C6BD; border-radius: 4px;
    color: {INK}; font-family: "{serif}"; font-size: 14px; padding: 0 22px 0 28px;
}}
QComboBox#HeaderCombo::drop-down {{ width: 0; border: none; }}
QComboBox#HeaderCombo:hover {{ background: {SAGE}; border-color: {GREEN2}; }}
QComboBox#HeaderCombo:focus {{ border: 1px dashed {FOREST}; }}
QComboBox#HeaderCombo:on, QComboBox#HeaderCombo:pressed {{
    background: {SAGE_DEEP}; border: 1px solid {FOREST};
}}
QComboBox#HeaderCombo:disabled {{ color: {NEUTRAL}; background: {IVORY}; border-color: {BORDER}; }}
QCheckBox {{ font-size: 12px; spacing: 8px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {FOREST}; border-radius: 4px; background: {WHITE}; }}
QCheckBox::indicator:checked {{ background: {FOREST}; }}
QCheckBox::indicator:focus {{ border: 2px solid {GOLD_DOT}; }}
QTableView {{
    background: {PAPER}; gridline-color: transparent; color: {INK};
    border: 1px solid {BORDER_SOFT}; selection-background-color: {SAGE}; selection-color: {INK};
    font-size: 12px; outline: none;
}}
QTableView::item {{ padding: 4px 8px; border-bottom: 1px solid #EFECDF; color: {INK}; }}
QHeaderView::section {{
    background: {IVORY}; color: {NEUTRAL}; border: none; border-bottom: 1px solid {BORDER};
    padding: 8px 8px; font-size: 11px; font-weight: 600; letter-spacing: .6px;
}}
QTableCornerButton::section {{ background: {IVORY}; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #CFCBB9; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #A9B3A8; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #CFCBB9; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QProgressBar {{
    background: {SAGE}; border: none; height: 6px; text-align: center; color: transparent; border-radius: 3px;
}}
QProgressBar::chunk {{ background: {FOREST}; border-radius: 3px; }}
QToolTip {{ background: {INK}; color: {IVORY}; border: none; padding: 5px 8px; font-size: 11px; }}
QMenu {{ background: {WHITE}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; font-size: 12px; }}
QMenu::item:selected {{ background: {SAGE}; color: {INK}; }}
"""


def fade_in(widget: QWidget, duration: int = DURATION_MS, on_done=None) -> None:
    """Revela um widget com fade curto (120-200 ms). Ignora se animações estiverem desligadas."""
    if not Motion.enabled or not widget.isVisible():
        if on_done:
            on_done()
        return
    previous = getattr(widget, "_fade_anim", None)
    if previous is not None:
        previous.stop()
        previous.deleteLater()
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)

    def _finish():
        try:
            if widget.graphicsEffect() == effect:
                widget.setGraphicsEffect(None)
        except RuntimeError:
            pass
        if on_done:
            on_done()

    anim.finished.connect(_finish)
    widget._fade_anim = anim  # type: ignore[attr-defined]
    anim.start()


def palette_color(c: str) -> QColor:
    return QColor(c)
