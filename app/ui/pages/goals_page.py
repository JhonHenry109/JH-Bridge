"""Metas: 'Onde você quer chegar?'"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core.constants import GOAL_TYPES
from app.core.money import format_brl, format_date_br, format_percent
from app.ui.dialogs import GoalDialog, confirm
from app.ui.widgets import AnimatedBar, EmptyState, InfoNote, MetricBlock, PageHeader, Pill, ScrollPage, btn, hline, label


def _situation_pill_kind(situation: str) -> str:
    return {"atingida": "good", "em_andamento": "info", "nao_iniciada": "neutral",
            "dados_insuficientes": "warn", "nao_atingida": "bad"}.get(situation, "neutral")


class GoalsPage(ScrollPage):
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
            "Metas",
            "Onde você quer chegar?",
            "Uma meta mostra quanto falta. O resultado do período anterior serve de referência, não de progresso.",
        ))
        row = QHBoxLayout()
        add = btn("＋ Nova meta", "Primary")
        add.clicked.connect(self._new_goal)
        row.addWidget(add)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(hline(soft=True))

        evals = w.service.evaluate_goals(biz.id)
        if not evals:
            v.addWidget(EmptyState(
                "Nenhuma meta ainda.",
                "Comece por uma meta simples: quanto quer faturar ou quanto quer reduzir de despesa, e até quando. "
                "Você pode ter várias metas, e o programa avisa quando uma pode prejudicar a outra.",
                "Criar minha primeira meta", self._new_goal,
            ))
            return

        # alerta de conflito entre metas
        types = {g["goal"].goal_type for g in evals}
        growth = types & {"aumentar_faturamento", "aumentar_vendas"}
        protect = types & {"aumentar_resultado", "reduzir_despesas"}
        if growth and protect:
            v.addWidget(InfoNote(
                "Você tem metas de crescimento e também de resultado ou redução de despesas. "
                "Algumas ações para vender mais — como descontos — podem reduzir o resultado. "
                "Antes de decidir, simule no laboratório de Cenários.", "warn", "Atenção entre metas"))

        for g in evals:
            v.addWidget(self._goal_card(g))

    def _new_goal(self):
        w = self.window
        a = w.service.analyze(w.business.id, w.year, w.month)
        default_target = None
        for ev in a["goal_evals"]:
            if ev["goal"].goal_type == "aumentar_faturamento" and ev["evaluation"].get("target_cents"):
                default_target = ev["evaluation"]["target_cents"]
        if default_target is None and a["metrics"].get("faturamento_cents"):
            default_target = int(a["metrics"]["faturamento_cents"] * 1.15)
        dlg = GoalDialog(w.service, w.business.id, default_target, (w.year, w.month), parent=self)
        if dlg.exec():
            w.show_toast("Meta criada. Acompanhe o progresso aqui.")
            w.on_data_changed()

    def _goal_card(self, g: dict) -> QWidget:
        goal = g["goal"]
        ev = g["evaluation"]
        w = self.window
        box = QFrame()
        box.setObjectName("Block")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = label(goal.title, "BigStatement")
        head.addWidget(title, 1)
        head.addWidget(Pill(g["situation_label"], _situation_pill_kind(ev["situation"])))
        lay.addLayout(head)
        sub = f"{GOAL_TYPES.get(goal.goal_type, goal.goal_type)} · {format_date_br(goal.start_date)} a {format_date_br(goal.end_date)}"
        lay.addWidget(label(sub, "Small"))

        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        blocks = [
            MetricBlock("Objetivo", format_brl(ev.get("target_cents"))),
            MetricBlock("Valor atual", format_brl(ev.get("current_cents"))),
            MetricBlock("Quanto falta", format_brl(ev.get("difference_cents")) if ev.get("difference_cents") is not None else "—",
                        "negativo significa que passou do objetivo" if ev.get("difference_cents") is not None and ev["difference_cents"] < 0 else ""),
        ]
        for i, b in enumerate(blocks):
            grid.addWidget(b, 0, i)
        # progresso
        prog_col = QVBoxLayout()
        prog_col.setSpacing(4)
        prog_col.addWidget(label("PROGRESSO", "SubTitle", wrap=False))
        bar = AnimatedBar(value=(float(ev["progress_pct"]) / 100.0) if ev.get("progress_pct") is not None else 0.0,
                          height=8, color="#25483B" if ev["situation"] != "nao_atingida" else "#9B3B2E")
        prog_col.addWidget(bar)
        prog_text = format_percent(ev.get("progress_pct")) if ev.get("has_progress") else "Ainda sem progresso calculável"
        prog_col.addWidget(label(prog_text, "SerifNumber" if ev.get("has_progress") else "Small", wrap=False))
        prog_holder = QWidget()
        prog_holder.setLayout(prog_col)
        grid.addWidget(prog_holder, 0, 3)
        for i in range(4):
            grid.setColumnStretch(i, 1)
        lay.addLayout(grid)

        # referência e crescimento necessário
        ref_bits = []
        if ev.get("reference_cents") is not None:
            ref_bits.append(f"Referência ({ev.get('reference_label', 'período anterior')}): {format_brl(ev['reference_cents'])}")
        if ev.get("required_pct") is not None:
            if goal.goal_type == "reduzir_despesas":
                ref_bits.append(f"Redução necessária sobre a referência: {format_percent(ev['required_pct'])}")
            else:
                ref_bits.append(f"Crescimento necessário sobre a referência: {format_percent(ev['required_pct'])}")
        if ref_bits:
            lay.addWidget(label(" · ".join(ref_bits), "Body"))

        lay.addWidget(label(g["text"], "Body"))
        if ev.get("note"):
            lay.addWidget(label(ev["note"], "Small"))
        if goal.note:
            lay.addWidget(label(f"Observação: {goal.note}", "Small"))
        lay.addWidget(label(
            "Dados utilizados: lançamentos do período da meta. Sem registros no período, a situação é “ainda não iniciada” "
            "ou “dados insuficientes” — nunca progresso inventado.", "Small"))

        row = QHBoxLayout()
        if goal.goal_type == "aumentar_faturamento" and ev.get("target_cents"):
            sim = btn("Simular cenários para esta meta", "Ghost")
            sim.clicked.connect(lambda _, target=ev["target_cents"]: self._simulate(target))
            row.addWidget(sim)
        rm = btn("Excluir meta", "Danger")
        rm.clicked.connect(lambda _, gid=goal.id, t=goal.title: self._delete(gid, t))
        row.addWidget(rm)
        row.addStretch(1)
        lay.addLayout(row)
        return box

    def _simulate(self, target_cents: int):
        self.window.scenario_prefill = {"goal_revenue_cents": target_cents}
        self.window.navigate("Cenários", subtab=0)

    def _delete(self, goal_id: int, title: str):
        if not confirm(self, "Excluir meta", f"Excluir a meta “{title}”?", "Excluir", danger=True):
            return
        self.window.service.delete_goal(self.window.business.id, goal_id)
        self.window.show_toast("Meta excluída.")
        self.window.on_data_changed()
