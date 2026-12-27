"""Cenários: 'Antes de decidir, explore as possibilidades.'"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
    QPushButton, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from app.core.money import format_brl, format_percent, parse_money
from app.engines import cashflow as cash_engine
from app.engines import scenarios as scen_engine
from app.exporters import exporters
from app.ui import theme
from app.ui.widgets import AnimatedBar, InfoNote, PageHeader, ScrollPage, btn, hline, label

TAB_NAMES = ["Três cenários", "Simulador de vendas", "Campanha", "Preço e demanda", "Automação", "Projeção de caixa"]


def _field(title: str, widget: QWidget, hint: str = "") -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(3)
    lay.addWidget(label(title, "SubTitle", wrap=True))
    lay.addWidget(widget)
    if hint:
        lay.addWidget(label(hint, "Small"))
    return w


def _money_edit(cents: int | None = None, placeholder: str = "0,00") -> QLineEdit:
    e = QLineEdit()
    e.setPlaceholderText(placeholder)
    if cents is not None:
        e.setText(f"{cents/100:.2f}".replace(".", ","))
    return e


def _num_edit(value: str = "", placeholder: str = "") -> QLineEdit:
    e = QLineEdit()
    e.setPlaceholderText(placeholder)
    e.setText(value)
    return e


def _get_money(edit: QLineEdit, name: str, required: bool = False) -> tuple[int | None, str | None]:
    txt = edit.text().strip()
    if not txt:
        if required:
            return None, f"Informe {name}."
        return 0, None
    try:
        return parse_money(txt), None
    except ValueError:
        return None, f"Valor inválido em {name}. Use, por exemplo, 1.234,56."


def _get_number(edit: QLineEdit, name: str, required: bool = True, default: float = 0.0) -> tuple[Decimal | None, str | None]:
    txt = edit.text().strip().replace(",", ".")
    if not txt:
        if required:
            return None, f"Informe {name}."
        return Decimal(str(default)), None
    try:
        return Decimal(txt), None
    except Exception:
        return None, f"Número inválido em {name}."


def _result_lines(pairs: list[tuple[str, str]], negative_keys: set[str] | None = None) -> QWidget:
    w = QWidget()
    grid = QGridLayout(w)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(4)
    negative_keys = negative_keys or set()
    for i, (k, v) in enumerate(pairs):
        grid.addWidget(label(k, "Small", wrap=True), i, 0)
        val = label(v, "Body", wrap=True)
        if k in negative_keys:
            val.setStyleSheet(f"color:{theme.RED}; font-size:13px; font-weight:600;")
        grid.addWidget(val, i, 1)
    grid.setColumnStretch(1, 1)
    return w


class ScenariosPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self._built = False
        self._prefilled_for = None
        self.last_scenario_result: dict | None = None

    # ------------------------------------------------------------------ estrutura
    def refresh(self):
        if not self._built:
            self._build()
            self._built = True
        w = self.window
        key = (w.business.id, w.year, w.month)
        if key != self._prefilled_for:
            self._prefilled_for = key
            self._prefill_all()
        prefill = getattr(w, "scenario_prefill", None)
        if prefill:
            if prefill.get("goal_revenue_cents"):
                self.sc_goal.setText(f"{prefill['goal_revenue_cents']/100:.2f}".replace(".", ","))
            w.scenario_prefill = None
            self.select_subtab(0)
            self._run_scenarios(silent=True)

    def select_subtab(self, index: int):
        if not self._built:
            self.refresh()
        index = max(0, min(index, len(self.tab_buttons) - 1))
        self.tab_buttons[index].setChecked(True)
        self.stack.setCurrentIndex(index)

    def _build(self):
        v = self.v
        v.addWidget(PageHeader(
            "Cenários",
            "Antes de decidir, explore as possibilidades.",
            "Simulações não são previsões. Mude as premissas, compare e veja o que depende de cada escolha.",
        ))
        tab_row = QHBoxLayout()
        tab_row.setSpacing(4)
        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        self.tab_buttons: list[QPushButton] = []
        for i, name in enumerate(TAB_NAMES):
            b = QPushButton(name)
            b.setObjectName("SubTab")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self.stack.setCurrentIndex(idx))
            self.tab_group.addButton(b, i)
            self.tab_buttons.append(b)
            tab_row.addWidget(b)
        tab_row.addStretch(1)
        v.addLayout(tab_row)
        v.addWidget(hline(soft=True))

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_scenarios_panel())
        self.stack.addWidget(self._build_growth_panel())
        self.stack.addWidget(self._build_campaign_panel())
        self.stack.addWidget(self._build_price_panel())
        self.stack.addWidget(self._build_automation_panel())
        self.stack.addWidget(self._build_projection_panel())
        v.addWidget(self.stack)
        self.tab_buttons[0].setChecked(True)

    # ------------------------------------------------------------------ dados de referência
    def _reference_analysis(self):
        w = self.window
        biz = w.business
        a = w.service.analyze(biz.id, w.year, w.month)
        if not a["metrics"]["has_data"]:
            ly, lm = w.service.latest_data_month(biz.id)
            a2 = w.service.analyze(biz.id, ly, lm)
            if a2["metrics"]["has_data"]:
                return a2
        return a

    def _prefill_all(self):
        w = self.window
        a = self._reference_analysis()
        m = a["metrics"]
        has = m["has_data"]
        if has:
            rev = m["faturamento_cents"] or 0
            var = m.get("custos_variaveis_cents") or 0
            fixed = m.get("despesas_fixas_cents") or 0
            rec = m.get("receitas_total_cents") or 1
            var_pct = float(Decimal(var) * 100 / Decimal(rec)) if rec else 0.0
            self.sc_ref.setText(f"{rev/100:.2f}".replace(".", ","))
            self.sc_var_pct.setText(f"{var_pct:.1f}".replace(".", ","))
            self.sc_fixed.setText(f"{fixed/100:.2f}".replace(".", ","))
        else:
            self.sc_ref.setText("")
            self.sc_var_pct.setText("60")
            self.sc_fixed.setText("")
        goal_target = None
        for ev in a["goal_evals"]:
            if ev["goal"].goal_type == "aumentar_faturamento" and ev["evaluation"].get("target_cents"):
                goal_target = ev["evaluation"]["target_cents"]
                break
        self.sc_goal.setText(f"{goal_target/100:.2f}".replace(".", ",") if goal_target else "")
        if not self.sc_new.text().strip():
            self.sc_new.setText("250,00")
        if not self.sc_invest.text().strip():
            self.sc_invest.setText("0,00")
        # simulador de vendas
        if has:
            qty = m.get("vendas_quantidade") or 0
            ticket = m.get("ticket_medio_cents") or 0
            var = m.get("custos_variaveis_cents") or 0
            fixed = m.get("despesas_fixas_cents") or 0
            self.gr_days.setValue(30)
            self.gr_txday.setText(f"{(qty/30 if qty else 0):.2f}".replace(".", ","))
            self.gr_ticket.setText(f"{ticket/100:.2f}".replace(".", ","))
            cost_sale = int(var / qty) if qty else 0
            self.gr_costsale.setText(f"{cost_sale/100:.2f}".replace(".", ","))
            self.gr_fixed.setText(f"{fixed/100:.2f}".replace(".", ","))
        if goal_target:
            self.gr_goal.setText(f"{goal_target/100:.2f}".replace(".", ","))
        # projeção de caixa
        cash = a["cash"]
        if cash.get("opening_known") and cash.get("closing_balance_cents") is not None:
            self.pj_open.setText(f"{cash['closing_balance_cents']/100:.2f}".replace(".", ","))
        else:
            self.pj_open.setText("")
        if has:
            self.pj_in.setText(f"{cash['inflows_cents']/100:.2f}".replace(".", ","))
            self.pj_out.setText(f"{cash['outflows_cents']/100:.2f}".replace(".", ","))
        self._run_scenarios(silent=True)

    # ================================================================== 1. TRÊS CENÁRIOS
    def _build_scenarios_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.sc_ref = _money_edit(placeholder="Ex.: 4.000,00")
        self.sc_var_pct = _num_edit("60", "Ex.: 60")
        self.sc_fixed = _money_edit(placeholder="Ex.: 1.200,00")
        self.sc_new = _money_edit(placeholder="Ex.: 250,00")
        self.sc_invest = _money_edit(placeholder="Ex.: 0,00")
        self.sc_goal = _money_edit(placeholder="Opcional")
        self.sc_g_pess = _num_edit("10", "Ex.: 10")
        self.sc_g_base = _num_edit("25", "Ex.: 25")
        self.sc_g_opt = _num_edit("40", "Ex.: 40")
        fields = [
            ("Faturamento de referência (R$)", self.sc_ref, "Valor atual antes da mudança"),
            ("Custos variáveis (% do faturamento)", self.sc_var_pct, "Ex.: 60 = R$ 60 de cada R$ 100 vendidos"),
            ("Despesas fixas (R$)", self.sc_fixed, "Aluguel, internet, equipe..."),
            ("Novo gasto mensal (R$)", self.sc_new, "Gasto recorrente novo (ex.: mensalidade)"),
            ("Investimento inicial (R$)", self.sc_invest, "Saída única, não é gasto mensal"),
            ("Meta de faturamento (R$)", self.sc_goal, "Opcional"),
            ("Crescimento pessimista (%)", self.sc_g_pess, "Hipótese"),
            ("Crescimento da estimativa central (%)", self.sc_g_base, "Hipótese, não previsão"),
            ("Crescimento otimista (%)", self.sc_g_opt, "Hipótese"),
        ]
        for i, (title, widget, hint) in enumerate(fields):
            grid.addWidget(_field(title, widget, hint), i // 3, i % 3)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        lay.addLayout(grid)

        btns = QHBoxLayout()
        calc = btn("Calcular cenários", "Primary")
        calc.clicked.connect(lambda: self._run_scenarios())
        save = btn("Salvar simulação", "Ghost")
        save.clicked.connect(self._save_scenario)
        export = btn("Exportar CSV", "Ghost")
        export.clicked.connect(self._export_scenarios)
        btns.addWidget(calc)
        btns.addWidget(save)
        btns.addWidget(export)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.sc_error = label("", "Small")
        self.sc_error.setStyleSheet(f"color:{theme.RED};")
        lay.addWidget(self.sc_error)
        self.sc_results_holder = QWidget()
        self.sc_results_layout = QVBoxLayout(self.sc_results_holder)
        self.sc_results_layout.setContentsMargins(0, 4, 0, 0)
        self.sc_results_layout.setSpacing(10)
        lay.addWidget(self.sc_results_holder)
        return panel

    def _params_from_fields(self) -> tuple[dict | None, str | None]:
        ref, err = _get_money(self.sc_ref, "o faturamento de referência", required=True)
        if err:
            return None, err
        var_pct, err = _get_number(self.sc_var_pct, "os custos variáveis (%)")
        if err:
            return None, err
        if var_pct is None or var_pct < 0 or var_pct > 300:
            return None, "Custos variáveis devem estar entre 0 e 300%."
        fixed, err = _get_money(self.sc_fixed, "as despesas fixas")
        if err:
            return None, err
        new, err = _get_money(self.sc_new, "o novo gasto mensal")
        if err:
            return None, err
        invest, err = _get_money(self.sc_invest, "o investimento inicial")
        if err:
            return None, err
        goal, _ = _get_money(self.sc_goal, "a meta")
        if self.sc_goal.text().strip() and (goal is None or goal <= 0):
            goal = None
        gp, err = _get_number(self.sc_g_pess, "o crescimento pessimista")
        if err:
            return None, err
        gb, err = _get_number(self.sc_g_base, "o crescimento da estimativa central")
        if err:
            return None, err
        go, err = _get_number(self.sc_g_opt, "o crescimento otimista")
        if err:
            return None, err
        return {
            "revenue_cents": ref, "variable_cost_pct": str(var_pct), "fixed_costs_cents": fixed,
            "new_monthly_cost_cents": new, "investment_cents": invest,
            "goal_revenue_cents": goal,
            "growth_pessimistic_pct": str(gp), "growth_base_pct": str(gb), "growth_optimistic_pct": str(go),
        }, None

    def _run_scenarios(self, silent: bool = False):
        while self.sc_results_layout.count():
            item = self.sc_results_layout.takeAt(0)
            wdg = item.widget()
            if wdg is not None:
                wdg.setParent(None)
                wdg.deleteLater()
            elif item.layout() is not None:
                _clear_layout(item.layout())
        if self.window.business is None:
            return
        params, err = self._params_from_fields()
        if err:
            if not silent:
                self.sc_error.setText(err)
            return
        self.sc_error.setText("")
        result = self.window.service.simulate_scenarios(self.window.business.id, params)
        self.last_scenario_result = result
        self.sc_results_layout.addWidget(hline(soft=True))
        cols = QHBoxLayout()
        cols.setSpacing(14)
        for key in result["order"]:
            cols.addWidget(self._scenario_card(result, key), 1)
        self.sc_results_layout.addLayout(cols)

        extra = QHBoxLayout()
        extra.setSpacing(24)
        cov = result.get("new_cost_coverage_revenue_cents")
        be = result.get("breakeven_after_new_cost_cents")
        if cov is not None:
            extra.addWidget(label(
                f"<b>Faturamento necessário para cobrir o novo gasto mensal:</b> {format_brl(cov)}", "Body"))
        if be is not None:
            extra.addWidget(label(
                f"<b>Ponto de equilíbrio após o novo gasto:</b> {format_brl(be)}", "Body"))
        extra.addStretch(1)
        self.sc_results_layout.addLayout(extra)
        self.sc_results_layout.addWidget(label("Premissas: " + " ".join(result["assumptions"]), "Small"))
        self.sc_results_layout.addWidget(label("Limitações: " + " ".join(result["limitations"]), "Small"))

    def _scenario_card(self, result: dict, key: str) -> QWidget:
        s = result["scenarios"][key]
        box = QFrame()
        box.setObjectName("Block")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)
        lay.addWidget(label(s["label"].upper(), "SubTitle", wrap=False))
        g = s["growth_pct"]
        gtxt = f"{'+' if g >= 0 else ''}{str(g).replace('.', ',')}% de crescimento hipotético"
        lay.addWidget(label(gtxt, "Small", wrap=True))
        res_val = label(format_brl(s["result_cents"]), "SerifNumberNeg" if s["result_cents"] < 0 else "SerifNumber", wrap=False)
        lay.addWidget(res_val)
        lay.addWidget(label("resultado operacional estimado", "Small", wrap=False))
        pairs = [
            ("Faturamento simulado", format_brl(s["revenue_cents"])),
            ("Custos variáveis", format_brl(s["variable_costs_cents"])),
            ("Despesas fixas", format_brl(s["fixed_costs_cents"])),
            ("Novos gastos", format_brl(s["new_costs_cents"])),
            ("Custos e despesas totais", format_brl(s["total_costs_cents"])),
            ("Diferença em relação à situação atual", format_brl(s["result_vs_current_cents"], show_sign=True)),
        ]
        if s.get("breakeven_cents") is not None:
            pairs.append(("Ponto de equilíbrio", format_brl(s["breakeven_cents"])))
        if s.get("investment_cents"):
            pairs.append(("Investimento inicial", format_brl(s["investment_cents"])))
            pairs.append(("Recuperação simples do investimento",
                          f"{str(s['payback_months']).replace('.', ',')} mês(es)" if s.get("payback_months") is not None else "não se recupera nestas premissas"))
        lay.addWidget(_result_lines(pairs))
        if s.get("goal_progress_pct") is not None:
            prog = float(s["goal_progress_pct"])
            lay.addWidget(label("PROGRESSO POTENCIAL DA META", "SubTitle", wrap=False))
            lay.addWidget(AnimatedBar(value=min(prog, 100) / 100, height=7))
            lay.addWidget(label(f"{format_percent(s['goal_progress_pct'])} da meta de faturamento", "Small", wrap=False))
        if s["risks"]:
            lay.addWidget(label("RISCOS IDENTIFICÁVEIS", "SubTitle", wrap=False))
            for r in s["risks"]:
                lay.addWidget(label("— " + r, "Small"))
        return box

    def _save_scenario(self):
        if not self.last_scenario_result:
            self.window.show_toast("Calcule os cenários antes de salvar.")
            return
        name = f"Simulação de {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        self.window.service.misc.save_scenario(self.window.business.id, name, self.last_scenario_result["params"],
                                               self.last_scenario_result)
        self.window.show_toast("Simulação salva no histórico deste negócio.")

    def _export_scenarios(self):
        if not self.last_scenario_result:
            self.window.show_toast("Calcule os cenários antes de exportar.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Exportar cenários", "cenarios.csv", "CSV (*.csv)")
        if not path:
            return
        exporters.export_scenarios_csv(path, self.last_scenario_result)
        self.window.show_toast(f"Cenários exportados para {path}")

    # ================================================================== 2. SIMULADOR DE VENDAS
    def _build_growth_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(
            "Faturamento = dias de funcionamento × transações por dia × ticket médio. "
            "Use para descobrir quantas vendas ou qual ticket levariam à sua meta.", "Body"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.gr_days = QSpinBox()
        self.gr_days.setRange(1, 31)
        self.gr_days.setValue(30)
        self.gr_txday = _num_edit("", "Ex.: 1,33")
        self.gr_ticket = _money_edit(placeholder="Ex.: 100,00")
        self.gr_costsale = _money_edit(placeholder="Ex.: 60,00")
        self.gr_fixed = _money_edit(placeholder="Ex.: 1.200,00")
        self.gr_extra = _money_edit(0)
        self.gr_goal = _money_edit(placeholder="Ex.: 5.000,00")
        self.gr_capacity = QComboBox()
        self.gr_capacity.addItem("Não sei informar", "nao_sei")
        self.gr_capacity.addItem("Sim, consigo atender", "sim")
        self.gr_capacity.addItem("Não, capacidade no limite", "nao")
        gfields = [
            ("Dias de funcionamento no mês", self.gr_days, ""),
            ("Transações por dia (média)", self.gr_txday, "Vendas por dia"),
            ("Ticket médio (R$)", self.gr_ticket, "Valor médio por venda"),
            ("Custo por venda (R$)", self.gr_costsale, "Custo variável de cada venda"),
            ("Gastos fixos mensais (R$)", self.gr_fixed, ""),
            ("Gastos adicionais mensais (R$)", self.gr_extra, "Opcional"),
            ("Meta de faturamento (R$)", self.gr_goal, "Opcional"),
            ("Capacidade de atendimento", self.gr_capacity, "O negócio aguenta mais vendas?"),
        ]
        for i, (title, widget, hint) in enumerate(gfields):
            grid.addWidget(_field(title, widget, hint), i // 4, i % 4)
        for c in range(4):
            grid.setColumnStretch(c, 1)
        lay.addLayout(grid)
        row = QHBoxLayout()
        calc = btn("Calcular", "Primary")
        calc.clicked.connect(self._run_growth)
        row.addWidget(calc)
        row.addStretch(1)
        lay.addLayout(row)
        self.gr_error = label("", "Small")
        self.gr_error.setStyleSheet(f"color:{theme.RED};")
        lay.addWidget(self.gr_error)
        self.gr_results = QWidget()
        self.gr_results_layout = QVBoxLayout(self.gr_results)
        self.gr_results_layout.setContentsMargins(0, 4, 0, 0)
        self.gr_results_layout.setSpacing(6)
        lay.addWidget(self.gr_results)
        return panel

    def _run_growth(self):
        _clear_layout(self.gr_results_layout)
        self.gr_error.setText("")
        days = self.gr_days.value()
        tx, err = _get_number(self.gr_txday, "as transações por dia")
        if err:
            self.gr_error.setText(err); return
        ticket, err = _get_money(self.gr_ticket, "o ticket médio", required=True)
        if err:
            self.gr_error.setText(err); return
        cost, err = _get_money(self.gr_costsale, "o custo por venda", required=True)
        if err:
            self.gr_error.setText(err); return
        fixed, err = _get_money(self.gr_fixed, "os gastos fixos", required=True)
        if err:
            self.gr_error.setText(err); return
        extra, err = _get_money(self.gr_extra, "os gastos adicionais")
        if err:
            self.gr_error.setText(err); return
        res = cash_engine.growth_simulator(days, tx, ticket, cost, fixed, extra)
        pairs = [
            ("Vendas por mês (transações)", f"{res['monthly_sales']:.2f}".replace(".", ",")),
            ("Faturamento estimado", format_brl(res["revenue_cents"])),
            ("Custos variáveis estimados", format_brl(res["variable_costs_cents"])),
            ("Gastos fixos + adicionais", format_brl(res["fixed_costs_cents"])),
            ("Resultado operacional estimado", format_brl(res["result_cents"])),
        ]
        if res.get("breakeven_sales_count"):
            pairs.append(("Vendas por mês para cobrir os gastos",
                          f"{res['breakeven_sales_count']:.2f}".replace(".", ",")))
        self.gr_results_layout.addWidget(_result_lines(pairs, {"Resultado operacional estimado"} if res["result_cents"] < 0 else set()))

        goal, _ = _get_money(self.gr_goal, "a meta")
        if goal and goal > 0:
            snap = cash_engine.sales_needed_for_goal(goal, res["revenue_cents"], ticket, int(round(res["monthly_sales"])))
            lines = []
            if snap["additional_revenue_cents"] <= 0:
                lines.append(f"Com estas premissas, o faturamento já alcança a meta de {format_brl(goal)}.")
            else:
                lines.append(f"Faturamento adicional necessário para a meta de {format_brl(goal)}: {format_brl(snap['additional_revenue_cents'])}.")
                if snap["additional_sales"] is not None:
                    lines.append(f"Vendas adicionais por mês, mantendo o ticket: {snap['additional_sales']:.2f}".replace(".", ","))
                if snap["required_ticket_cents"] is not None:
                    lines.append(
                        f"Ou elevar o ticket médio para {format_brl(snap['required_ticket_cents'])} "
                        f"(+{format_percent(snap['ticket_growth_pct'])}), o que pode reduzir a demanda.")
            self.gr_results_layout.addWidget(label(" ".join(lines), "Body"))
        cap = self.gr_capacity.currentData()
        if cap == "nao":
            self.gr_results_layout.addWidget(InfoNote(
                "Você indicou que a capacidade está no limite. Vendas adicionais podem não ser atendidas sem mudar a operação.", "warn"))
        elif cap == "nao_sei":
            self.gr_results_layout.addWidget(label(
                "Capacidade de atendimento não confirmada: verifique se o negócio consegue atender às vendas adicionais.", "Small"))
        for a in res["assumptions"]:
            self.gr_results_layout.addWidget(label("Premissa: " + a, "Small"))

    # ================================================================== 3. CAMPANHA
    def _build_campaign_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(
            "Avalie uma campanha de divulgação ou ação de aquisição de clientes. "
            "O sistema não inventa custo de aquisição nem assume que toda pessoa alcançada compra.", "Body"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.cp_invest = _money_edit(30000, "Ex.: 300,00")
        self.cp_duration = QSpinBox()
        self.cp_duration.setRange(1, 24)
        self.cp_duration.setValue(1)
        self.cp_margin = _money_edit(4000, "Ex.: 40,00")
        self.cp_sales = _num_edit("10", "Ex.: 10")
        self.cp_extra = _money_edit(0)
        self.cp_capacity = QComboBox()
        self.cp_capacity.addItem("Não sei informar", "nao_sei")
        self.cp_capacity.addItem("Sim, consigo atender", "sim")
        self.cp_capacity.addItem("Não, capacidade no limite", "nao")
        fields = [
            ("Investimento previsto na campanha (R$)", self.cp_invest, "Total da ação"),
            ("Duração (meses)", self.cp_duration, ""),
            ("Margem estimada por nova venda (R$)", self.cp_margin, "Quanto sobra de cada venda"),
            ("Vendas adicionais hipotéticas", self.cp_sales, "Total no período da campanha"),
            ("Gastos adicionais mensais (R$)", self.cp_extra, "Opcional"),
            ("Capacidade de atendimento", self.cp_capacity, ""),
        ]
        for i, (title, widget, hint) in enumerate(fields):
            grid.addWidget(_field(title, widget, hint), i // 3, i % 3)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        lay.addLayout(grid)
        row = QHBoxLayout()
        calc = btn("Calcular impacto", "Primary")
        calc.clicked.connect(self._run_campaign)
        row.addWidget(calc)
        row.addStretch(1)
        lay.addLayout(row)
        self.cp_error = label("", "Small")
        self.cp_error.setStyleSheet(f"color:{theme.RED};")
        lay.addWidget(self.cp_error)
        self.cp_results = QWidget()
        self.cp_results_layout = QVBoxLayout(self.cp_results)
        self.cp_results_layout.setContentsMargins(0, 4, 0, 0)
        self.cp_results_layout.setSpacing(6)
        lay.addWidget(self.cp_results)
        return panel

    def _run_campaign(self):
        _clear_layout(self.cp_results_layout)
        self.cp_error.setText("")
        invest, err = _get_money(self.cp_invest, "o investimento", required=True)
        if err:
            self.cp_error.setText(err); return
        margin, err = _get_money(self.cp_margin, "a margem por venda", required=True)
        if err:
            self.cp_error.setText(err); return
        extra, err = _get_money(self.cp_extra, "os gastos adicionais")
        if err:
            self.cp_error.setText(err); return
        sales, err = _get_number(self.cp_sales, "as vendas adicionais hipotéticas")
        if err:
            self.cp_error.setText(err); return
        cap = {"sim": True, "nao": False}.get(self.cp_capacity.currentData())
        res = scen_engine.evaluate_campaign({
            "investment_cents": invest, "duration_months": self.cp_duration.value(),
            "margin_per_sale_cents": margin, "extra_sales": str(sales),
            "extra_monthly_costs_cents": extra, "capacity_ok": cap,
        })
        pairs = [
            ("Contribuição incremental (margem × vendas adicionais)", format_brl(res["incremental_contribution_cents"])),
            ("Custo incremental (investimento + gastos adicionais)", format_brl(res["incremental_cost_cents"])),
            ("Resultado incremental", format_brl(res["incremental_result_cents"], show_sign=True)),
            ("Vendas necessárias para cobrir o custo", str(res["sales_to_cover_cost"]) if res["sales_to_cover_cost"] is not None else "—"),
            ("Impacto no caixa no início", format_brl(res["cash_impact_cents"], show_sign=True)),
            ("Prazo de recuperação simples", f"{str(res['payback_months']).replace('.', ',')} mês(es)" if res.get("payback_months") is not None else "não se recupera nestas premissas"),
        ]
        self.cp_results_layout.addWidget(_result_lines(
            pairs, {"Resultado incremental"} if res["incremental_result_cents"] < 0 else set()))
        for r in res["risks"]:
            self.cp_results_layout.addWidget(label("Risco: " + r, "Small"))
        for l in res["limitations"]:
            self.cp_results_layout.addWidget(label("Limitação: " + l, "Small"))

    # ================================================================== 4. PREÇO E DEMANDA
    def _build_price_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(
            "Simule uma mudança de preço informando também o que pode acontecer com a quantidade de vendas. "
            "Aumentar preço não mantém as vendas constantes por si só.", "Body"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.pr_ticket = _money_edit(10000, "Ex.: 100,00")
        self.pr_new_ticket = _money_edit(11000, "Ex.: 110,00")
        self.pr_sales = _num_edit("40", "Ex.: 40")
        self.pr_new_sales = _num_edit("36", "Ex.: 36")
        self.pr_unit_cost = _money_edit(6000, "Ex.: 60,00")
        fields = [
            ("Ticket atual (R$)", self.pr_ticket, ""),
            ("Novo ticket (R$)", self.pr_new_ticket, ""),
            ("Vendas atuais por mês", self.pr_sales, ""),
            ("Vendas simuladas por mês", self.pr_new_sales, "Informe você a demanda esperada"),
            ("Custo variável unitário (R$)", self.pr_unit_cost, "Custo de cada venda"),
        ]
        for i, (title, widget, hint) in enumerate(fields):
            grid.addWidget(_field(title, widget, hint), 0, i)
            grid.setColumnStretch(i, 1)
        lay.addLayout(grid)
        row = QHBoxLayout()
        calc = btn("Comparar preço e demanda", "Primary")
        calc.clicked.connect(self._run_price)
        row.addWidget(calc)
        row.addStretch(1)
        lay.addLayout(row)
        self.pr_error = label("", "Small")
        self.pr_error.setStyleSheet(f"color:{theme.RED};")
        lay.addWidget(self.pr_error)
        self.pr_results = QWidget()
        self.pr_results_layout = QVBoxLayout(self.pr_results)
        self.pr_results_layout.setContentsMargins(0, 4, 0, 0)
        self.pr_results_layout.setSpacing(6)
        lay.addWidget(self.pr_results)
        return panel

    def _run_price(self):
        _clear_layout(self.pr_results_layout)
        self.pr_error.setText("")
        ticket, err = _get_money(self.pr_ticket, "o ticket atual", required=True)
        if err:
            self.pr_error.setText(err); return
        nticket, err = _get_money(self.pr_new_ticket, "o novo ticket", required=True)
        if err:
            self.pr_error.setText(err); return
        ucost, err = _get_money(self.pr_unit_cost, "o custo variável unitário")
        if err:
            self.pr_error.setText(err); return
        s1, err = _get_number(self.pr_sales, "as vendas atuais")
        if err:
            self.pr_error.setText(err); return
        s2, err = _get_number(self.pr_new_sales, "as vendas simuladas")
        if err:
            self.pr_error.setText(err); return
        res = scen_engine.evaluate_price_change({
            "current_ticket_cents": ticket, "new_ticket_cents": nticket,
            "current_sales": str(s1), "new_sales": str(s2), "unit_variable_cost_cents": ucost,
        })
        pairs = [
            ("Faturamento atual", format_brl(res["current"]["revenue_cents"])),
            ("Faturamento simulado", format_brl(res["simulated"]["revenue_cents"])),
            ("Margem de contribuição atual", format_brl(res["current"]["contribution_cents"])),
            ("Margem de contribuição simulada", format_brl(res["simulated"]["contribution_cents"])),
            ("Variação do faturamento", format_brl(res["revenue_diff_cents"], show_sign=True)),
            ("Variação da margem de contribuição", format_brl(res["contribution_diff_cents"], show_sign=True)),
        ]
        self.pr_results_layout.addWidget(_result_lines(
            pairs, {"Variação da margem de contribuição"} if res["contribution_diff_cents"] < 0 else set()))
        self.pr_results_layout.addWidget(label(res["note"], "Small"))

    # ================================================================== 5. AUTOMAÇÃO
    def _build_automation_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(
            "Automatizar uma tarefa libera tempo. Tempo liberado só vira economia financeira se você informar "
            "quanto vale uma hora do seu tempo. O sistema mostra quando a automação não compensa.", "Body"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.au_h_before = _num_edit("20", "Horas por mês")
        self.au_h_after = _num_edit("6", "Horas por mês")
        self.au_setup = _money_edit(0, "Ex.: 200,00")
        self.au_monthly = _money_edit(0, "Ex.: 50,00")
        self.au_maint = _money_edit(0, "Ex.: 0,00")
        self.au_months = QSpinBox()
        self.au_months.setRange(1, 36)
        self.au_months.setValue(12)
        self.au_hour = _money_edit(0, "Opcional")
        fields = [
            ("Horas gastas hoje por mês", self.au_h_before, ""),
            ("Horas estimadas após automação por mês", self.au_h_after, ""),
            ("Custo de implantação (R$)", self.au_setup, ""),
            ("Custo mensal da ferramenta (R$)", self.au_monthly, ""),
            ("Manutenção mensal (R$)", self.au_maint, ""),
            ("Horizonte de avaliação (meses)", self.au_months, ""),
            ("Valor de uma hora do seu tempo (R$)", self.au_hour, "Deixe 0 se não quiser estimar"),
        ]
        for i, (title, widget, hint) in enumerate(fields):
            grid.addWidget(_field(title, widget, hint), i // 4, i % 4)
        for c in range(4):
            grid.setColumnStretch(c, 1)
        lay.addLayout(grid)
        row = QHBoxLayout()
        calc = btn("Avaliar automação", "Primary")
        calc.clicked.connect(self._run_automation)
        row.addWidget(calc)
        row.addStretch(1)
        lay.addLayout(row)
        self.au_error = label("", "Small")
        self.au_error.setStyleSheet(f"color:{theme.RED};")
        lay.addWidget(self.au_error)
        self.au_results = QWidget()
        self.au_results_layout = QVBoxLayout(self.au_results)
        self.au_results_layout.setContentsMargins(0, 4, 0, 0)
        self.au_results_layout.setSpacing(6)
        lay.addWidget(self.au_results)
        return panel

    def _run_automation(self):
        _clear_layout(self.au_results_layout)
        self.au_error.setText("")
        hb, err = _get_number(self.au_h_before, "as horas atuais")
        if err:
            self.au_error.setText(err); return
        ha, err = _get_number(self.au_h_after, "as horas após automação")
        if err:
            self.au_error.setText(err); return
        setup, err = _get_money(self.au_setup, "o custo de implantação")
        if err:
            self.au_error.setText(err); return
        monthly, err = _get_money(self.au_monthly, "o custo mensal")
        if err:
            self.au_error.setText(err); return
        maint, err = _get_money(self.au_maint, "a manutenção mensal")
        if err:
            self.au_error.setText(err); return
        hour, err = _get_money(self.au_hour, "o valor da hora")
        if err:
            self.au_error.setText(err); return
        res = scen_engine.evaluate_automation({
            "hours_before_month": str(hb), "hours_after_month": str(ha),
            "setup_cost_cents": setup, "monthly_cost_cents": monthly,
            "maintenance_monthly_cents": maint, "horizon_months": self.au_months.value(),
            "hour_value_cents": hour,
        })
        pairs = [
            ("Horas liberadas no horizonte", f"{res['hours_saved_total']:.2f}".replace(".", ",") + " h"),
            ("Custo total no horizonte", format_brl(res["total_cost_cents"])),
            ("Valor do tempo liberado", format_brl(res["time_value_cents"]) if hour else "não informado"),
            ("Economia financeira líquida", format_brl(res["financial_saving_cents"]) if res["financial_saving_cents"] is not None else "não calculável sem valor da hora"),
            ("Prazo de recuperação", f"{str(res['payback_months']).replace('.', ',')} mês(es)" if res.get("payback_months") is not None else "—"),
        ]
        self.au_results_layout.addWidget(_result_lines(pairs))
        if res["worth_it"] is True:
            self.au_results_layout.addWidget(InfoNote(
                "Com suas premissas, o valor do tempo liberado supera o custo no período escolhido.", "info", "Conclusão"))
        elif res["worth_it"] is False:
            self.au_results_layout.addWidget(InfoNote(
                "Com suas premissas, a automação não compensa: o custo é maior que o valor do tempo liberado. "
                "Isso pode mudar se o custo cair ou se o tempo liberado render vendas.", "warn", "Conclusão"))
        else:
            self.au_results_layout.addWidget(InfoNote(
                "A automação não libera horas com as premissas atuais.", "warn", "Conclusão"))
        self.au_results_layout.addWidget(label(res["note"], "Small"))

    # ================================================================== 6. PROJEÇÃO DE CAIXA
    def _build_projection_panel(self) -> QWidget:
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(
            "Horizonte financeiro: projete o caixa de 1 a 6 meses com entradas e saídas previstas. "
            "Valores recorrentes se repetem todo mês; pagamentos pontuais entram só no mês escolhido.", "Body"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.pj_open = _money_edit(placeholder="Saldo de caixa hoje")
        self.pj_in = _money_edit(placeholder="Ex.: 4.000,00")
        self.pj_out = _money_edit(placeholder="Ex.: 3.500,00")
        self.pj_months = QComboBox()
        for i in range(1, 7):
            self.pj_months.addItem(f"{i} mês(es)", i)
        self.pj_months.setCurrentIndex(2)
        self.pj_once_in_month = QSpinBox()
        self.pj_once_in_month.setRange(1, 6)
        self.pj_once_in = _money_edit(0)
        self.pj_once_out_month = QSpinBox()
        self.pj_once_out_month.setRange(1, 6)
        self.pj_once_out = _money_edit(0)
        fields = [
            ("Saldo atual de caixa (R$)", self.pj_open, "Se não souber, deixe vazio: o saldo fica desconhecido"),
            ("Entradas recorrentes por mês (R$)", self.pj_in, "Vendas recebidas, recebimentos previstos..."),
            ("Saídas recorrentes por mês (R$)", self.pj_out, "Despesas fixas, custos pagos..."),
            ("Horizonte", self.pj_months, "De 1 a 6 meses"),
        ]
        for i, (title, widget, hint) in enumerate(fields):
            grid.addWidget(_field(title, widget, hint), 0, i)
        grid.addWidget(_field("Mês da entrada pontual", self.pj_once_in_month, "Opcional"), 1, 0)
        grid.addWidget(_field("Valor da entrada pontual (R$)", self.pj_once_in), 1, 1)
        grid.addWidget(_field("Mês da saída pontual", self.pj_once_out_month, "Opcional"), 1, 2)
        grid.addWidget(_field("Valor da saída pontual (R$)", self.pj_once_out), 1, 3)
        for c in range(4):
            grid.setColumnStretch(c, 1)
        lay.addLayout(grid)
        row = QHBoxLayout()
        calc = btn("Projetar caixa", "Primary")
        calc.clicked.connect(self._run_projection)
        row.addWidget(calc)
        row.addStretch(1)
        lay.addLayout(row)
        self.pj_error = label("", "Small")
        self.pj_error.setStyleSheet(f"color:{theme.RED};")
        lay.addWidget(self.pj_error)
        self.pj_results = QWidget()
        self.pj_results_layout = QVBoxLayout(self.pj_results)
        self.pj_results_layout.setContentsMargins(0, 4, 0, 0)
        self.pj_results_layout.setSpacing(6)
        lay.addWidget(self.pj_results)
        lay.addStretch(1)
        return panel

    def _run_projection(self):
        _clear_layout(self.pj_results_layout)
        self.pj_error.setText("")
        open_cents = None
        if self.pj_open.text().strip():
            open_cents, err = _get_money(self.pj_open, "o saldo atual")
            if err:
                self.pj_error.setText(err); return
        inflow, err = _get_money(self.pj_in, "as entradas recorrentes")
        if err:
            self.pj_error.setText(err); return
        outflow, err = _get_money(self.pj_out, "as saídas recorrentes")
        if err:
            self.pj_error.setText(err); return
        once_in, err = _get_money(self.pj_once_in, "a entrada pontual")
        if err:
            self.pj_error.setText(err); return
        once_out, err = _get_money(self.pj_once_out, "a saída pontual")
        if err:
            self.pj_error.setText(err); return
        events = []
        if once_in:
            events.append({"month_index": self.pj_once_in_month.value(), "description": "Entrada pontual",
                           "amount_cents": once_in, "direction": "in"})
        if once_out:
            events.append({"month_index": self.pj_once_out_month.value(), "description": "Saída pontual",
                           "amount_cents": once_out, "direction": "out"})
        res = cash_engine.project_cash(open_cents, self.pj_months.currentData(), inflow, outflow, events)
        # tabela simples
        table = QFrame()
        table.setObjectName("Block")
        grid = QGridLayout(table)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(5)
        headers = ["Mês", "Entradas previstas", "Saídas previstas", "Movimento líquido", "Saldo projetado"]
        for c, h in enumerate(headers):
            grid.addWidget(label(h.upper(), "SubTitle", wrap=False), 0, c)
        for r, row in enumerate(res["rows"], start=1):
            grid.addWidget(label(row["month"], "Body", wrap=False), r, 0)
            grid.addWidget(label(format_brl(row["inflows_cents"]), "Body", wrap=False), r, 1)
            grid.addWidget(label(format_brl(row["outflows_cents"]), "Body", wrap=False), r, 2)
            grid.addWidget(label(format_brl(row["net_cents"], show_sign=True), "Body", wrap=False), r, 3)
            if row["balance_cents"] is None:
                bal = label("desconhecido", "Small", wrap=False)
            else:
                bal = label(format_brl(row["balance_cents"]), "Body", wrap=False)
                if row["balance_cents"] < 0:
                    bal.setStyleSheet(f"color:{theme.RED}; font-weight:600;")
            grid.addWidget(bal, r, 4)
        self.pj_results_layout.addWidget(table)
        if not res["opening_known"]:
            self.pj_results_layout.addWidget(InfoNote(
                "Sem o saldo atual, o saldo mês a mês não é calculado — apenas o movimento líquido. "
                "Informe o saldo atual para ver quando o caixa pode ficar negativo.", "warn", "Saldo atual não informado"))
        elif res["first_negative_month"] is not None:
            first = res["rows"][res["first_negative_month"] - 1]
            self.pj_results_layout.addWidget(InfoNote(
                f"Nas condições simuladas, o dinheiro disponível poderá ser insuficiente em {first['month']}. "
                "Isto não é uma previsão de falência: depende das entradas e saídas que você informou. "
                "Revise contas a receber, contas a pagar e gastos adicionais.", "bad", "Atenção ao caixa"))
        else:
            self.pj_results_layout.addWidget(InfoNote(
                "Nas condições simuladas, o saldo projetado permanece positivo em todos os meses do horizonte.", "info", "Projeção"))
        self.pj_results_layout.addWidget(label(
            "Saldo futuro = saldo anterior + entradas previstas − saídas previstas. "
            "Recorrente = repete todo mês; pontual = só no mês indicado. Fluxo de caixa não é lucro.", "Small"))


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())
