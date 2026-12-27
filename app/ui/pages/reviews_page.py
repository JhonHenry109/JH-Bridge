"""Central de revisões: possíveis problemas nos dados, sem acusações."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from app.core.constants import REVIEW_CATEGORIES, REVIEW_STATUS_LABELS
from app.ui.dialogs import NoteDialog, confirm
from app.ui.widgets import PageHeader, Pill, ScrollPage, SectionTitle, btn, hline, label

PENDING = {"aberto", "adiado", "info_solicitada"}


def _status_kind(status: str) -> str:
    return {"aberto": "warn", "confirmado": "good", "ignorado": "neutral", "nao_aplicavel": "neutral",
            "adiado": "warn", "info_solicitada": "info"}.get(status, "neutral")


def _impact_pill(level: str) -> Pill:
    return {"alto": Pill("Alto impacto", "bad"), "medio": Pill("Impacto médio", "warn"),
            "baixo": Pill("Impacto baixo", "neutral")}.get(level, Pill("Impacto baixo", "neutral"))


class ReviewsPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.filter_status = "pendentes"
        self.filter_category = "todas"

    def refresh(self):
        self.clear()
        w = self.window
        biz = w.business
        if biz is None:
            return
        v = self.v
        v.addWidget(PageHeader(
            "Revisões",
            "O que merece uma segunda olhada.",
            "Encontrar uma inconsistência não é acusação nem prejuízo confirmado: é um convite para conferir.",
        ))
        items = w.service.list_reviews(biz.id)
        open_items = [i for i in items if i["status"] in PENDING]
        high_open = [i for i in open_items if i["impact_level"] == "alto"]

        controls = QHBoxLayout()
        controls.setSpacing(10)
        self.status_combo = QComboBox()
        self.status_combo.addItem("Pendentes (abertos, adiados, informação solicitada)", "pendentes")
        self.status_combo.addItem("Todos", "todos")
        for k, t in REVIEW_STATUS_LABELS.items():
            self.status_combo.addItem(t, k)
        idx = self.status_combo.findData(self.filter_status)
        self.status_combo.setCurrentIndex(max(0, idx))
        self.category_combo = QComboBox()
        self.category_combo.addItem("Todas as categorias", "todas")
        for k, t in REVIEW_CATEGORIES.items():
            self.category_combo.addItem(t, k)
        idx = self.category_combo.findData(self.filter_category)
        self.category_combo.setCurrentIndex(max(0, idx))
        check = btn("Verificar agora", "Ghost", "Procura duplicidades e problemas de escrita nos lançamentos")
        check.clicked.connect(self._run_scan)
        controls.addWidget(label("MOSTRAR", "SubTitle", wrap=False))
        controls.addWidget(self.status_combo)
        controls.addWidget(self.category_combo)
        controls.addStretch(1)
        controls.addWidget(check)
        v.addLayout(controls)

        summary = QHBoxLayout()
        summary.setSpacing(8)
        summary.addWidget(Pill(f"{len(open_items)} pendente(s)", "info" if open_items else "good"))
        if high_open:
            summary.addWidget(Pill(f"{len(high_open)} de alto impacto afetando indicadores", "bad"))
        summary.addStretch(1)
        v.addLayout(summary)
        v.addWidget(hline(soft=True))

        filtered = []
        for i in items:
            if self.filter_status == "pendentes" and i["status"] not in PENDING:
                continue
            if self.filter_status not in {"pendentes", "todos"} and i["status"] != self.filter_status:
                continue
            if self.filter_category != "todas" and i["category"] != self.filter_category:
                continue
            filtered.append(i)

        if not items:
            v.addWidget(label(
                "Nenhum item de revisão. Importe arquivos ou use “Verificar agora” para procurar possíveis problemas.", "Body"))
            return
        if not filtered:
            v.addWidget(label("Nenhum item com estes filtros.", "Body"))
            return
        for item in filtered:
            v.addWidget(self._review_card(item))
        v.addStretch(1)

    def _run_scan(self):
        w = self.window
        res = w.service.run_validation(w.business.id)
        w.show_toast(f"Verificação concluída: {res['created']} novo(s) item(ns). {res['total_open']} pendente(s) no total.")
        w.on_data_changed()

    def _review_card(self, item: dict) -> QWidget:
        box = QFrame()
        box.setObjectName("Block")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label(REVIEW_CATEGORIES.get(item["category"], item["category"]).upper(), "SubTitle", wrap=False))
        top.addStretch(1)
        top.addWidget(_impact_pill(item["impact_level"]))
        top.addWidget(Pill(REVIEW_STATUS_LABELS.get(item["status"], item["status"]), _status_kind(item["status"])))
        lay.addLayout(top)
        lay.addWidget(label(item["title"], "BigStatement"))

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        fields = [
            ("1. O que foi encontrado", item["found"]),
            ("2. Onde foi encontrado", item["location"]),
            ("3. Por que merece atenção", item["why"]),
            ("4. Possíveis causas", item["possible_causes"]),
            ("5. Impacto na análise", item["impact"]),
            ("6. O que você pode verificar", item["what_to_check"]),
        ]
        for i, (k, val) in enumerate(fields):
            col = (i % 2) * 2
            row = i // 2
            grid.addWidget(label(k.upper(), "SubTitle", wrap=True), row * 2, col)
            grid.addWidget(label(val or "—", "Body"), row * 2 + 1, col)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        lay.addLayout(grid)

        if item.get("resolution_note"):
            lay.addWidget(label(f"Observação da revisão: {item['resolution_note']}", "Small"))

        row = QHBoxLayout()
        row.setSpacing(6)
        if item["status"] in PENDING or item["status"] == "aberto":
            b_conf = btn("Confirmar", "Ghost")
            b_conf.clicked.connect(lambda _, it=item: self._act(it, "confirmado"))
            b_ign = btn("Ignorar com justificativa", "Ghost")
            b_ign.clicked.connect(lambda _, it=item: self._act(it, "ignorado"))
            b_na = btn("Não aplicável", "Ghost")
            b_na.clicked.connect(lambda _, it=item: self._act(it, "nao_aplicavel"))
            b_post = btn("Adiar", "Ghost")
            b_post.clicked.connect(lambda _, it=item: self._act(it, "adiado"))
            b_info = btn("Solicitar informações", "Ghost")
            b_info.clicked.connect(lambda _, it=item: self._act(it, "info_solicitada"))
            for b in (b_conf, b_ign, b_na, b_post, b_info):
                row.addWidget(b)
        else:
            reopen = btn("Reabrir", "Quiet")
            reopen.clicked.connect(lambda _, it=item: self._reopen(it))
            row.addWidget(reopen)
        row.addStretch(1)
        lay.addLayout(row)
        return box

    def _act(self, item: dict, status: str):
        w = self.window
        note = ""
        if status == "ignorado":
            dlg = NoteDialog("Ignorar com justificativa",
                             "Explique brevemente por que este item não precisa de ação. A justificativa fica registrada.",
                             required=True, ok_text="Ignorar item", parent=self)
            if not dlg.exec():
                return
            note = dlg.note()
        elif status == "confirmado":
            dlg = NoteDialog("Confirmar item", "O que foi verificado? (opcional)", required=False,
                             ok_text="Confirmar", parent=self)
            if dlg.exec():
                note = dlg.note()
        elif status == "info_solicitada":
            dlg = NoteDialog("Solicitar informações", "Que informação adicional você precisa? (opcional)",
                             required=False, ok_text="Registrar", parent=self)
            if dlg.exec():
                note = dlg.note()
        elif status == "nao_aplicavel":
            if not confirm(self, "Marcar como não aplicável", "Marcar este item como não aplicável ao seu negócio?", "Marcar"):
                return
        w.service.set_review_status(w.business.id, item["id"], status, note)
        w.show_toast("Revisão atualizada. Os indicadores afetados são recalculados.")
        w.on_data_changed()

    def _reopen(self, item: dict):
        w = self.window
        w.service.set_review_status(w.business.id, item["id"], "aberto", "")
        w.show_toast("Item reaberto.")
        w.on_data_changed()
