"""Diálogos do JH Bridge: lançamento, meta, importação, ajuda, configurações, plano."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
    QPushButton, QSlider, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.core import paths
from app.core.constants import (
    ACTION_STATUS_LABELS, DEFAULT_STATUS, ENTRY_TYPES, GOAL_TYPES, RESTRICTION_CODES,
    STATUS_LABELS, STATUS_OPTIONS,
)
from app.core.money import format_brl, format_date_br, month_range, parse_date, parse_money
from app.importers.mapping import DEFAULT_TYPE_TERMS, TARGET_FIELDS
from app.ui import education, theme
from app.ui.widgets import DistributionBar, InfoNote, btn, hline, label


# ------------------------------------------------------------------ utilidades
def confirm(parent, title: str, text: str, ok_text: str = "Confirmar", danger: bool = False) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
    yes = box.addButton(ok_text, QMessageBox.AcceptRole)
    box.addButton("Cancelar", QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is yes


def info(parent, title: str, text: str):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Information)
    box.addButton("Entendi", QMessageBox.AcceptRole)
    box.exec()


def warn(parent, title: str, text: str):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Warning)
    box.addButton("Fechar", QMessageBox.AcceptRole)
    box.exec()


def _dialog_header(lay, eyebrow: str, title: str, lead: str = ""):
    eb = label(eyebrow.upper(), "Eyebrow", wrap=False)
    t = label(title, "PageTitle")
    lay.addWidget(eb)
    lay.addWidget(t)
    if lead:
        lay.addWidget(label(lead, "Muted"))


def _buttons_row(dialog: QDialog, ok_text: str, ok_kind: str = "Primary", cancel_text: str = "Cancelar"):
    row = QHBoxLayout()
    row.addStretch(1)
    cancel = btn(cancel_text, "Ghost")
    cancel.clicked.connect(dialog.reject)
    ok = btn(ok_text, ok_kind)
    ok.setDefault(True)
    ok.clicked.connect(dialog.accept)
    row.addWidget(cancel)
    row.addWidget(ok)
    return row, ok


def _field(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setObjectName("SubTitle")
    lb.setWordWrap(True)
    return lb


# ------------------------------------------------------------------ lançamento
class EntryDialog(QDialog):
    def __init__(self, service, business_id: int, entry=None, parent=None, preset_type: str | None = None):
        super().__init__(parent)
        self.service = service
        self.business_id = business_id
        self.entry = entry
        is_edit = bool(entry and getattr(entry, "id", 0))
        self._is_edit = is_edit
        self.setWindowTitle("Editar lançamento" if is_edit else "Novo lançamento")
        self.setMinimumWidth(560)
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(12)
        _dialog_header(lay, "Meu dinheiro", "Editar lançamento" if is_edit else "Registrar um lançamento",
                       "Escolha o tipo. A explicação ao lado ajuda a classificar certo.")
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignTop)

        self.type_combo = QComboBox()
        for key, text in ENTRY_TYPES.items():
            self.type_combo.addItem(text, key)
        self.type_help = label("", "Small")
        type_col = QVBoxLayout()
        type_col.setSpacing(2)
        type_col.addWidget(self.type_combo)
        type_col.addWidget(self.type_help)
        tw = QWidget()
        tw.setLayout(type_col)
        form.addRow(_field("Tipo *"), tw)

        self.date_edit = QLineEdit()
        self.date_edit.setPlaceholderText("DD/MM/AAAA")
        form.addRow(_field("Data *"), self.date_edit)

        self.amount_edit = QLineEdit()
        self.amount_edit.setPlaceholderText("Ex.: 1.234,56")
        form.addRow(_field("Valor (R$) *"), self.amount_edit)

        self.desc_edit = QLineEdit()
        self.desc_edit.setPlaceholderText("Ex.: Compra de mercadorias, aluguel, venda do dia")
        self.desc_edit.setMaxLength(300)
        form.addRow(_field("Descrição"), self.desc_edit)

        self.cat_combo = QComboBox()
        self.cat_combo.setEditable(True)
        self.cat_combo.addItems([""] + service.list_categories(business_id))
        form.addRow(_field("Categoria"), self.cat_combo)

        self.status_combo = QComboBox()
        form.addRow(_field("Situação"), self.status_combo)

        self.settled_edit = QLineEdit()
        self.settled_edit.setPlaceholderText("DD/MM/AAAA (opcional)")
        form.addRow(_field("Recebido/pago em"), self.settled_edit)

        self.due_edit = QLineEdit()
        self.due_edit.setPlaceholderText("DD/MM/AAAA (opcional)")
        form.addRow(_field("Vencimento"), self.due_edit)

        self.ref_edit = QLineEdit()
        self.ref_edit.setPlaceholderText("Código, número da nota (opcional)")
        form.addRow(_field("Referência"), self.ref_edit)

        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText("Observação (opcional)")
        form.addRow(_field("Observações"), self.notes_edit)
        lay.addLayout(form)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        self.error_label.setWordWrap(True)
        lay.addWidget(self.error_label)
        row, self.ok_btn = _buttons_row(self, "Salvar alterações" if is_edit else "Salvar lançamento")
        lay.addLayout(row)

        self.type_combo.currentIndexChanged.connect(self._type_changed)
        if entry:
            self._load_entry(entry)
        else:
            idx = self.type_combo.findData(preset_type or "venda")
            self.type_combo.setCurrentIndex(max(0, idx))
            self.date_edit.setText(date.today().strftime("%d/%m/%Y"))
            self._type_changed()
        self.date_edit.setFocus()

    def _load_entry(self, e):
        idx = self.type_combo.findData(e.entry_type)
        self.type_combo.blockSignals(True)
        self.type_combo.setCurrentIndex(max(0, idx))
        self.type_combo.blockSignals(False)
        self._type_changed()
        try:
            pd, _ = parse_date(e.entry_date) if e.entry_date else (None, False)
            self.date_edit.setText(pd.strftime("%d/%m/%Y") if pd else (e.entry_date or ""))
        except Exception:
            self.date_edit.setText(e.entry_date or "")
        self.amount_edit.setText(f"{e.amount_cents/100:.2f}".replace(".", ","))
        self.desc_edit.setText(e.description)
        self.cat_combo.setCurrentText(e.category or "")
        si = self.status_combo.findData(e.status)
        if si >= 0:
            self.status_combo.setCurrentIndex(si)
        if e.settled_date:
            pd, _ = parse_date(e.settled_date)
            self.settled_edit.setText(pd.strftime("%d/%m/%Y") if pd else e.settled_date)
        if e.due_date:
            pd, _ = parse_date(e.due_date)
            self.due_edit.setText(pd.strftime("%d/%m/%Y") if pd else e.due_date)
        self.ref_edit.setText(e.reference_id or "")
        self.notes_edit.setText(e.notes or "")

    def _type_changed(self):
        etype = self.type_combo.currentData() or "venda"
        self.type_help.setText(education.explanation_for_entry_type(etype))
        current = self.status_combo.currentData()
        self.status_combo.clear()
        for st in STATUS_OPTIONS.get(etype, ["realizado"]):
            self.status_combo.addItem(STATUS_LABELS.get(st, st), st)
        idx = self.status_combo.findData(current) if current else -1
        if idx < 0:
            idx = self.status_combo.findData(DEFAULT_STATUS.get(etype, "realizado"))
        self.status_combo.setCurrentIndex(max(0, idx))

    def accept(self):
        errors = []
        d, _ = parse_date(self.date_edit.text())
        if d is None:
            errors.append("Informe uma data válida no formato DD/MM/AAAA.")
        try:
            amount = parse_money(self.amount_edit.text())
        except ValueError:
            amount = None
            errors.append("Valor inválido. Use, por exemplo, 1.234,56.")
        if amount is None and not errors:
            errors.append("Informe o valor.")
        settled = None
        if self.settled_edit.text().strip():
            sd, _ = parse_date(self.settled_edit.text())
            if sd is None:
                errors.append("Data de recebimento/pagamento inválida. Use DD/MM/AAAA.")
            else:
                settled = sd.isoformat()
        due = None
        if self.due_edit.text().strip():
            dd, _ = parse_date(self.due_edit.text())
            if dd is None:
                errors.append("Data de vencimento inválida. Use DD/MM/AAAA.")
            else:
                due = dd.isoformat()
        if errors:
            self.error_label.setText(" ".join(errors))
            return
        payload = {
            "entry_date": d.isoformat(), "amount_cents": amount,
            "entry_type": self.type_combo.currentData(), "status": self.status_combo.currentData(),
            "description": self.desc_edit.text().strip(), "category": self.cat_combo.currentText().strip(),
            "settled_date": settled, "due_date": due, "reference_id": self.ref_edit.text().strip(),
            "notes": self.notes_edit.text().strip(),
        }
        if self._is_edit:
            res = self.service.update_entry(self.business_id, self.entry.id, payload)
        else:
            res = self.service.add_entry(self.business_id, payload)
        if not res.get("ok"):
            self.error_label.setText(" ".join(res.get("errors", ["Não foi possível salvar."])))
            return
        super().accept()


# ------------------------------------------------------------------ meta
class GoalDialog(QDialog):
    def __init__(self, service, business_id: int, default_target_cents: int | None = None,
                 default_month: tuple[int, int] | None = None, parent=None):
        super().__init__(parent)
        self.service = service
        self.business_id = business_id
        self.setWindowTitle("Nova meta")
        self.setMinimumWidth(580)
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(12)
        _dialog_header(lay, "Metas", "Onde você quer chegar?",
                       "Uma meta clara mostra quanto falta e se o caminho faz sentido.")
        form = QFormLayout()
        form.setSpacing(10)
        self.period_preset = QComboBox()
        today = date.today()
        y, m = default_month or (today.year, today.month)
        options = []
        s, nm = month_range(y, m)
        options.append(("Mensal — mês selecionado", s, nm - timedelta(days=1)))
        s2, nm2 = month_range(y, m)
        from app.core.money import add_months
        nx = add_months(s2, 1)
        s3, nm3 = month_range(nx.year, nx.month)
        options.append(("Mensal — mês seguinte", s3, nm3 - timedelta(days=1)))
        tri_end = add_months(s2, 3) - timedelta(days=1)
        options.append(("Trimestral — 3 meses", s2, tri_end))
        options.append(("Personalizado", s2, nm2 - timedelta(days=1)))
        self._presets = options
        for text, _, _ in options:
            self.period_preset.addItem(text)
        form.addRow(_field("Período"), self.period_preset)

        self.type_combo = QComboBox()
        for key, text in GOAL_TYPES.items():
            self.type_combo.addItem(text, key)
        form.addRow(_field("Tipo de meta"), self.type_combo)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Ex.: Faturar R$ 5.000 em dezembro")
        self.title_edit.setMaxLength(120)
        form.addRow(_field("Nome da meta *"), self.title_edit)

        self.target_edit = QLineEdit()
        self.target_edit.setPlaceholderText("Ex.: 5.000,00")
        if default_target_cents:
            self.target_edit.setText(f"{default_target_cents/100:.2f}".replace(".", ","))
        form.addRow(_field("Valor desejado (R$)"), self.target_edit)

        self.start_edit = QLineEdit()
        self.end_edit = QLineEdit()
        form.addRow(_field("Início *"), self.start_edit)
        form.addRow(_field("Data final *"), self.end_edit)

        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText("Observação (opcional)")
        form.addRow(_field("Observação"), self.note_edit)
        lay.addLayout(form)

        self.hint = label(
            "O valor atual é calculado pelo JH Bridge com os lançamentos do período da meta. "
            "O resultado do período anterior aparece só como referência.",
            "Small",
        )
        lay.addWidget(self.hint)
        self.error_label = QLabel("")
        self.error_label.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        self.error_label.setWordWrap(True)
        lay.addWidget(self.error_label)
        row, self.ok_btn = _buttons_row(self, "Criar meta")
        lay.addLayout(row)

        self.period_preset.currentIndexChanged.connect(self._apply_preset)
        self.type_combo.currentIndexChanged.connect(self._type_changed)
        self._apply_preset()
        self._type_changed()
        self.title_edit.setFocus()

    def _apply_preset(self):
        _, s, e = self._presets[self.period_preset.currentIndex()]
        self.start_edit.setText(s.strftime("%d/%m/%Y"))
        self.end_edit.setText(e.strftime("%d/%m/%Y"))

    def _type_changed(self):
        gtype = self.type_combo.currentData()
        if gtype in {"organizar", "personalizado"} and not self.target_edit.text().strip():
            self.target_edit.setPlaceholderText("Opcional para este tipo")

    def accept(self):
        s, _ = parse_date(self.start_edit.text())
        e, _ = parse_date(self.end_edit.text())
        if s is None or e is None:
            self.error_label.setText("Informe datas válidas no formato DD/MM/AAAA.")
            return
        gtype = self.type_combo.currentData()
        target = None
        if self.target_edit.text().strip():
            try:
                target = parse_money(self.target_edit.text())
            except ValueError:
                self.error_label.setText("Valor desejado inválido. Use, por exemplo, 5.000,00.")
                return
        res = self.service.create_goal(self.business_id, {
            "goal_type": gtype,
            "title": self.title_edit.text().strip() or GOAL_TYPES.get(gtype, "Meta"),
            "target_value_cents": target,
            "start_date": s.isoformat(),
            "end_date": e.isoformat(),
            "note": self.note_edit.text().strip(),
        })
        if not res.get("ok"):
            self.error_label.setText(" ".join(res.get("errors", ["Não foi possível criar a meta."])))
            return
        super().accept()


# ------------------------------------------------------------------ importação
class ImportDialog(QDialog):
    """Pré-visualização, mapeamento e confirmação da importação de CSV/XLSX."""

    def __init__(self, service, business_id: int, preview: dict, reload_sheet=None, parent=None):
        super().__init__(parent)
        self.service = service
        self.business_id = business_id
        self.preview = preview
        self.reload_sheet = reload_sheet
        self.setWindowTitle("Importar planilha")
        self.setModal(True)
        self.resize(880, 760)
        self._build()
        self._apply_preview(preview)

    def _build(self):
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(26, 22, 26, 22)
        self.lay.setSpacing(10)
        _dialog_header(self.lay, "Importação", "Conferir e mapear os dados",
                       "Nada é gravado antes de você confirmar. A prévia mostra como cada coluna será usada.")
        self.file_label = label("", "Muted")
        self.lay.addWidget(self.file_label)
        self.warn_box = label("", "Small")
        self.warn_box.setStyleSheet(f"color:{theme.AMBER};")
        self.lay.addWidget(self.warn_box)
        self.dup_note = InfoNote("", "warn", "Arquivo já importado")
        self.dup_note.setVisible(False)
        self.lay.addWidget(self.dup_note)

        self.sheet_row = QWidget()
        sr = QHBoxLayout(self.sheet_row)
        sr.setContentsMargins(0, 0, 0, 0)
        sr.addWidget(_field("Aba da planilha"))
        self.sheet_combo = QComboBox()
        self.sheet_combo.setMinimumWidth(220)
        self.sheet_combo.currentTextChanged.connect(self._sheet_changed)
        sr.addWidget(self.sheet_combo)
        sr.addStretch(1)
        self.lay.addWidget(self.sheet_row)

        self.preview_table = QTableWidget()
        self.preview_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.preview_table.setAlternatingRowColors(False)
        self.preview_table.setMaximumHeight(170)
        self.preview_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.lay.addWidget(label("Prévia das primeiras linhas", "SubTitle", wrap=False))
        self.lay.addWidget(self.preview_table)

        self.lay.addWidget(label("Mapeamento das colunas", "SubTitle", wrap=False))
        self.map_grid = QGridLayout()
        self.map_grid.setHorizontalSpacing(14)
        self.map_grid.setVerticalSpacing(6)
        self.map_combos: dict[str, QComboBox] = {}
        for i, (key, text, required) in enumerate(TARGET_FIELDS):
            col = i % 2
            row = (i // 2) * 2
            lb = _field(text + (" *" if required else ""))
            combo = QComboBox()
            combo.setMinimumWidth(240)
            combo.currentIndexChanged.connect(self._update_integration)
            self.map_combos[key] = combo
            self.map_grid.addWidget(lb, row, col)
            self.map_grid.addWidget(combo, row + 1, col)
        self.lay.addLayout(self.map_grid)

        opts = QGridLayout()
        opts.setHorizontalSpacing(14)
        opts.setVerticalSpacing(4)
        self.type_combo = QComboBox()
        for key, text in ENTRY_TYPES.items():
            self.type_combo.addItem(text, key)
        self.type_combo.currentIndexChanged.connect(self._update_integration)
        self.type_col_combo = QComboBox()
        self.type_col_combo.currentIndexChanged.connect(self._update_integration)
        self.default_cat = QLineEdit()
        self.default_cat.setPlaceholderText("Ex.: Mercadorias (usada se não houver coluna de categoria)")
        self.default_cat.textChanged.connect(self._update_integration)
        self.date_format = QComboBox()
        self.date_format.addItem("Dia/Mês/Ano (brasileiro)", "dmy")
        self.date_format.addItem("Mês/Dia/Ano (americano)", "mdy")
        opts.addWidget(_field("Tipo dos lançamentos (quando não há coluna de tipo)"), 0, 0)
        opts.addWidget(self.type_combo, 1, 0)
        opts.addWidget(_field("Coluna de tipo (opcional)"), 0, 1)
        opts.addWidget(self.type_col_combo, 1, 1)
        opts.addWidget(_field("Formato das datas"), 0, 2)
        opts.addWidget(self.date_format, 1, 2)
        opts.addWidget(_field("Categoria padrão"), 2, 0, 1, 2)
        opts.addWidget(self.default_cat, 3, 0, 1, 2)
        self.save_map_check = QCheckBox("Salvar este mapeamento para reutilizar")
        opts.addWidget(self.save_map_check, 3, 2)
        self.lay.addLayout(opts)

        self.integration_label = label("", "Small")
        self.integration_label.setStyleSheet(f"color:{theme.FOREST};")
        self.lay.addWidget(self.integration_label)

        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_btn = btn("Cancelar", "Ghost")
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn = btn("Importar", "Primary")
        self.ok_btn.clicked.connect(self._confirm)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.ok_btn)
        self.lay.addLayout(row)

    def _apply_preview(self, preview: dict):
        self.preview = preview
        self.table_info = preview.get("table", {})
        headers = self.table_info.get("headers", [])
        fname = preview.get("filename", "")
        self.file_label.setText(
            f"{fname} · {self.table_info.get('row_count', 0)} linha(s) · "
            f"codificação {self.table_info.get('encoding') or '—'} · "
            f"separador “{(self.table_info.get('delimiter') or '—').replace(chr(9), 'TAB')}” · "
            f"SHA-256 {preview.get('sha256', '')[:12]}…"
        )
        warns = list(preview.get("warnings") or [])
        self.warn_box.setText(" ".join(warns))
        self.warn_box.setVisible(bool(warns))
        dup = preview.get("duplicate_of") or []
        if dup:
            d = dup[-1]
            self.dup_note.setVisible(True)
            self.dup_note.body.setText(
                f"Este arquivo é idêntico ao documento #{d['id']} importado em {d['imported_at']}. "
                "Nada será duplicado. Você pode consultar a importação anterior."
            )
        else:
            self.dup_note.setVisible(False)

        # aba
        sheet_names = self.table_info.get("sheet_names") or []
        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        for s in sheet_names:
            self.sheet_combo.addItem(s)
        if self.table_info.get("sheet"):
            self.sheet_combo.setCurrentText(self.table_info["sheet"])
        self.sheet_combo.blockSignals(False)
        self.sheet_row.setVisible(len(sheet_names) > 1)

        # prévia
        rows = self.table_info.get("rows", [])[:8]
        self.preview_table.clear()
        self.preview_table.setColumnCount(len(headers))
        self.preview_table.setRowCount(len(rows))
        self.preview_table.setHorizontalHeaderLabels(headers)
        for r, row in enumerate(rows):
            for c in range(len(headers)):
                val = row[c] if c < len(row) else ""
                self.preview_table.setItem(r, c, QTableWidgetItem(str(val)))

        # mapeamento
        suggested = preview.get("suggested_mapping", {})
        for key, combo in self.map_combos.items():
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("— não usar —", None)
            for h in headers:
                combo.addItem(h, h)
            idx = combo.findData(suggested.get(key))
            combo.setCurrentIndex(idx if idx >= 0 else 0)
            combo.blockSignals(False)

        self.type_col_combo.blockSignals(True)
        self.type_col_combo.clear()
        self.type_col_combo.addItem("— não usar —", None)
        for h in headers:
            self.type_col_combo.addItem(h, h)
        self.type_col_combo.blockSignals(False)

        from app.importers.mapping import guess_document_kind
        guess = guess_document_kind(fname)
        if guess == "despesa":
            idx = self.type_combo.findData("custo_variavel")
            if idx >= 0:
                self.type_combo.setCurrentIndex(idx)
        elif guess == "venda":
            idx = self.type_combo.findData("venda")
            if idx >= 0:
                self.type_combo.setCurrentIndex(idx)

        self._update_integration()

    def _sheet_changed(self, text: str):
        if not self.reload_sheet or not text:
            return
        try:
            new_preview = self.reload_sheet(text)
            self._apply_preview(new_preview)
        except Exception as exc:
            self.warn_box.setText(f"Não foi possível abrir a aba “{text}”: {exc}")
            self.warn_box.setVisible(True)

    def current_mapping(self) -> dict:
        m = {}
        for key, combo in self.map_combos.items():
            val = combo.currentData()
            if val:
                m[key] = val
        tcol = self.type_col_combo.currentData()
        if tcol:
            m["type_column"] = tcol
        return m

    def current_options(self) -> dict:
        opts = {
            "entry_type": self.type_combo.currentData() or "venda",
            "default_category": self.default_cat.text().strip(),
            "date_prefer": self.date_format.currentData() or "dmy",
        }
        if self.type_col_combo.currentData():
            opts["type_terms"] = DEFAULT_TYPE_TERMS
        return opts

    def _update_integration(self):
        if not hasattr(self, "table_info"):
            return
        mapping = self.current_mapping()
        if not mapping.get("date") or not mapping.get("amount"):
            self.integration_label.setText("Mapeie ao menos Data e Valor para ver a prévia da integração.")
            self.ok_btn.setEnabled(False)
            return
        if self.preview.get("duplicate_of"):
            self.ok_btn.setText("Arquivo já importado")
            self.ok_btn.setEnabled(False)
            self.integration_label.setText("Arquivo idêntico já importado: nada será duplicado.")
            return
        from app.importers.detectors import TableData
        t = TableData(headers=self.table_info["headers"], rows=self.table_info.get("all_rows") or self.table_info.get("rows", []))
        # usa todas as linhas quando disponível no preview
        try:
            ip = self.service.import_service.integration_preview(
                self.business_id, t, mapping, self.current_options()
            )
            self.integration_label.setText(
                f"Prévia da integração: {ip['incoming_valid']} registro(s) válido(s) de {ip['rows_total']} linha(s) · "
                f"total {format_brl(ip['total_incoming_cents'])} · já existentes/iguais: {ip['identical_or_duplicate']} · "
                f"possíveis correspondências: {ip['possible_matches']} · inválidas: {ip['invalid_rows']} · "
                f"ambíguas: {ip['ambiguous']} · lançamentos atuais da empresa: {ip['existing_entries']}"
            )
            self.ok_btn.setText(f"Importar {ip['incoming_valid']} registro(s)")
            self.ok_btn.setEnabled(ip["incoming_valid"] > 0)
        except Exception as exc:
            self.integration_label.setText(f"Não foi possível calcular a prévia: {exc}")

    def _confirm(self):
        if self.preview.get("duplicate_of"):
            return
        if not self.current_mapping().get("date") or not self.current_mapping().get("amount"):
            warn(self, "Mapeamento incompleto", "Mapeie ao menos a coluna de Data e a coluna de Valor.")
            return
        if any((self.map_combos[k].currentData() is None) for k in ("date", "amount")):
            return
        self.accept()

    def result_data(self) -> dict:
        save_name = None
        if self.save_map_check.isChecked():
            kind = self.type_combo.currentData() or "venda"
            save_name = f"{self.type_combo.currentText()} — {self.preview.get('kind', '').upper()}"
        return {
            "mapping": self.current_mapping(),
            "options": self.current_options(),
            "sheet": self.sheet_combo.currentText() if self.sheet_row.isVisible() else None,
            "save_name": save_name,
        }


# ------------------------------------------------------------------ PDF
class PdfPreviewDialog(QDialog):
    def __init__(self, preview: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Prévia do PDF")
        self.setModal(True)
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(10)
        _dialog_header(lay, "Documentos", "PDF textual",
                       "PDFs são registrados como evidência. Valores encontrados não entram automaticamente nos totais.")
        pdf = preview["pdf"]
        dup = preview.get("duplicate_of") or []
        lay.addWidget(label(
            f"{preview['filename']} · {pdf['pages']} página(s) · {pdf['candidate_count']} valor(es)/data(s) candidato(s) · "
            f"SHA-256 {preview['sha256'][:12]}…", "Muted"))
        if dup:
            lay.addWidget(InfoNote(
                f"Arquivo idêntico ao documento #{dup[-1]['id']} ({dup[-1]['filename']}). Nada será duplicado.", "warn", "PDF já registrado"))
        if not pdf["has_text"]:
            lay.addWidget(InfoNote(
                "Este PDF não tem camada de texto. Para ler a imagem, use Digitalizar foto com uma cópia em JPG ou PNG. Aqui, "
                "o arquivo será registrado, mas não será analisado.", "warn", "Sem texto extraível"))
        if pdf.get("references"):
            refs = ", ".join(f"{r['reference']} (pág. {r['page']})" for r in pdf["references"])
            lay.addWidget(InfoNote(f"Referências a arquivos encontradas: {refs}.", "info", "Documentos citados"))
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(pdf.get("preview_text") or "(sem texto)")
        lay.addWidget(text, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = btn("Cancelar", "Ghost")
        cancel.clicked.connect(self.reject)
        ok = btn("Registrar PDF como evidência", "Primary")
        ok.setEnabled(not dup)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)


# ------------------------------------------------------------------ revisão
class NoteDialog(QDialog):
    def __init__(self, title: str, prompt: str, required: bool = False, ok_text: str = "Salvar", parent=None):
        super().__init__(parent)
        self.required = required
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(10)
        lay.addWidget(label(title, "SectionTitle"))
        lay.addWidget(label(prompt, "Body"))
        self.edit = QPlainTextEdit()
        self.edit.setMaximumHeight(110)
        lay.addWidget(self.edit)
        self.error = QLabel("")
        self.error.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        lay.addWidget(self.error)
        row, _ = _buttons_row(self, ok_text)
        lay.addLayout(row)
        self.edit.setFocus()

    def accept(self):
        if self.required and not self.edit.toPlainText().strip():
            self.error.setText("Escreva uma justificativa curta.")
            return
        super().accept()

    def note(self) -> str:
        return self.edit.toPlainText().strip()


# ------------------------------------------------------------------ ação do plano
class ActionDialog(QDialog):
    def __init__(self, service, business_id: int, action: dict | None = None, preset: dict | None = None,
                 parent=None):
        super().__init__(parent)
        self.service = service
        self.business_id = business_id
        self.action = action
        self.setWindowTitle("Editar ação" if action else "Nova ação no plano")
        self.setModal(True)
        self.setMinimumWidth(600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(10)
        _dialog_header(lay, "Meu plano", "Editar ação" if action else "Nova ação",
                       "Um passo de cada vez. Escolha poucas ações e acompanhe o resultado.")
        form = QFormLayout()
        form.setSpacing(8)
        self.title_edit = QLineEdit()
        self.expl_edit = QPlainTextEdit()
        self.expl_edit.setMaximumHeight(70)
        self.reason_edit = QLineEdit()
        self.due_edit = QLineEdit()
        self.due_edit.setPlaceholderText("DD/MM/AAAA (opcional)")
        self.cost_edit = QLineEdit()
        self.cost_edit.setPlaceholderText("R$ (opcional)")
        self.indicator_edit = QLineEdit()
        self.indicator_edit.setPlaceholderText("Ex.: ticket médio, vendas por semana")
        self.status_combo = QComboBox()
        for k, v in ACTION_STATUS_LABELS.items():
            self.status_combo.addItem(v, k)
        self.note_edit = QLineEdit()
        form.addRow(_field("Título *"), self.title_edit)
        form.addRow(_field("Explicação"), self.expl_edit)
        form.addRow(_field("Motivo"), self.reason_edit)
        form.addRow(_field("Prazo"), self.due_edit)
        form.addRow(_field("Custo previsto (R$)"), self.cost_edit)
        form.addRow(_field("Indicador de sucesso"), self.indicator_edit)
        form.addRow(_field("Estado"), self.status_combo)
        form.addRow(_field("Observação"), self.note_edit)
        lay.addLayout(form)
        self.error = QLabel("")
        self.error.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        self.error.setWordWrap(True)
        lay.addWidget(self.error)
        row, _ = _buttons_row(self, "Salvar ação")
        lay.addLayout(row)

        data = action or preset or {}
        self.title_edit.setText(data.get("title", ""))
        self.expl_edit.setPlainText(data.get("explanation", ""))
        self.reason_edit.setText(data.get("reason", ""))
        if data.get("due_date"):
            pd, _ = parse_date(data["due_date"])
            self.due_edit.setText(pd.strftime("%d/%m/%Y") if pd else data["due_date"])
        if data.get("cost_cents") is not None:
            self.cost_edit.setText(f"{data['cost_cents']/100:.2f}".replace(".", ","))
        self.indicator_edit.setText(data.get("success_indicator", ""))
        si = self.status_combo.findData(data.get("status", "nao_iniciada"))
        if si >= 0:
            self.status_combo.setCurrentIndex(si)
        self.note_edit.setText(data.get("note", ""))
        self.title_edit.setFocus()

    def accept(self):
        if not self.title_edit.text().strip():
            self.error.setText("Informe o título da ação.")
            return
        cost = None
        if self.cost_edit.text().strip():
            try:
                cost = parse_money(self.cost_edit.text())
            except ValueError:
                self.error.setText("Custo previsto inválido.")
                return
        due = None
        if self.due_edit.text().strip():
            d, _ = parse_date(self.due_edit.text())
            if d is None:
                self.error.setText("Prazo inválido. Use DD/MM/AAAA.")
                return
            due = d.isoformat()
        payload = {
            "title": self.title_edit.text().strip(),
            "explanation": self.expl_edit.toPlainText().strip(),
            "reason": self.reason_edit.text().strip(),
            "due_date": due, "cost_cents": cost,
            "success_indicator": self.indicator_edit.text().strip(),
            "status": self.status_combo.currentData(), "note": self.note_edit.text().strip(),
        }
        if self.action:
            res = self.service.update_action(self.business_id, self.action["id"], payload)
        else:
            payload["strategy_id"] = (self.action or {}).get("strategy_id") or None
            res = self.service.add_action(self.business_id, payload)
        if not res.get("ok"):
            self.error.setText(" ".join(res.get("errors", ["Não foi possível salvar."])))
            return
        super().accept()


class ActionCompleteDialog(QDialog):
    """Perguntas opcionais ao concluir uma ação. Concluir não significa sucesso comprovado."""

    def __init__(self, action: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ação realizada")
        self.setModal(True)
        self.setMinimumWidth(540)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(10)
        _dialog_header(lay, "Um passo de cada vez", f"Concluir: {action['title']}",
                       "Concluir o checklist não prova que a estratégia funcionou. Registre o que observou.")
        form = QFormLayout()
        form.setSpacing(8)
        self.cost_edit = QLineEdit()
        self.cost_edit.setPlaceholderText("Quanto custou de fato? R$ (opcional)")
        self.changed_edit = QPlainTextEdit()
        self.changed_edit.setMaximumHeight(64)
        self.changed_edit.setPlaceholderText("O que mudou? (vendas, gastos, rotina...)")
        self.diff_edit = QLineEdit()
        self.diff_edit.setPlaceholderText("Houve alguma dificuldade?")
        self.follow_check = QCheckBox("Quero acompanhar o resultado nas próximas semanas")
        self.follow_check.setChecked(True)
        form.addRow(_field("Custo real"), self.cost_edit)
        form.addRow(_field("O que mudou"), self.changed_edit)
        form.addRow(_field("Dificuldade"), self.diff_edit)
        form.addRow(_field("Acompanhamento"), self.follow_check)
        lay.addLayout(form)
        note = label(
            "O indicador de sucesso desta ação será comparado com os próximos lançamentos. "
            "O JH Bridge não marca uma estratégia como bem-sucedida apenas porque você terminou a lista.",
            "Small",
        )
        lay.addWidget(note)
        self.error = QLabel("")
        self.error.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        lay.addWidget(self.error)
        row, _ = _buttons_row(self, "Registrar conclusão")
        lay.addLayout(row)

    def result_data(self) -> dict:
        cost = None
        if self.cost_edit.text().strip():
            try:
                cost = parse_money(self.cost_edit.text())
            except ValueError:
                cost = None
        observed = self.changed_edit.toPlainText().strip()
        if self.diff_edit.text().strip():
            observed += ("\nDificuldade: " + self.diff_edit.text().strip())
        if self.follow_check.isChecked():
            observed += "\nAcompanhar resultado: sim"
        return {"status": "realizada", "observed_cost_cents": cost, "observed_result": observed.strip()}


# ------------------------------------------------------------------ estratégia
class StrategyDetailDialog(QDialog):
    def __init__(self, strategy: dict, parent=None):
        super().__init__(parent)
        self.strategy = strategy
        self.action_choice = None
        self.setWindowTitle(strategy["name"])
        self.setModal(True)
        self.resize(720, 660)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(10)
        _dialog_header(lay, self._category_label(strategy.get("category", "")), strategy["name"], strategy.get("objective", ""))
        risk_text = " ".join(strategy.get("risks", [])) if isinstance(strategy.get("risks"), list) else str(strategy.get("risks", ""))
        rows = [
            ("Segmentos compatíveis", ", ".join(strategy.get("segments", []))),
            ("Dados necessários", ", ".join(strategy.get("data_needed", []))),
            ("Quando faz sentido", strategy.get("conditions", "")),
            ("Possíveis gastos", strategy.get("possible_costs") or strategy.get("costs", "")),
            ("Possíveis benefícios", strategy.get("possible_benefits") or strategy.get("benefits", "")),
            ("Riscos", risk_text),
            ("Restrições práticas", strategy.get("restrictions", "")),
            ("Indicador de resultado", strategy.get("indicator", "")),
            ("Orientações de teste", strategy.get("test_guidance", "")),
            ("Fonte conceitual", strategy.get("source", "")),
            ("Limitações", strategy.get("limitations", "")),
        ]
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(7)
        for i, (k, v) in enumerate(rows):
            grid.addWidget(_field(k), i, 0, Qt.AlignTop)
            val = label(str(v), "Body")
            grid.addWidget(val, i, 1)
        grid.setColumnStretch(1, 1)
        holder = QWidget()
        holder.setLayout(grid)
        lay.addWidget(holder, 1)
        row = QHBoxLayout()
        sim = btn("Simular impacto", "Ghost", "Abrir o laboratório de cenários com os dados atuais")
        sim.clicked.connect(lambda: self._choose("simulate"))
        add = btn("Adicionar ao plano", "Primary")
        add.clicked.connect(lambda: self._choose("add"))
        close = btn("Fechar", "Ghost")
        close.clicked.connect(self.reject)
        row.addWidget(sim)
        row.addStretch(1)
        row.addWidget(close)
        row.addWidget(add)
        lay.addLayout(row)

    def _category_label(self, cat: str) -> str:
        return {
            "organizacao_financeira": "Organização financeira",
            "reducao_gastos": "Redução de gastos",
            "crescimento_comercial": "Crescimento comercial",
            "organizacao_operacional": "Organização operacional",
        }.get(cat, "Estratégia")

    def _choose(self, choice: str):
        self.action_choice = choice
        self.accept()


# ------------------------------------------------------------------ ajuda / educação
class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ajuda e conceitos")
        self.setModal(True)
        self.resize(900, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(8)
        _dialog_header(lay, "Ajuda", "Entender sem complicação",
                       "Escolha um termo. Cada explicação traz definição, exemplo, uso prático e limitação.")
        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.setMaximumWidth(220)
        self.list.setStyleSheet(f"QListWidget {{ background: {theme.PAPER}; color: {theme.INK}; border: 1px solid {theme.BORDER_SOFT}; padding: 6px; }}"
                                f"QListWidget::item {{ padding: 7px 6px; color: {theme.INK}; }}"
                                f"QListWidget::item:selected {{ background: {theme.SAGE}; color: {theme.INK}; }}")
        for key, c in education.CONCEPTS.items():
            item = QListWidgetItem(c["term"])
            item.setData(Qt.UserRole, key)
            self.list.addItem(item)
        body.addWidget(self.list)
        right = QVBoxLayout()
        self.text = QLabel("")
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.text.setTextFormat(Qt.RichText)
        self.text.setMinimumWidth(520)
        self.text.setStyleSheet(f"background:{theme.PAPER}; border:1px solid {theme.BORDER_SOFT}; padding:18px; font-size:13px;")
        right.addWidget(self.text, 1)
        # ilustração interativa: R$ 100 vendidos
        box = QFrame()
        box.setObjectName("Block")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 10, 14, 12)
        bl.setSpacing(6)
        bl.addWidget(label("ILUSTRAÇÃO — PARA ONDE VÃO R$ 100 VENDIDOS", "SubTitle", wrap=False))
        sl1 = QHBoxLayout()
        sl1.addWidget(label("Custos variáveis: 0%", "Small", wrap=False))
        self.var_slider = QSlider(Qt.Horizontal)
        self.var_slider.setRange(0, 100)
        self.var_slider.setValue(60)
        self.var_label = label("60% = R$ 60,00", "Small", wrap=False)
        sl1.addWidget(self.var_slider, 1)
        sl1.addWidget(self.var_label)
        sl2 = QHBoxLayout()
        sl2.addWidget(label("Despesas fixas por R$ 100:", "Small", wrap=False))
        self.fix_slider = QSlider(Qt.Horizontal)
        self.fix_slider.setRange(0, 100)
        self.fix_slider.setValue(30)
        self.fix_label = label("R$ 30,00", "Small", wrap=False)
        sl2.addWidget(self.fix_slider, 1)
        sl2.addWidget(self.fix_label)
        self.dist_bar = DistributionBar(height=30)
        self.dist_text = label("", "Small")
        bl.addLayout(sl1)
        bl.addLayout(sl2)
        bl.addWidget(self.dist_bar)
        bl.addWidget(self.dist_text)
        right.addWidget(box)
        body.addLayout(right, 1)
        lay.addLayout(body, 1)
        close = btn("Fechar", "Primary")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)

        self.list.currentRowChanged.connect(self._show)
        self.var_slider.valueChanged.connect(self._update_bar)
        self.fix_slider.valueChanged.connect(self._update_bar)
        self.list.setCurrentRow(0)
        self._update_bar()

    def _show(self, row: int):
        if row < 0:
            return
        key = self.list.item(row).data(Qt.UserRole)
        c = education.CONCEPTS[key]
        self.text.setText(
            f"<h2 style='color:{theme.FOREST}; font-family:Georgia; font-weight:500;'>{c['term']}</h2>"
            f"<p style='font-size:14px;'>{c['plain']}</p>"
            f"<p><b>Exemplo:</b> {c['example']}</p>"
            f"<p><b>Na prática:</b> {c['practice']}</p>"
            f"<p><b>Limitação:</b> {c['limitation']}</p>"
            f"<p style='color:{theme.NEUTRAL}; font-size:12px;'><b>Termo técnico:</b> {c['technical']}</p>"
        )

    def _update_bar(self):
        var = self.var_slider.value()
        fix = self.fix_slider.value()
        res = 100 - var - fix
        self.var_label.setText(f"{var}% = R$ {var},00")
        self.fix_label.setText(f"R$ {fix},00")
        segs = [
            {"label": f"Variáveis R$ {var}", "share": var, "kind": "variable"},
            {"label": f"Fixas R$ {fix}", "share": fix, "kind": "fixed"},
        ]
        if res >= 0:
            segs.append({"label": f"Resultado R$ {res}", "share": res, "kind": "result"})
            self.dist_text.setText(
                f"De cada R$ 100 vendidos: R$ {var},00 pagam custos variáveis, R$ {fix},00 ajudam a cobrir "
                f"despesas fixas e sobram R$ {res},00 de resultado.")
        else:
            segs = [
                {"label": f"Variáveis R$ {var}", "share": var, "kind": "variable"},
                {"label": f"Fixas R$ {fix}", "share": fix, "kind": "fixed"},
            ]
            self.dist_text.setText(
                f"De cada R$ 100 vendidos: R$ {var},00 pagam custos variáveis e R$ {fix},00 de despesas fixas "
                f"não são totalmente cobertos — faltam R$ {abs(res)},00 por cada R$ 100 vendidos.")
        self.dist_bar.set_segments(segs)


# ------------------------------------------------------------------ configurações
class SettingsDialog(QDialog):
    def __init__(self, service, window, parent=None):
        super().__init__(parent)
        self.service = service
        self.window = window
        self.setWindowTitle("Configurações")
        self.setModal(True)
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(10)
        _dialog_header(lay, "Configurações", "Preferências e dados locais",
                       "Tudo fica neste computador. Nada é enviado pela internet.")
        self.motion_check = QCheckBox("Reduzir animações")
        self.motion_check.setChecked(not theme.Motion.enabled)
        self.motion_check.toggled.connect(self._toggle_motion)
        lay.addWidget(self.motion_check)

        here = label(f"Onde seus dados ficam: {paths.data_dir()}  (banco: {paths.db_path().name})", "Muted")
        here.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(here)
        note = label(
            "O banco não é criptografado. Proteja o acesso ao computador e faça backups. "
            "Logs guardam apenas eventos técnicos, sem valores financeiros.", "Small")
        lay.addWidget(note)

        row = QHBoxLayout()
        bk = btn("Fazer backup agora", "Ghost")
        bk.clicked.connect(self._backup)
        rs = btn("Restaurar backup…", "Ghost")
        rs.clicked.connect(self._restore)
        op = btn("Abrir pasta de dados", "Ghost")
        op.clicked.connect(self._open_folder)
        row.addWidget(bk)
        row.addWidget(rs)
        row.addWidget(op)
        row.addStretch(1)
        lay.addLayout(row)
        self.backup_label = label("", "Small")
        self.backup_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.backup_label)

        lay.addWidget(hline(soft=True))
        lay.addWidget(label("Histórico recente de alterações", "SubTitle", wrap=False))
        self.audit = QPlainTextEdit()
        self.audit.setReadOnly(True)
        lines = []
        bid = window.business.id if window.business else 0
        for a in service.audit_log(bid, 60):
            lines.append(f"{a['created_at'][:16].replace('T', ' ')}  {a['entity']}#{a['entity_id'] or ''}  {a['action']}  {a['detail']}")
        self.audit.setPlainText("\n".join(lines) or "Sem alterações registradas.")
        lay.addWidget(self.audit, 1)
        close = btn("Fechar", "Primary")
        close.clicked.connect(self.accept)
        r2 = QHBoxLayout()
        r2.addStretch(1)
        r2.addWidget(close)
        lay.addLayout(r2)

    def _toggle_motion(self, checked: bool):
        theme.Motion.enabled = not checked
        self.service.set_setting("reduce_motion", "1" if checked else "0")

    def _backup(self):
        try:
            dest = self.service.backup_database()
            self.backup_label.setText(f"Backup criado: {dest}")
            self.window.show_toast("Backup criado com sucesso.")
        except Exception as exc:
            self.backup_label.setText(f"Não foi possível criar o backup: {exc}")

    def _restore(self):
        start_dir = str(paths.backups_dir())
        path, _ = QFileDialog.getOpenFileName(self, "Escolher backup", start_dir, "Banco JH Bridge (*.db);;Todos (*)")
        if not path:
            return
        if not confirm(self, "Restaurar backup",
                       "Os dados atuais serão substituídos pelo conteúdo do backup. "
                       "Uma cópia do banco atual será guardada com a extensão .pre_restore.\n\nDeseja continuar?",
                       "Restaurar", danger=True):
            return
        try:
            self.service.restore_database(path)
            self.window.reload_after_restore()
            info(self, "Backup restaurado", "Os dados foram restaurados do backup escolhido.")
        except Exception as exc:
            warn(self, "Falha ao restaurar", f"Não foi possível restaurar: {exc}")

    def _open_folder(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.data_dir())))
