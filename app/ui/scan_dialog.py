"""Conferência de uma foto e sua transcrição. O usuário decide o que salvar."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QThread, Qt, QVariantAnimation, QRectF, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QGraphicsScene, QGraphicsView,
    QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget,
)

from app.exporters.scan_pdf import export_scan_pdf
from app.importers.detectors import ImportErrorSafe
from app.importers.photo import MAX_TEXT, amounts, scan_photo
from app.ui import theme
from app.ui.dialogs import confirm, warn
from app.ui.widgets import btn, hline, label


class ScanMark(QWidget):
    """Folha enquadrada com luz de leitura enquanto o OCR está em andamento."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(60, 60)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(1380)
        self.anim.setLoopCount(-1)
        self.anim.setStartValue(12.)
        self.anim.setKeyValueAt(.5, 47.)
        self.anim.setEndValue(12.)
        self.anim.setEasingCurve(QEasingCurve.InOutSine)
        self.anim.valueChanged.connect(self.update_frame)

    def update_frame(self, _):
        self.update()

    def busy(self, value):
        self.anim.stop()
        if value and theme.Motion.enabled:
            self.anim.start()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.FOREST), 1.8, Qt.SolidLine, Qt.RoundCap))
        for _ in range(4):
            p.drawLine(5, 14, 5, 5)
            p.drawLine(5, 5, 14, 5)
            p.translate(60, 0)
            p.rotate(90)
        p.setBrush(QColor(theme.PAPER))
        p.drawRoundedRect(QRectF(14, 10, 32, 40), 2, 2)
        for y in (18, 24, 30, 36, 42):
            p.drawLine(21, y, 34 if y == 42 else 39, y)
        y = self.anim.currentValue() if self.anim.state() == QVariantAnimation.Running else 33
        p.setPen(QPen(QColor(theme.GOLD_DOT), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(8, int(y), 52, int(y))
        p.end()


class PhotoWorker(QThread):
    """Sem banco ou referência à janela modal. Pode terminar após um cancelamento."""

    preview = Signal(bytes, str)

    def __init__(self, path, rotation, enhance, owner):
        super().__init__(owner)
        self.args = (path, rotation, enhance)
        self.scan = None
        self.error = ""

    def run(self):
        try:
            self.scan = scan_photo(*self.args, preview=self.preview.emit)
        except ImportErrorSafe as exc:
            self.error = str(exc)
        except Exception:
            self.error = "A leitura falhou. Confira o formato da foto e os componentes de idioma do Windows."


class Preview(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setAccessibleName("Prévia da página digitalizada. Arraste para mover quando ampliada.")
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setBackgroundBrush(QColor("#DFE6DE"))
        self.setFrameShape(QFrame.NoFrame)
        self.setMinimumSize(240, 154)
        self.zoom = 1

    def show_png(self, data):
        pixmap = QPixmap()
        pixmap.loadFromData(data, "PNG")
        self.scene().clear()
        self.scene().addPixmap(pixmap)
        self.setSceneRect(QRectF(pixmap.rect()).adjusted(-12, -12, 12, 12))
        self.adjust_zoom(0)

    def adjust_zoom(self, factor):
        self.zoom = min(6, max(1, self.zoom*factor))
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
        self.scale(self.zoom, self.zoom)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.scene() and self.scene().items() and self.zoom == 1:
            self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)


class ScanDialog(QDialog):
    def __init__(self, service, business_id, path, parent):
        super().__init__(parent)
        self.path = Path(path)
        self.service = service
        self.business_id = business_id
        self.scan = self.job = self.saved = None
        self.setWindowTitle("Digitalizar foto · JH Bridge")
        area = self.screen().availableGeometry()
        self.resize(min(1060, area.width()-40), min(730, area.height()-64))
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 20)
        root.setSpacing(13)
        head = QHBoxLayout()
        self.mark = ScanMark()
        head.addWidget(self.mark)
        words = QVBoxLayout()
        words.addWidget(label("DOCUMENTOS    /    DIGITALIZAÇÃO LOCAL", "Eyebrow"))
        words.addWidget(label("Confira o documento", "PageTitle"))
        head.addLayout(words, 1)
        name = label(self.fontMetrics().elidedText(self.path.name, Qt.ElideMiddle, 290), "Muted", False)
        name.setToolTip(self.path.name)
        head.addWidget(name)
        root.addLayout(head)
        root.addWidget(hline())
        panes = QHBoxLayout()
        panes.setSpacing(20)
        left = QVBoxLayout()
        right = QVBoxLayout()
        panes.addLayout(left, 1)
        panes.addLayout(right, 1)
        root.addLayout(panes, 1)

        tools = QHBoxLayout()
        self.rotate = btn("Girar 90°", "Ghost")
        self.rotate.clicked.connect(self._turn)
        tools.addWidget(self.rotate)
        self.enhance = QCheckBox("Realçar papel")
        self.enhance.setChecked(True)
        self.enhance.clicked.connect(self._enhance)
        tools.addWidget(self.enhance)
        tools.addStretch()
        self.preview = Preview()
        self.controls = [self.rotate, self.enhance]
        for title, factor, tip in [("−", .7, "Reduzir"), ("+", 1.45, "Ampliar"), ("Ajustar", 0, "Ver a página inteira")]:
            b = btn(title, "Ghost", tip)
            b.setAccessibleName(tip)
            b.clicked.connect(lambda checked=False, f=factor: self.preview.adjust_zoom(f))
            self.controls.append(b)
            tools.addWidget(b)
        left.addLayout(tools)
        left.addWidget(self.preview, 1)
        bar = QHBoxLayout()
        self.title = label("Texto da foto", "SectionTitle")
        bar.addWidget(self.title, 1)
        self.copy = btn("Copiar texto", "Ghost")
        self.copy.clicked.connect(self._copy)
        bar.addWidget(self.copy)
        right.addLayout(bar)
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("Transcript")
        self.editor.setAccessibleName("Texto reconhecido, editável")
        self.editor.setPlaceholderText("Você pode corrigir ou digitar o texto aqui.")
        right.addWidget(self.editor, 1)
        self.status = label("", "Body")
        self.status.setMinimumHeight(34)
        root.addWidget(self.status)
        self.stage = QCheckBox("Separar valores em R$ para conferência")
        self.stage.setToolTip("Cada valor só entra no caixa depois de revisão e lançamento manual.")
        root.addWidget(self.stage)
        root.addWidget(label("Ao registrar, o Bridge guarda o texto e a referência à foto neste computador. "
                             "Nenhum valor é lançado automaticamente.", "Muted"))
        root.addWidget(hline())
        actions = QHBoxLayout()
        cancel = btn("Cancelar", "Quiet")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        actions.addStretch()
        self.pdf = btn("Exportar PDF…", "Ghost", "Gera uma cópia da página e inclui a transcrição em seguida.")
        self.pdf.clicked.connect(self._pdf)
        actions.addWidget(self.pdf)
        self.save = btn("Registrar documento", "Primary")
        self.save.clicked.connect(self._save)
        actions.addWidget(self.save)
        root.addLayout(actions)
        for button in [self.rotate, *self.controls[2:], self.copy, self.pdf, self.save, cancel]:
            button.setAutoDefault(False)
        self.editor.textChanged.connect(self._sync)
        self._start(0)

    def _start(self, rotation):
        if self.job:
            return
        self.job = PhotoWorker(self.path, rotation, self.enhance.isChecked(), QWidget.window(self.parentWidget()))
        self.job.preview.connect(self._preview)
        self.job.finished.connect(self._complete)
        self.job.finished.connect(self.job.deleteLater)
        self.status.setText("Preparando a imagem e lendo o texto neste computador…")
        self.mark.busy(True)
        self._sync()
        self.job.start()

    @Slot(bytes, str)
    def _preview(self, png, digest):
        if not self.scan or self.scan.sha256 == digest:
            self.preview.show_png(png)
            self.status.setText("Lendo o texto no Windows… Você já pode conferir a imagem.")

    @Slot()
    def _complete(self):
        result, error = self.job.scan, self.job.error
        self.job = None
        self.mark.busy(False)
        if self.scan and result and self.scan.sha256 != result.sha256:
            result, error = None, "A foto mudou. Cancele e abra a nova imagem."
        if result:
            self.scan = result
            self.title.setText("Texto da foto" + (f"  ·  {result.language}" if result.language else ""))
            self.editor.setPlainText(result.text)
            self.status.setText(result.warning or "Confira o texto, principalmente datas e valores. Corrija o que for preciso antes de registrar.")
        else:
            if self.scan:
                self.preview.show_png(self.scan.png)
            self.enhance.setChecked(self.scan.enhance if self.scan else True)
            self.status.setText(error)
        self.stage.setChecked(False)
        self._sync()

    def _sync(self):
        ready = self.job is None and self.scan is not None
        for control in self.controls:
            control.setEnabled(ready)
        self.editor.setReadOnly(not ready)
        text = self.editor.toPlainText().strip()
        valid = ready and 0 < len(text) <= MAX_TEXT
        self.save.setEnabled(valid)
        self.copy.setEnabled(ready and bool(text))
        self.pdf.setEnabled(ready and len(text) <= MAX_TEXT)
        values = amounts(text) if valid else []
        self.stage.setEnabled(bool(values))
        if not values:
            self.stage.setChecked(False)
        self.stage.setText(f"Separar valores em R$ para conferência  ·  {len(values)} encontrados"
                           if len(values) < 30 else "Separar os primeiros 30 valores em R$ para conferência")
        if len(text) > MAX_TEXT:
            self.status.setText("O texto excede o limite de 50 mil caracteres. Reduza para continuar.")
        elif ready and self.status.text().startswith("O texto excede"):
            self.status.setText("Confira o texto antes de registrar.")

    def _can_rescan(self):
        return not self.editor.document().isModified() or confirm(
            self, "Refazer leitura", "A nova leitura vai substituir suas correções. Continuar?", "Refazer leitura")

    def _turn(self):
        if self._can_rescan():
            self._start((self.scan.rotation+90) % 360)

    def _enhance(self):
        if self._can_rescan():
            self._start(self.scan.rotation)
        else:
            self.enhance.setChecked(self.scan.enhance)

    def _copy(self):
        QApplication.clipboard().setText(self.editor.toPlainText())
        self.status.setText("Texto copiado para a área de transferência.")

    def _pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exportar uma cópia em PDF",
                                               self.path.stem + "-digitalizado.pdf", "PDF (*.pdf)",
                                               options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        dest = Path(path)
        if not dest.suffix:
            dest = dest.with_suffix(".pdf")
        try:
            export_scan_pdf(dest, self.scan.png, self.editor.toPlainText())
        except FileExistsError:
            warn(self, "Arquivo existente", "Escolha outro nome para preservar o arquivo existente.")
        except (OSError, ValueError):
            warn(self, "Não foi possível exportar", "Confira o nome, a extensão .pdf e as permissões da pasta.")
        else:
            self.status.setText("Cópia em PDF salva. Para guardar o texto no Bridge, clique em Registrar documento.")

    def _save(self):
        try:
            self.saved = self.service.import_service.save_photo(
                self.business_id, self.scan, self.editor.toPlainText(), stage=self.stage.isChecked())
        except ImportErrorSafe as exc:
            warn(self, "Confira a foto", str(exc))
            return
        except Exception:
            warn(self, "Não foi possível registrar", "Confira o acesso ao banco local e tente novamente.")
            return
        self.accept()


def show_transcript(parent, document):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Texto registrado · JH Bridge")
    dialog.resize(660, 510)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 20, 24, 20)
    layout.addWidget(label("Texto registrado", "PageTitle"))
    layout.addWidget(label(document["filename"], "Muted"))
    editor = QPlainTextEdit()
    editor.setObjectName("Transcript")
    editor.setReadOnly(True)
    editor.setPlainText(document["meta"].get("text", ""))
    layout.addWidget(editor, 1)
    actions = QHBoxLayout()
    copy = btn("Copiar texto", "Ghost")
    copy.clicked.connect(lambda: QApplication.clipboard().setText(editor.toPlainText()))
    actions.addWidget(copy)
    actions.addStretch()
    close = btn("Fechar", "Primary")
    close.clicked.connect(dialog.accept)
    actions.addWidget(close)
    layout.addLayout(actions)
    dialog.exec()
    dialog.deleteLater()
