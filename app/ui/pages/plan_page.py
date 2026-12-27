"""Meu plano: recomendações viram ações, um passo de cada vez."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget,
)

from app.core.constants import (
    ACTION_STATUS_LABELS, RESTRICTION_CODES,
)
from app.core.money import format_brl, format_date_br
from app.exporters import exporters
from app.ui import theme
from app.ui.dialogs import (
    ActionCompleteDialog, ActionDialog, StrategyDetailDialog, confirm,
)
from app.ui.widgets import Expandable, InfoNote, PageHeader, Pill, ScrollPage, SectionTitle, btn, hline, label

CATEGORIES = {
    "todas": "Todas as categorias",
    "organizacao_financeira": "Organização financeira",
    "reducao_gastos": "Redução de gastos",
    "crescimento_comercial": "Crescimento comercial",
    "organizacao_operacional": "Organização operacional",
}


def _orientation_kind(o: str) -> str:
    return {"risco": "bad", "investigar": "warn", "teste": "info", "oportunidade": "good",
            "manter": "good", "dados_insuficientes": "neutral", "incompativel": "warn"}.get(o, "info")


def _status_kind(status: str) -> str:
    return {"nao_iniciada": "neutral", "em_andamento": "info", "realizada": "good",
            "adiada": "warn", "nao_viavel": "warn", "abandonada": "neutral"}.get(status, "neutral")


class PlanPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window

    def refresh(self):
        self.clear()
        w = self.window
        biz = w.business
        if biz is None:
            return
        v = self.v
        v.addWidget(PageHeader(
            "Meu plano",
            "Um passo de cada vez.",
            "Transforme recomendações em ações pequenas, com prazo e um indicador para saber se funcionou.",
        ))
        rec_data = w.service.recommendations(biz.id, w.year, w.month)
        rec = rec_data["recommendations"]
        actions = w.service.list_actions(biz.id)
        open_actions = [a for a in actions if a["status"] in {"nao_iniciada", "em_andamento"}]
        other_actions = [a for a in actions if a["status"] not in {"nao_iniciada", "em_andamento"}]
        open_strategy_ids = {a.get("strategy_id") for a in open_actions if a.get("strategy_id")}

        # ---------------------------------------------------------- o que fazer agora
        v.addWidget(SectionTitle("O que fazer agora", f"Relacionado ao período {w.period_label()}"))
        if rec["conclusion"]:
            v.addWidget(label(rec["conclusion"], "Body"))
        if rec["maintain_only"]:
            v.addWidget(InfoNote(
                "Nenhuma mudança é necessária com base nas evidências disponíveis. Você pode registrar uma ação sua "
                "ou explorar a biblioteca de estratégias abaixo.", "info", "Manter estratégia atual"))
        if rec["no_viable"]:
            v.addWidget(InfoNote(
                "Todas as estratégias relacionadas ao diagnóstico conflitam com restrições suas. "
                "Revise as restrições abaixo ou traga mais dados.", "warn", "Nenhuma estratégia compatível"))
        for item in rec["recommendations"][:3]:
            v.addWidget(self._rec_row(item, open_strategy_ids))
        if rec["blocked"]:
            exp = Expandable(f"{len(rec['blocked'])} estratégia(s) relacionada(s) ficaram de fora pelas suas restrições")
            for b in rec["blocked"]:
                exp.add_widget(label(
                    f"• {b['strategy']['name']} — motivo: {'; '.join(b['blockers'])}.", "Small"))
            v.addWidget(exp)

        # ---------------------------------------------------------- minhas ações
        v.addWidget(hline())
        head = QHBoxLayout()
        head.addWidget(SectionTitle("Minhas ações", f"{len(open_actions)} em aberto · {len(other_actions)} no histórico"))
        head.addStretch(1)
        add_btn = btn("＋ Nova ação", "Ghost")
        add_btn.clicked.connect(self._new_action)
        head.addWidget(add_btn)
        v.addLayout(head)
        if not open_actions:
            v.addWidget(InfoNote(
                "Nenhuma ação em aberto. Adicione uma sugestão acima ou crie uma ação sua. "
                "Poucas ações por vez funcionam melhor que uma lista enorme.", "info"))
        for a in open_actions:
            v.addWidget(self._action_card(a, open_card=True))
        if other_actions:
            exp2 = Expandable(f"Ver ações concluídas, adiadas ou não viáveis ({len(other_actions)})")
            for a in other_actions:
                exp2.add_widget(self._action_card(a, open_card=False))
            v.addWidget(exp2)

        # ---------------------------------------------------------- restrições
        v.addWidget(hline())
        v.addWidget(SectionTitle("O que não é viável para você", "Restrições do negócio"))
        v.addWidget(label(
            "Marque o que não dá para fazer agora. As sugestões mudam na hora. "
            "Uma restrição é uma realidade temporária, não uma impossibilidade para sempre — você pode desmarcar quando quiser.",
            "Body"))
        restr_grid = QGridLayout()
        restr_grid.setHorizontalSpacing(20)
        restr_grid.setVerticalSpacing(6)
        active = set(w.service.active_restriction_codes(biz.id))
        for i, (code, text) in enumerate(RESTRICTION_CODES.items()):
            cb = QCheckBox(text)
            cb.setChecked(code in active)
            cb.toggled.connect(lambda checked, c=code: self._toggle_restriction(c, checked))
            restr_grid.addWidget(cb, i // 3, i % 3)
        for c in range(3):
            restr_grid.setColumnStretch(c, 1)
        v.addLayout(restr_grid)

        # ---------------------------------------------------------- biblioteca
        v.addWidget(hline())
        v.addWidget(SectionTitle("Biblioteca de estratégias", f"{rec['catalog_size']} estratégias para explorar"))
        filt = QHBoxLayout()
        filt.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar estratégia…")
        self.search.setMaximumWidth(260)
        self.cat_combo = QComboBox()
        for k, t in CATEGORIES.items():
            self.cat_combo.addItem(t, k)
        filt.addWidget(self.search)
        filt.addWidget(self.cat_combo)
        filt.addStretch(1)
        exp_btn = btn("Exportar plano (CSV)", "Ghost")
        exp_btn.clicked.connect(self._export_plan)
        filt.addWidget(exp_btn)
        v.addLayout(filt)
        self.catalog_holder = QWidget()
        self.catalog_layout = QVBoxLayout(self.catalog_holder)
        self.catalog_layout.setContentsMargins(0, 4, 0, 0)
        self.catalog_layout.setSpacing(4)
        v.addWidget(self.catalog_holder)
        self.search.textChanged.connect(self._render_catalog)
        self.cat_combo.currentIndexChanged.connect(self._render_catalog)
        self._render_catalog()

        v.addWidget(label(
            "As estratégias são possibilidades para investigar, não garantias de resultado. "
            "O JH Bridge não estima retorno sem premissas informadas por você.", "Small"))
        v.addStretch(1)

    # ------------------------------------------------------------------ recomendações
    def _rec_row(self, item: dict, open_strategy_ids: set) -> QWidget:
        s = item["strategy"]
        box = QFrame()
        box.setObjectName("Block")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(Pill(item["orientation_label"], _orientation_kind(item["orientation"])))
        top.addWidget(label(CATEGORIES.get(s["category"], s["category"]), "Small", wrap=False))
        top.addStretch(1)
        lay.addLayout(top)
        lay.addWidget(label(s["name"], "SectionTitle"))
        lay.addWidget(label(f"Motivo: {item['finding_title']}. {s['objective']}", "Body"))
        lay.addWidget(label(
            f"Possíveis gastos: {s.get('possible_costs', '—')} · Indicador de sucesso: {s.get('indicator', '—')}",
            "Small"))
        row = QHBoxLayout()
        if s["id"] in open_strategy_ids:
            row.addWidget(Pill("Já está no seu plano", "info"))
        else:
            add = btn("Adicionar ao plano", "Primary")
            add.clicked.connect(lambda _, strat=s: self._add_strategy(strat))
            row.addWidget(add)
        view = btn("Ver estratégia", "Ghost")
        view.clicked.connect(lambda _, strat=s: self._view_strategy(strat))
        row.addWidget(view)
        row.addStretch(1)
        lay.addLayout(row)
        return box

    def _add_strategy(self, strategy: dict):
        w = self.window
        res = w.service.add_action(w.business.id, {
            "strategy_id": strategy["id"], "title": strategy["name"],
            "explanation": (strategy.get("objective", "") + " " + strategy.get("test_guidance", "")).strip(),
            "reason": "Sugerida pelo diagnóstico do período " + w.period_label(),
            "success_indicator": strategy.get("indicator", ""),
            "status": "nao_iniciada",
        })
        if res["ok"]:
            w.show_toast("Ação adicionada ao plano.")
            w.on_data_changed()
        else:
            w.show_toast(" ".join(res["errors"]))

    def _view_strategy(self, strategy: dict):
        dlg = StrategyDetailDialog(strategy, self)
        dlg.exec()
        if dlg.action_choice == "add":
            self._add_strategy(strategy)
        elif dlg.action_choice == "simulate":
            sid = strategy["id"]
            idx = 4 if sid == "avaliacao_automacao" else 2 if sid in {"divulgacao_local", "indicacoes", "fidelizacao"} else 3 if sid in {"combos_produtos", "horarios_ociosos", "avaliar_canais_entrega"} else 0
            self.window.navigate("Cenários", subtab=idx)

    # ------------------------------------------------------------------ ações
    def _new_action(self):
        w = self.window
        dlg = ActionDialog(w.service, w.business.id, parent=self)
        if dlg.exec():
            w.show_toast("Ação criada. Um passo de cada vez.")
            w.on_data_changed()

    def _action_card(self, a: dict, open_card: bool = True) -> QWidget:
        box = QFrame()
        box.setObjectName("Block")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(Pill(ACTION_STATUS_LABELS.get(a["status"], a["status"]), _status_kind(a["status"])))
        top.addStretch(1)
        lay.addLayout(top)
        lay.addWidget(label(a["title"], "SectionTitle"))
        if a.get("explanation"):
            lay.addWidget(label(a["explanation"], "Body"))
        meta = []
        if a.get("reason"):
            meta.append(f"Motivo: {a['reason']}")
        if a.get("due_date"):
            meta.append(f"Prazo: {format_date_br(a['due_date'])}")
        if a.get("cost_cents") is not None:
            meta.append(f"Custo previsto: {format_brl(a['cost_cents'])}")
        if a.get("success_indicator"):
            meta.append(f"Indicador de sucesso: {a['success_indicator']}")
        if meta:
            lay.addWidget(label(" · ".join(meta), "Small"))
        if a.get("note"):
            lay.addWidget(label(f"Observação: {a['note']}", "Small"))
        if a.get("observed_result") or a.get("observed_cost_cents") is not None:
            bits = []
            if a.get("observed_cost_cents") is not None:
                bits.append(f"Custo observado: {format_brl(a['observed_cost_cents'])}")
            if a.get("observed_result"):
                bits.append(f"Resultado observado: {a['observed_result']}")
            bits.append("Concluir a ação não comprova sucesso: compare o indicador nos próximos meses.")
            lay.addWidget(InfoNote(" · ".join(bits), "info"))

        row = QHBoxLayout()
        row.setSpacing(6)
        if open_card:
            if a["status"] == "nao_iniciada":
                start = btn("Iniciar", "Ghost")
                start.clicked.connect(lambda _, aid=a["id"]: self._set_status(aid, "em_andamento"))
                row.addWidget(start)
            done = btn("Concluir…", "Primary")
            done.clicked.connect(lambda _, act=a: self._complete(act))
            row.addWidget(done)
            edit = btn("Editar", "Ghost")
            edit.clicked.connect(lambda _, act=a: self._edit(act))
            row.addWidget(edit)
            postpone = btn("Adiar", "Ghost")
            postpone.clicked.connect(lambda _, aid=a["id"]: self._set_status(aid, "adiada"))
            row.addWidget(postpone)
            notviable = btn("Não viável", "Ghost")
            notviable.clicked.connect(lambda _, aid=a["id"]: self._set_status(aid, "nao_viavel"))
            row.addWidget(notviable)
        else:
            if a["status"] in {"adiada", "nao_viavel", "abandonada"}:
                reopen = btn("Reabrir", "Ghost")
                reopen.clicked.connect(lambda _, aid=a["id"]: self._set_status(aid, "em_andamento"))
                row.addWidget(reopen)
            edit = btn("Editar", "Ghost")
            edit.clicked.connect(lambda _, act=a: self._edit(act))
            row.addWidget(edit)
        remove = btn("Excluir", "Danger")
        remove.clicked.connect(lambda _, act=a: self._delete(act))
        row.addWidget(remove)
        row.addStretch(1)
        lay.addLayout(row)
        return box

    def _set_status(self, action_id: int, status: str):
        w = self.window
        res = w.service.update_action(w.business.id, action_id, {"status": status})
        if res["ok"]:
            w.show_toast("Ação atualizada.")
            w.on_data_changed()

    def _complete(self, action: dict):
        dlg = ActionCompleteDialog(action, self)
        if dlg.exec():
            w = self.window
            res = w.service.update_action(w.business.id, action["id"], dlg.result_data())
            if res["ok"]:
                w.show_toast("Conclusão registrada. Compare o indicador nos próximos meses.")
                w.on_data_changed()

    def _edit(self, action: dict):
        w = self.window
        dlg = ActionDialog(w.service, w.business.id, action=action, parent=self)
        if dlg.exec():
            w.show_toast("Ação atualizada.")
            w.on_data_changed()

    def _delete(self, action: dict):
        if not confirm(self, "Excluir ação", f"Excluir a ação “{action['title']}”?", "Excluir", danger=True):
            return
        w = self.window
        w.service.delete_action(w.business.id, action["id"])
        w.show_toast("Ação excluída.")
        w.on_data_changed()

    def _toggle_restriction(self, code: str, checked: bool):
        w = self.window
        w.service.set_restriction(w.business.id, code, checked)
        w.show_toast("Restrição atualizada. As sugestões foram recalculadas.")
        w.on_data_changed()

    def _toggle_tried(self, strategy_id: str):
        w = self.window
        active = set(w.service.active_restriction_codes(w.business.id))
        code = f"ja_tentei:{strategy_id}"
        w.service.set_restriction(w.business.id, code, code not in active)
        self._render_catalog()

    # ------------------------------------------------------------------ biblioteca
    def _render_catalog(self):
        while self.catalog_layout.count():
            item = self.catalog_layout.takeAt(0)
            wdg = item.widget()
            if wdg is not None:
                wdg.setParent(None)
                wdg.deleteLater()
        w = self.window
        if w.business is None:
            return
        cat = self.cat_combo.currentData() if hasattr(self, "cat_combo") else "todas"
        search = self.search.text() if hasattr(self, "search") else ""
        items = w.service.strategy_catalog(w.business.id, category=cat, search=search)
        tried = set(w.service.tried_strategy_ids(w.business.id))
        if not items:
            self.catalog_layout.addWidget(label("Nenhuma estratégia encontrada com estes filtros.", "Body"))
            return
        for s in items:
            row = QFrame()
            row.setObjectName("Block")
            lay = QHBoxLayout(row)
            lay.setContentsMargins(14, 9, 14, 9)
            lay.setSpacing(10)
            left = QVBoxLayout()
            left.setSpacing(2)
            title_row = QHBoxLayout()
            title_row.setSpacing(8)
            title_row.addWidget(label(s["name"], "SectionTitle", wrap=False))
            if s["id"] in tried:
                title_row.addWidget(Pill("Já tentada", "neutral"))
            elif not s["available"]:
                title_row.addWidget(Pill("Incompatível com restrição", "warn"))
            title_row.addStretch(1)
            left.addLayout(title_row)
            left.addWidget(label(s["objective"], "Small"))
            if not s["available"] and s.get("blockers"):
                left.addWidget(label("Motivo: " + "; ".join(s["blockers"]), "Small"))
            lay.addLayout(left, 1)
            view = btn("Ver", "Ghost")
            view.clicked.connect(lambda _, strat=s: self._view_strategy(strat))
            lay.addWidget(view)
            if s["id"] in tried:
                again = btn("Tentar de novo", "Quiet")
                again.clicked.connect(lambda _, sid=s["id"]: self._toggle_tried(sid))
                lay.addWidget(again)
            else:
                tried_btn = btn("Já tentei", "Quiet")
                tried_btn.clicked.connect(lambda _, sid=s["id"]: self._toggle_tried(sid))
                lay.addWidget(tried_btn)
            self.catalog_layout.addWidget(row)

    def _export_plan(self):
        w = self.window
        path, _ = QFileDialog.getSaveFileName(self, "Exportar plano de ação", "plano_de_acao.csv", "CSV (*.csv)")
        if not path:
            return
        exporters.export_plan_csv(path, w.service.list_actions(w.business.id))
        w.show_toast(f"Plano exportado para {path}")
