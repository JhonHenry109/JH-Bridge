"""Documentos: importação de fotos, CSV, XLSX e PDF, quarentena e rastreabilidade."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from app.core.constants import DOCUMENT_KINDS, ENTRY_TYPES
from app.core.money import format_brl, format_date_br, parse_money
from app.importers.detectors import ImportErrorSafe, detect_kind
from app.models.entities import Entry
from app.ui.dialogs import EntryDialog, ImportDialog, PdfPreviewDialog, confirm, info, warn
from app.ui.widgets import InfoNote, PageHeader, Pill, ScrollPage, SectionTitle, btn, hline, label
from app.ui.workers import FunctionWorker
from app.ui.scan_dialog import ScanDialog, ScanMark, show_transcript


class DropZone(QFrame):
    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Drop")
        self.setAcceptDrops(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(18)
        self.mark = ScanMark()
        lay.addWidget(self.mark)
        text = QVBoxLayout()
        text.setSpacing(5)
        text.addWidget(label("Digitalize uma foto", "SectionTitle"))
        text.addWidget(label("Arraste uma imagem ou escolha um arquivo. Confira o texto antes de salvar.", "Body"))
        text.addWidget(label("JPG, PNG, WebP ou BMP   ·   Até 50 MB   ·   Leitura local", "Muted"))
        lay.addLayout(text, 1)
        self.pick = btn("Digitalizar foto…", "Primary")
        lay.addWidget(self.pick)

    def _hover(self, active):
        self.mark.busy(active)
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def dragLeaveEvent(self, event):
        self._hover(False)
        event.accept()

    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            self._hover(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        self._hover(False)
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.files_dropped.emit(paths)


class DocumentsPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.last_message = ""
        self.last_message_kind = "info"
        self._last_business = None
        self._worker: FunctionWorker | None = None
        self._busy = False
        self._busy_label = None

    # ------------------------------------------------------------------ refresh
    def refresh(self):
        self.clear()
        w = self.window
        biz = w.business
        if biz is None:
            return
        if self._last_business != biz.id:
            self.last_message = ""
            self._last_business = biz.id
        v = self.v
        v.addWidget(PageHeader(
            "Documentos",
            "Arquivos do negócio",
            "Reúna recibos, planilhas e relatórios. Os arquivos originais permanecem intactos.",
        ))
        zone = DropZone()
        zone.files_dropped.connect(self.handle_drop)
        self.btn_photo = zone.pick
        self.btn_photo.clicked.connect(lambda: self.import_photo())
        zone.setEnabled(not self._busy)
        v.addWidget(zone)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.btn_table = btn("Importar planilha ou CSV…", "Ghost")
        self.btn_table.clicked.connect(lambda: self.import_table_file())
        self.btn_pdf = btn("Importar PDF textual…", "Ghost")
        self.btn_pdf.clicked.connect(lambda: self.import_pdf_file())
        row.addWidget(self.btn_table)
        row.addWidget(self.btn_pdf)
        row.addStretch(1)
        self._busy_label = None
        if self._busy:
            self._busy_label = label("Importando… aguarde.", "StatusWarn")
            row.addWidget(self._busy_label)
        else:
            row.addWidget(label("Também aceita arrastar planilhas e PDFs.", "Small", wrap=False))
        self._set_busy(self._busy)
        v.addLayout(row)

        if self.last_message:
            v.addWidget(InfoNote(self.last_message, self.last_message_kind, "Última importação"))

        # ---------------------------------------------------------- documentos
        docs = w.service.list_documents(biz.id)
        v.addWidget(SectionTitle("Arquivos registrados", f"Histórico   /   {len(docs)}"))
        if not docs:
            v.addWidget(label("Sua primeira importação aparecerá aqui.", "Body"))
        else:
            table = QTableWidget(len(docs), 6)
            self.table = table
            table.setShowGrid(False)
            table.setHorizontalHeaderLabels(["Arquivo", "Tipo", "Papel", "Importado em", "Estado", "Detalhes"])
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            table.setSelectionBehavior(QAbstractItemView.SelectRows)
            table.setAlternatingRowColors(False)
            table.verticalHeader().setVisible(False)
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
            table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
            role_label = {"fonte": "Fonte de lançamentos", "evidencia": "Evidência", "amostra": "Amostra em quarentena"}
            state_label = {"analisado": "Analisado", "texto_extraido": "Texto extraído", "sem_texto": "Sem texto extraível",
                           "pendente_revisao": "Pendente de revisão"}
            for r, d in enumerate(docs):
                meta = d.get("meta", {})
                if d["doc_kind"] == "foto":
                    detail = ""  # O botão Ver texto ocupa a célula inteira.
                elif d["doc_kind"] == "pdf":
                    detail = f"{meta.get('pages', '?')} pág. · {len(meta.get('candidates', []))} candidatos"
                else:
                    detail = f"{meta.get('rows', '—')} linhas"
                imported = d["imported_at"]
                date = format_date_br(imported[:10])
                vals = [d["filename"], DOCUMENT_KINDS.get(d["doc_kind"], d["doc_kind"]),
                        role_label.get(d["role"], d["role"]), f"{date}  {imported[11:16]}",
                        state_label.get(d["status"], d["status"]), detail]
                for c, val in enumerate(vals):
                    item = QTableWidgetItem(str(val))
                    item.setToolTip(f"Documento #{d['id']} · SHA-256 {d['sha256']} · caminho original: {d.get('path', '—')}")
                    table.setItem(r, c, item)
                if d["doc_kind"] == "foto":
                    view = btn("Ver texto", "Quiet")
                    view.clicked.connect(lambda _, doc=d: show_transcript(self, doc))
                    table.setCellWidget(r, 5, view)
                table.setRowHeight(r, 36)
            table.setMinimumHeight(min(360, 42 + 36 * len(docs)))
            v.addWidget(table)

        # ---------------------------------------------------------- quarentena
        staged = w.service.list_staged(biz.id, "pendente")
        v.addWidget(hline(soft=True))
        v.addWidget(SectionTitle("Registros em quarentena", "Não entram nos indicadores até você confirmar"))
        if not staged:
            v.addWidget(label("Nenhum registro pendente em quarentena.", "Small"))
        else:
            v.addWidget(label(
                "Linhas com problemas, amostras e valores de fotos ou PDFs ficam aqui. "
                "Nada entra no faturamento ou no caixa sem a sua confirmação.", "Small"))
            docs_by_id = {d["id"]: d for d in docs}
            for st in staged:
                v.addWidget(self._staged_row(st, docs_by_id))

        # ---------------------------------------------------------- notas
        v.addWidget(hline(soft=True))
        v.addWidget(SectionTitle("Como os arquivos são tratados", "Privacidade e segurança"))
        notes = [
            "Cada arquivo recebe um código SHA-256. Se o mesmo arquivo for importado de novo, o JH Bridge avisa e não duplica registros.",
            "CSV aceita ponto e vírgula, vírgula, tabulação; codificação UTF-8, UTF-8 com BOM e Windows-1252. Valores no formato brasileiro (1.234,56) são reconhecidos.",
            "Identificadores são lidos como texto: códigos com zeros à esquerda não viram números.",
            "Fórmulas de planilhas não são executadas. Se uma fórmula não tiver valor calculado, o arquivo é avisado e a célula fica vazia.",
            "Fotos são lidas pelo Windows neste computador. Ao registrar, o texto conferido fica no banco local e nos backups.",
            "Para um PDF sem texto, salve a página em JPG ou PNG e use Digitalizar foto.",
            "Valores candidatos de PDF nunca são somados automaticamente ao faturamento: ficam em quarentena para revisão.",
            "O arquivo original nunca é modificado nem apagado. O JH Bridge guarda apenas o caminho, o hash e os dados importados.",
        ]
        for n in notes:
            v.addWidget(label("— " + n, "Small"))
        v.addStretch(1)

    # ------------------------------------------------------------------ quarentena
    def _staged_row(self, st: dict, docs: dict) -> QWidget:
        box = QFrame()
        box.setObjectName("Block")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(4)
        doc = docs.get(st["document_id"])
        where = doc["filename"] if doc else "documento"
        if st.get("row_number"):
            where += f" · linha {st['row_number']}"
        if st.get("page_number"):
            where += f" · página {st['page_number']}"
        raw = st.get("raw", {})
        data = raw.get("data")
        cand = raw.get("kind")
        top = QHBoxLayout()
        top.addWidget(label(where, "SubTitle"))
        top.addWidget(Pill("Pendente", "warn"))
        top.addStretch(1)
        lay.addLayout(top)
        if data:
            lay.addWidget(label(
                f"{format_date_br(data.get('entry_date'))} · {data.get('description') or 'sem descrição'} · "
                f"{format_brl(data.get('amount_cents'))} · {ENTRY_TYPES.get(data.get('entry_type'), data.get('entry_type'))} · "
                f"{data.get('category') or 'sem categoria'}", "Body"))
        elif raw.get("source") == "foto":
            lay.addWidget(label(f"Valor lido na foto  ·  {raw['text']}", "Body"))
        elif cand:
            kind = "Valor" if cand == "valor" else "Data"
            lay.addWidget(label(f"{kind} candidato extraído do PDF: “{raw.get('text', '')}” (página {raw.get('page', '?')}). "
                                "Não entra em nenhum total sem confirmação.", "Body"))
        else:
            lay.addWidget(label("Linha bruta: " + str(raw.get("raw", raw))[:300], "Small"))
        if st.get("review_reason"):
            lay.addWidget(label("Motivo: " + st["review_reason"], "Small"))
        row = QHBoxLayout()
        act = btn("Conferir e lançar…", "Primary")
        act.clicked.connect(lambda _, s=st: self._confirm_staged(s))
        ign = btn("Ignorar", "Ghost")
        ign.clicked.connect(lambda _, s=st: self._ignore_staged(s))
        row.addWidget(act)
        row.addWidget(ign)
        row.addStretch(1)
        lay.addLayout(row)
        return box

    def _confirm_staged(self, st: dict):
        w = self.window
        bib = w.business.id
        raw = st.get("raw", {})
        data = raw.get("data")
        if data:
            entry = Entry(
                id=0, business_id=bib, entry_date=data.get("entry_date") or "",
                description=data.get("description") or "", amount_cents=int(data.get("amount_cents") or 0),
                entry_type=data.get("entry_type") or "venda", category=data.get("category") or "",
                status=data.get("status") or "recebido", due_date=data.get("due_date"),
                settled_date=data.get("settled_date"), origin="manual",
                reference_id=data.get("reference_id"),
                notes=f"Confirmado a partir de {raw.get('raw', {}).get('Codigo', '')} (quarentena #{st['id']})",
            )
        else:
            text = raw.get("text", "")
            amount = None
            if raw.get("kind") == "valor":
                try:
                    amount = parse_money(text)
                except ValueError:
                    amount = None
            dt = ""
            source = "da foto" if raw.get("source") == "foto" else f"do PDF (página {raw.get('page', '?')})"
            entry = Entry(
                id=0, business_id=bib, entry_date=dt,
                description=f"Extraído {source}: {text} — conferir",
                amount_cents=amount or 0, entry_type="outra_despesa", category="",
                status="pago", origin="manual",
                notes=f"Valor {source}, documento #{st['document_id']}, quarentena #{st['id']}",
            )
        dlg = EntryDialog(w.service, bib, entry=entry, parent=self)
        if dlg.exec():
            w.service.set_staged_state(bib, st["id"], "confirmado")
            w.show_toast("Registro confirmado e lançado.")
            w.on_data_changed()

    def _ignore_staged(self, st: dict):
        if not confirm(self, "Ignorar registro", "Marcar este registro da quarentena como ignorado? Ele não entra nos indicadores.", "Ignorar"):
            return
        w = self.window
        w.service.ignore_staged_record(w.business.id, st["id"])
        w.show_toast("Registro ignorado. O arquivo original permanece intacto.")
        w.on_data_changed()

    # ------------------------------------------------------------------ importação
    def handle_drop(self, paths: list[str]):
        if self._busy:
            return
        if len(paths) > 1:
            warn(self, "Um arquivo por vez", "Arraste apenas um documento para conferir a leitura.")
            return
        for p in paths:
            kind = detect_kind(p)
            if kind in {"csv", "xlsx"}:
                self.import_table_file(p)
            elif kind == "foto":
                self.import_photo(p)
            elif kind == "pdf":
                self.import_pdf_file(p)
            else:
                warn(self, "Formato não suportado", f"“{Path(p).name}”: use JPG, PNG, WebP, BMP, CSV, XLSX ou PDF textual.")
            break  # um arquivo por vez para não abrir várias janelas

    def _set_busy(self, busy: bool):
        self._busy = busy
        for b in (getattr(self, "btn_table", None), getattr(self, "btn_pdf", None), getattr(self, "btn_photo", None)):
            if b is not None:
                b.setEnabled(not busy)

    def _run_worker(self, fn, args: tuple, on_done):
        self._set_busy(True)
        self.refresh()  # exibe o rótulo "Importando… aguarde." que recebe o progresso do worker

        def task(service, progress=None):
            # service e conexão SQLite são criados dentro da thread do worker
            return fn(service, *args, progress=progress)

        worker = FunctionWorker(self.window.service.db.path, task, pass_progress=True, parent=self)
        worker.progress.connect(self._on_progress)
        worker.finished_ok.connect(lambda result: self._worker_done(result, on_done))
        worker.failed.connect(self._worker_failed)
        self._worker = worker
        worker.start()

    def _on_progress(self, message: str):
        # sinal do worker chega à thread principal por fila do Qt
        lb = getattr(self, "_busy_label", None)
        if lb is not None:
            try:
                lb.setText(message)
            except RuntimeError:
                pass

    def _worker_done(self, result, on_done):
        self._set_busy(False)
        try:
            on_done(result)
        except Exception as exc:
            self.last_message = f"Erro ao concluir a importação: {exc}"
            self.last_message_kind = "bad"
            self.window.on_data_changed()

    def _worker_failed(self, message: str):
        self._set_busy(False)
        self.last_message = "Não foi possível importar: " + message
        self.last_message_kind = "bad"
        self.window.show_toast(self.last_message)
        self.window.on_data_changed()

    def import_photo(self, path: str | None = None):
        if self._busy or not self.window.business:
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(
                self, "Digitalizar uma foto", "", "Fotos (*.jpg *.jpeg *.png *.webp *.bmp)")
        if not path:
            return
        dlg = ScanDialog(self.window.service, self.window.business.id, path, self)
        try:
            if dlg.exec() and dlg.saved:
                self.last_message = dlg.saved["message"]
                self.last_message_kind = "info" if dlg.saved["status"] == "ok" else "warn"
                self.window.on_data_changed()
                self.verticalScrollBar().setValue(0)
        finally:
            dlg.deleteLater()

    def import_table_file(self, path: str | None = None):
        if self._busy:
            return
        w = self.window
        if not path:
            path, _ = QFileDialog.getOpenFileName(
                self, "Selecionar planilha ou CSV", "", "Planilhas (*.csv *.xlsx *.xlsm);;CSV (*.csv);;Excel (*.xlsx *.xlsm)")
        if not path:
            return
        kind = detect_kind(path)
        if kind == "pdf":
            return self.import_pdf_file(path)
        if kind not in {"csv", "xlsx"}:
            warn(self, "Formato não suportado", "Escolha um arquivo CSV ou XLSX. PDF textual tem botão próprio.")
            return
        try:
            preview = w.service.import_service.preview(w.business.id, path)
        except ImportErrorSafe as exc:
            warn(self, "Não foi possível ler o arquivo", str(exc))
            return
        except Exception as exc:
            warn(self, "Não foi possível ler o arquivo", f"Erro inesperado ao ler “{Path(path).name}”: {exc}")
            return

        def reload_sheet(sheet: str):
            return w.service.import_service.preview(w.business.id, path, sheet=sheet)

        dlg = ImportDialog(w.service, w.business.id, preview, reload_sheet, parent=self)
        if not dlg.exec():
            return
        rd = dlg.result_data()
        self._run_worker(
            lambda svc, business_id, p, mapping, options, sheet, save_name, progress=None:
                svc.import_service.import_table(
                    business_id, p, mapping, options, sheet, save_name, progress_cb=progress
                ),
            (w.business.id, path, rd["mapping"], rd["options"], rd["sheet"], rd["save_name"]),
            self._after_table_import,
        )

    def _after_table_import(self, result: dict):
        self.last_message = result.get("message", "Importação concluída.")
        self.last_message_kind = "info" if result.get("status") == "ok" else "warn"
        self.window.show_toast(self.last_message)
        self.window.on_data_changed()

    def import_pdf_file(self, path: str | None = None):
        if self._busy:
            return
        w = self.window
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Selecionar PDF textual", "", "PDF (*.pdf)")
        if not path:
            return
        if detect_kind(path) != "pdf":
            warn(self, "Formato não suportado", "Escolha um arquivo PDF.")
            return
        try:
            preview = w.service.import_service.preview(w.business.id, path)
        except ImportErrorSafe as exc:
            warn(self, "Não foi possível ler o PDF", str(exc))
            return
        except Exception as exc:
            warn(self, "Não foi possível ler o PDF", f"Erro inesperado: {exc}")
            return
        dlg = PdfPreviewDialog(preview, parent=self)
        if not dlg.exec():
            return
        self._run_worker(
            lambda svc, business_id, p, progress=None:
                svc.import_service.import_pdf(business_id, p, progress_cb=progress),
            (w.business.id, path),
            self._after_pdf_import,
        )

    def _after_pdf_import(self, result: dict):
        self.last_message = result.get("message", "PDF registrado.")
        self.last_message_kind = "info" if result.get("status") == "ok" else "warn"
        self.window.show_toast(self.last_message)
        self.window.on_data_changed()
