"""Meu dinheiro: lançamentos manuais, filtros, visão de resultado e visão de caixa."""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout, QHeaderView, QLineEdit, QTableView, QVBoxLayout, QWidget,
)

from app.core.constants import (
    ENTRY_TYPES, OPERATIONAL_EXPENSE_TYPES, REVENUE_TYPES, STATUS_LABELS, STATUS_OPTIONS,
)
from app.core.money import add_months, format_brl, format_date_br, month_range
from app.engines.cashflow import is_cash_inflow, is_cash_outflow
from app.ui import theme
from app.ui.dialogs import EntryDialog, confirm
from app.ui.widgets import InfoNote, PageHeader, ScrollPage, btn, hline, label

OUTFLOW_DISPLAY_TYPES = {"custo_variavel", "despesa_fixa", "outra_despesa", "imposto", "saida_caixa",
                         "retirada", "conta_pagar"}


class EntryTableModel(QAbstractTableModel):
    HEADERS = ["Data", "Descrição", "Tipo", "Categoria", "Situação", "Valor", "Origem"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.entries: list = []

    def set_entries(self, entries):
        self.beginResetModel()
        self.entries = entries
        self.endResetModel()

    def rowCount(self, parent=None):
        return len(self.entries)

    def columnCount(self, parent=None):
        return len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return None

    def entry_at(self, row: int):
        return self.entries[row] if 0 <= row < len(self.entries) else None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        e = self.entries[index.row()]
        col = index.column()
        if role == Qt.DisplayRole:
            if col == 0:
                return format_date_br(e.entry_date)
            if col == 1:
                return e.description or "—"
            if col == 2:
                return ENTRY_TYPES.get(e.entry_type, e.entry_type)
            if col == 3:
                return e.category or "—"
            if col == 4:
                return STATUS_LABELS.get(e.status, e.status)
            if col == 5:
                val = format_brl(e.amount_cents)
                return ("− " + val) if e.entry_type in OUTFLOW_DISPLAY_TYPES else val
            if col == 6:
                return {"manual": "Manual", "import": "Importado", "demo": "Demonstração"}.get(e.origin, e.origin)
        if role == Qt.TextAlignmentRole:
            if col in (0, 5):
                return int(Qt.AlignRight | Qt.AlignVCenter)
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        if role == Qt.ForegroundRole and col == 5:
            if e.entry_type in OUTFLOW_DISPLAY_TYPES:
                return QColor(theme.RED)
            return QColor(theme.FOREST)
        if role == Qt.FontRole and col == 5:
            f = QFont(theme.sans_family())
            f.setPointSizeF(10)
            f.setBold(True)
            return f
        if role == Qt.ToolTipRole:
            tip = [f"{ENTRY_TYPES.get(e.entry_type, e.entry_type)} · {format_brl(e.amount_cents)}"]
            if e.reference_id:
                tip.append(f"Referência: {e.reference_id}")
            if e.document_id:
                tip.append(f"Documento #{e.document_id}, linha {e.source_row or '—'}, valor original: {e.original_value or '—'}")
            if e.due_date:
                tip.append(f"Vencimento: {format_date_br(e.due_date)}")
            if e.settled_date:
                tip.append(f"Baixa: {format_date_br(e.settled_date)}")
            if e.notes:
                tip.append(f"Observação: {e.notes}")
            return "\n".join(tip)
        return None


class MoneyPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self._built = False

    def refresh(self):
        if not self._built:
            self._build()
            self._built = True
        self._sync_filters()
        self._reload()

    # ------------------------------------------------------------------
    def _build(self):
        v = self.v
        v.addWidget(PageHeader(
            "Meu dinheiro",
            "O que entrou, o que saiu, o que é seu.",
            "Cada lançamento tem um tipo. O tipo certo separa resultado de caixa e evita confusão.",
        ))
        row = QHBoxLayout()
        row.setSpacing(8)
        add = btn("＋ Novo lançamento", "Primary", "Registrar venda, despesa, retirada, empréstimo (Ctrl+N)")
        add.clicked.connect(lambda: self.window.open_new_entry())
        imp = btn("Importar documentos", "Ghost")
        imp.clicked.connect(lambda: self.window.navigate("Documentos"))
        help_b = btn("O que é cada tipo?", "Quiet")
        help_b.clicked.connect(self.window.open_help)
        row.addWidget(add)
        row.addWidget(imp)
        row.addStretch(1)
        row.addWidget(help_b)
        v.addLayout(row)
        v.addWidget(hline(soft=True))

        # filtros
        filters = QGridLayout()
        filters.setSpacing(10)
        self.period_combo = QComboBox()
        self.period_combo.addItem("Mês selecionado", "mes")
        self.period_combo.addItem("Últimos 3 meses", "3m")
        self.period_combo.addItem("Todo o histórico", "todos")
        self.view_combo = QComboBox()
        self.view_combo.addItem("Todos os lançamentos", "todos")
        self.view_combo.addItem("Resultado · vendas, custos e despesas", "resultado")
        self.view_combo.addItem("Caixa · movimentos efetivados", "caixa")
        self.type_combo = QComboBox()
        self.type_combo.addItem("Todos os tipos", None)
        for k, t in ENTRY_TYPES.items():
            self.type_combo.addItem(t, k)
        self.status_combo = QComboBox()
        self.status_combo.addItem("Todas as situações", None)
        all_status = []
        for opts in STATUS_OPTIONS.values():
            for s in opts:
                if s not in all_status:
                    all_status.append(s)
        for s in all_status:
            self.status_combo.addItem(STATUS_LABELS.get(s, s), s)
        self.origin_combo = QComboBox()
        self.origin_combo.addItem("Todas as origens", None)
        self.origin_combo.addItem("Manual", "manual")
        self.origin_combo.addItem("Importado", "import")
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar na descrição…")
        self.search_edit.setMinimumWidth(170)
        self.search_edit.setClearButtonEnabled(True)
        for i, (lbl_text, wdg) in enumerate([("PERÍODO", self.period_combo), ("VISÃO", self.view_combo), ("TIPO", self.type_combo),
                              ("SITUAÇÃO", self.status_combo), ("ORIGEM", self.origin_combo), ("BUSCAR", self.search_edit)]):
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(lbl_text, "SubTitle", wrap=False))
            col.addWidget(wdg)
            filters.addLayout(col, i // 3, i % 3)
            filters.setColumnStretch(i % 3, 1)
        v.addLayout(filters)

        self.summary_label = label("", "Muted")
        self.summary_label.setTextFormat(Qt.RichText)
        v.addWidget(self.summary_label)

        self.model = EntryTableModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setSortingEnabled(False)
        self.table.doubleClicked.connect(lambda _: self._edit_selected())
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setHighlightSections(False)
        self.table.setMinimumHeight(320)
        v.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        edit = btn("Editar selecionado", "Ghost")
        edit.clicked.connect(self._edit_selected)
        delete = btn("Excluir selecionado", "Danger")
        delete.clicked.connect(self._delete_selected)
        self.count_label = label("", "Small", wrap=False)
        actions.addWidget(edit)
        actions.addWidget(delete)
        actions.addStretch(1)
        actions.addWidget(self.count_label)
        v.addLayout(actions)
        self.empty_note = InfoNote(
            "Nenhum lançamento encontrado com estes filtros. Registre um lançamento ou importe uma planilha. "
            "Lembre-se: uma venda a prazo conta no faturamento, mas só entra no caixa quando é recebida; "
            "empréstimo e aporte aumentam o caixa sem serem faturamento; retirada reduz o caixa sem ser despesa.",
            "info", "Dica")
        v.addWidget(self.empty_note)

        for combo in (self.period_combo, self.view_combo, self.type_combo, self.status_combo, self.origin_combo):
            combo.currentIndexChanged.connect(self._reload)
        self.search_edit.textChanged.connect(self._reload)

    def _sync_filters(self):
        pass

    def _current_range(self):
        w = self.window
        mode = self.period_combo.currentData()
        if mode == "todos":
            return None, None
        s, nm = month_range(w.year, w.month)
        end = nm - __import__("datetime").timedelta(days=1)
        if mode == "3m":
            s = add_months(s, -2)
        return s.isoformat(), end.isoformat()

    def _reload(self):
        w = self.window
        biz = w.business
        if biz is None:
            return
        start, end = self._current_range()
        entries = w.service.list_entries(
            biz.id, start=start, end=end,
            entry_type=self.type_combo.currentData(),
            origin=self.origin_combo.currentData(),
            status=self.status_combo.currentData(),
        )
        view = self.view_combo.currentData()
        if view == "resultado":
            def is_result(e):
                if e.status in {"cancelado", "previsto"}:
                    return False
                if e.entry_type in REVENUE_TYPES:
                    return e.status in {"recebido", "a_receber", "realizado"}
                if e.entry_type in OPERATIONAL_EXPENSE_TYPES:
                    return e.status in {"pago", "a_pagar", "realizado"}
                return False
            entries = [e for e in entries if is_result(e)]
        elif view == "caixa":
            entries = [e for e in entries if e.entry_type == "saldo_inicial" or is_cash_inflow(e) or is_cash_outflow(e)]
        q = self.search_edit.text().strip().lower()
        if q:
            entries = [e for e in entries if q in (e.description or "").lower() or q in (e.category or "").lower()]
        self.model.set_entries(entries)
        total = sum(int(e.amount_cents) for e in entries)
        self.summary_label.setText(
            f"<span style='color:{theme.NEUTRAL}'>Exibindo</span> <b>{len(entries)}</b> "
            f"<span style='color:{theme.NEUTRAL}'>lançamento(s) · soma dos valores</span> <b>{format_brl(total)}</b> "
            f"<span style='color:{theme.NEUTRAL}'>· visão:</span> {self.view_combo.currentText().split(' (')[0].lower()}"
        )
        self.count_label.setText(f"{len(entries)} linha(s)")
        self.empty_note.setVisible(len(entries) == 0)
        self.table.setVisible(len(entries) > 0)

    # ------------------------------------------------------------------
    def _selected_entry(self):
        idx = self.table.currentIndex()
        if not idx.isValid():
            return None
        return self.model.entry_at(idx.row())

    def _edit_selected(self):
        e = self._selected_entry()
        if not e:
            self.window.show_toast("Selecione um lançamento na tabela para editar.")
            return
        w = self.window
        dlg = EntryDialog(w.service, w.business.id, entry=e, parent=self)
        if dlg.exec():
            w.show_toast("Lançamento atualizado.")
            w.on_data_changed()

    def _delete_selected(self):
        e = self._selected_entry()
        if not e:
            self.window.show_toast("Selecione um lançamento na tabela para excluir.")
            return
        if not confirm(self, "Excluir lançamento",
                       f"Excluir o lançamento “{e.description or ENTRY_TYPES.get(e.entry_type)}” de "
                       f"{format_brl(e.amount_cents)} em {format_date_br(e.entry_date)}?\n\n"
                       "O arquivo original de onde ele veio não é alterado. A exclusão fica registrada no histórico.",
                       "Excluir", danger=True):
            return
        w = self.window
        w.service.delete_entry(w.business.id, e.id)
        w.show_toast("Lançamento excluído. O histórico registrou a alteração.")
        w.on_data_changed()
