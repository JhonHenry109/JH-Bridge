"""Documentos: importação de CSV, XLSX e PDF, quarentena e rastreabilidade."""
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


class DropZone(QFrame):
    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Block")
        self.setAcceptDrops(True)
        self.setMinimumHeight(74)
        self.setStyleSheet(
            "QFrame#Block { border: 1px dashed #B9C6BD; background: #FBFAF5; }"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 12)
        self.text = label("Arraste arquivos CSV, XLSX ou PDF para cá — ou use os botões acima.", "Muted")
        lay.addWidget(self.text)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)
        event.acceptProposedAction()


class DocumentsPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.last_message = ""
        self.last_message_kind = "info"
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
        v = self.v
        v.addWidget(PageHeader(
            "Documentos",
            "De onde vêm os números.",
            "Importe planilhas, CSV e PDFs textuais. Os arquivos originais nunca são alterados.",
        ))

        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_table = btn("Importar planilha ou CSV…", "Primary")
        self.btn_table.clicked.connect(lambda: self.import_table_file())
        self.btn_pdf = btn("Importar PDF textual…", "Ghost")
        self.btn_pdf.clicked.connect(lambda: self.import_pdf_file())
        row.addWidget(self.btn_table)
        row.addWidget(self.btn_pdf)
        row.addStretch(1)
        self._busy_label = None
        if self._busy:
            self._busy_label = label("Importando… aguarde.", "StatusWarn", wrap=False)
            row.addWidget(self._busy_label)
        v.addLayout(row)

        zone = DropZone()
        zone.files_dropped.connect(self.handle_drop)
        v.addWidget(zone)

        if self.last_message:
            v.addWidget(InfoNote(self.last_message, self.last_message_kind, "Última importação"))

        # ---------------------------------------------------------- documentos
        docs = w.service.list_documents(biz.id)
        v.addWidget(SectionTitle("Documentos do negócio", f"{len(docs)} arquivo(s) registrado(s)"))
        if not docs:
            v.addWidget(label("Nenhum documento importado ainda. Comece por uma planilha de vendas ou despesas.", "Body"))
        else:
            table = QTableWidget(len(docs), 6)
            table.setHorizontalHeaderLabels(["Arquivo", "Tipo", "Papel", "Importado em", "Estado", "Detalhes"])
            table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            table.setSelectionBehavior(QAbstractItemView.SelectRows)
            table.setAlternatingRowColors(False)
            table.verticalHeader().setVisible(False)
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
            table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
            role_label = {"fonte": "Fonte de lançamentos", "evidencia": "Evidência (PDF)", "amostra": "Amostra em quarentena"}
            state_label = {"analisado": "Analisado", "texto_extraido": "Texto extraído", "sem_texto": "Sem texto extraível",
                           "pendente_revisao": "Pendente de revisão"}
            for r, d in enumerate(docs):
                meta = d.get("meta", {})
                if d["doc_kind"] == "pdf":
                    detail = (f"{meta.get('pages', '?')} pág. · texto: {'sim' if meta.get('has_text') else 'não'} · "
                              f"{len(meta.get('candidates', []))} candidato(s) · SHA {d['sha256'][:10]}…")
                else:
                    detail = f"{meta.get('rows', '—')} linha(s) · SHA {d['sha256'][:10]}… · {d['imported_at'][:16].replace('T', ' ')}"
                vals = [d["filename"], DOCUMENT_KINDS.get(d["doc_kind"], d["doc_kind"]),
                        role_label.get(d["role"], d["role"]), d["imported_at"][:16].replace("T", " "),
                        state_label.get(d["status"], d["status"]), detail]
                for c, val in enumerate(vals):
                    item = QTableWidgetItem(str(val))
                    item.setToolTip(f"Documento #{d['id']} · SHA-256 {d['sha256']} · caminho original: {d.get('path', '—')}")
                    table.setItem(r, c, item)
                table.setRowHeight(r, 32)
            table.setMinimumHeight(min(360, 40 + 33 * len(docs)))
            v.addWidget(table)

        # ---------------------------------------------------------- quarentena
        staged = w.service.list_staged(biz.id, "pendente")
        v.addWidget(hline(soft=True))
        v.addWidget(SectionTitle("Registros em quarentena", "Não entram nos indicadores até você confirmar"))
        if not staged:
            v.addWidget(label("Nenhum registro pendente em quarentena.", "Small"))
        else:
            v.addWidget(label(
                "Linhas com problemas, amostras e valores candidatos de PDF ficam aqui. "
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
            "PDFs são lidos apenas quando têm camada de texto. PDFs digitalizados são registrados, mas não são analisados (sem OCR nesta versão).",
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
        top.addWidget(label(where, "SubTitle", wrap=False))
        top.addWidget(Pill("Pendente", "warn"))
        top.addStretch(1)
        lay.addLayout(top)
        if data:
            lay.addWidget(label(
                f"{format_date_br(data.get('entry_date'))} · {data.get('description') or 'sem descrição'} · "
                f"{format_brl(data.get('amount_cents'))} · {ENTRY_TYPES.get(data.get('entry_type'), data.get('entry_type'))} · "
                f"{data.get('category') or 'sem categoria'}", "Body"))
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
            entry = Entry(
                id=0, business_id=bib, entry_date=dt,
                description=f"Extraído do PDF (página {raw.get('page', '?')}): {text} — conferir",
                amount_cents=amount or 0, entry_type="outra_despesa", category="",
                status="pago", origin="manual",
                notes=f"Candidato de PDF, quarentena #{st['id']}",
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
        for p in paths:
            kind = detect_kind(p)
            if kind in {"csv", "xlsx"}:
                self.import_table_file(p)
            elif kind == "pdf":
                self.import_pdf_file(p)
            else:
                warn(self, "Formato não suportado", f"“{Path(p).name}”: use CSV, XLSX ou PDF textual.")
            break  # um arquivo por vez para não abrir várias janelas

    def _set_busy(self, busy: bool):
        self._busy = busy
        for b in (getattr(self, "btn_table", None), getattr(self, "btn_pdf", None)):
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
