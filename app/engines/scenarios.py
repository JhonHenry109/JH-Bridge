"""Laboratório de cenários, simulador de crescimento e avaliação de estratégias."""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP

from app.core.money import format_brl, format_percent

D = Decimal


def _q(v: Decimal) -> int:
    return int(v.quantize(D("1"), rounding=ROUND_HALF_UP))


def _c(v: Decimal) -> int:
    # valores já em centavos: apenas arredonda
    return _q(v)


def simulate_scenarios(params: dict) -> dict:
    """Simula três cenários (pessimista, estimativa central, otimista).

    params (chaves):
      revenue_cents: faturamento de referência (obrigatório)
      variable_cost_pct: custos variáveis como % do faturamento (ex.: 60)
      fixed_costs_cents: despesas fixas atuais
      new_monthly_cost_cents: novo gasto recorrente (0 se não houver)
      investment_cents: investimento inicial (não é gasto mensal)
      growth_pessimistic_pct, growth_base_pct, growth_optimistic_pct
      goal_revenue_cents: meta de faturamento (opcional)
      current_result_cents: resultado atual (para comparação; se None, calcula com os parâmetros)
    """
    rev = int(params.get("revenue_cents") or 0)
    var_pct = Decimal(str(params.get("variable_cost_pct", 60)))
    fixed = int(params.get("fixed_costs_cents") or 0)
    new_cost = int(params.get("new_monthly_cost_cents") or 0)
    investment = int(params.get("investment_cents") or 0)
    goal = params.get("goal_revenue_cents")
    goal = int(goal) if goal else None

    cur_result = params.get("current_result_cents")
    if cur_result is None:
        cur_result = rev - _c(D(rev) * var_pct / D(100)) - fixed
    cur_result = int(cur_result)

    growths = {
        "pessimista": (Decimal(str(params.get("growth_pessimistic_pct", 10))), "Pessimista"),
        "base": (Decimal(str(params.get("growth_base_pct", 25))), "Estimativa central"),
        "otimista": (Decimal(str(params.get("growth_optimistic_pct", 40))), "Otimista"),
    }

    out_scenarios: dict[str, dict] = {}
    for key, (g, label) in growths.items():
        sim_rev = _c(D(rev) * (D(1) + g / D(100)))
        sim_var = _c(D(sim_rev) * var_pct / D(100))
        sim_fixed = fixed
        sim_new = new_cost
        total_cost = sim_var + sim_fixed + sim_new
        result = sim_rev - total_cost
        diff = result - cur_result
        progress = None
        if goal and goal > 0:
            progress = (D(sim_rev) * 100 / D(goal)).quantize(D("0.01"), rounding=ROUND_HALF_UP)
        margin_ratio = (D(1) - var_pct / D(100))
        breakeven = _c(D(sim_fixed + sim_new) / margin_ratio) if margin_ratio > 0 else None
        payback = None
        if investment > 0:
            if diff > 0:
                payback = (D(investment) / D(diff)).quantize(D("0.1"), rounding=ROUND_HALF_UP)
            else:
                payback = None
        risks = []
        if result < 0:
            risks.append("Com estas premissas, as vendas não cobrem os custos e despesas do mês.")
        if diff < 0:
            risks.append(f"O resultado ficaria {format_brl(abs(diff))} menor que a situação atual.")
        if sim_new > 0 and result >= 0 and result < sim_new:
            risks.append("O novo gasto mensal consome uma parte grande do resultado simulado.")
        if investment > 0 and payback is None:
            risks.append("O investimento inicial não se recupera dentro das premissas informadas.")
        if goal and goal > sim_rev:
            risks.append(f"Mesmo neste cenário, o faturamento ficaria abaixo da meta ({format_brl(goal)}).")
        if g < 0:
            risks.append("Crescimento negativo: queda nas vendas em relação ao valor de referência.")

        out_scenarios[key] = {
            "key": key, "label": label, "growth_pct": g,
            "revenue_cents": sim_rev,
            "variable_costs_cents": sim_var,
            "fixed_costs_cents": sim_fixed,
            "new_costs_cents": sim_new,
            "total_costs_cents": total_cost,
            "result_cents": result,
            "result_vs_current_cents": diff,
            "goal_progress_pct": progress,
            "breakeven_cents": breakeven,
            "investment_cents": investment,
            "payback_months": payback,
            "risks": risks,
        }

    margin_ratio = D(1) - var_pct / D(100)
    coverage = None
    if new_cost > 0 and margin_ratio > 0:
        coverage = _c(D(new_cost) / margin_ratio)
    breakeven_after = _c(D(fixed + new_cost) / margin_ratio) if margin_ratio > 0 else None

    assumptions = [
        f"Custos variáveis estimados em {format_percent(var_pct)} do faturamento.",
        "Os custos variáveis crescem na mesma proporção das vendas.",
        "As despesas fixas não mudam entre os cenários.",
        "O crescimento é aplicado sobre o faturamento de referência informado.",
        "A 'estimativa central' é apenas o cenário de referência; não é uma previsão.",
    ]
    if new_cost > 0:
        assumptions.append(f"Novo gasto mensal de {format_brl(new_cost)} incluído em todos os meses simulados.")
    if investment > 0:
        assumptions.append(f"Investimento inicial de {format_brl(investment)} tratado como saída única, não como gasto mensal.")
    if var_pct >= 100:
        assumptions.append("Custos variáveis iguais ou acima de 100% do faturamento: o ponto de equilíbrio não é calculável.")
    limitations = [
        "Cenários não são previsões estatísticas e não têm probabilidade de ocorrência.",
        "Os resultados dependem das premissas informadas. Mude as premissas e compare.",
    ]

    return {
        "params": {
            "revenue_cents": rev, "variable_cost_pct": str(var_pct), "fixed_costs_cents": fixed,
            "new_monthly_cost_cents": new_cost, "investment_cents": investment,
            "goal_revenue_cents": goal, "current_result_cents": cur_result,
        },
        "scenarios": out_scenarios,
        "order": ["pessimista", "base", "otimista"],
        "new_cost_coverage_revenue_cents": coverage,
        "breakeven_after_new_cost_cents": breakeven_after,
        "assumptions": assumptions,
        "limitations": limitations,
    }


def scenario_breakeven(sim: dict) -> dict:
    return {"breakeven_cents": sim.get("breakeven_cents")}


def evaluate_campaign(params: dict) -> dict:
    """Avaliação de campanha de divulgação / aquisição de clientes."""
    investment = int(params.get("investment_cents") or 0)
    duration = max(1, int(params.get("duration_months") or 1))
    margin_per_sale = int(params.get("margin_per_sale_cents") or 0)
    extra_sales = Decimal(str(params.get("extra_sales") or 0))
    extra_monthly_costs = int(params.get("extra_monthly_costs_cents") or 0)
    capacity_ok = params.get("capacity_ok")

    contribution = _c(D(str(extra_sales)) * D(margin_per_sale))
    total_cost = investment + extra_monthly_costs * duration
    incremental_result = contribution - total_cost
    sales_to_cover = None
    if margin_per_sale > 0:
        sales_to_cover = math.ceil(total_cost / margin_per_sale)
    monthly_contribution = contribution / D(duration)
    monthly_cost = D(extra_monthly_costs) + D(investment) / D(duration)
    monthly_result = monthly_contribution - monthly_cost
    payback = None
    if incremental_result > 0 and investment > 0:
        monthly_result_total = monthly_result
        if monthly_result_total > 0:
            payback = (D(investment) / monthly_result_total).quantize(D("0.1"), rounding=ROUND_HALF_UP)
    risks = []
    if margin_per_sale <= 0:
        risks.append("Informe a margem por venda para estimar o retorno.")
    if incremental_result < 0:
        risks.append("Com estas premissas, a campanha custa mais do que a margem gerada.")
    if capacity_ok is False:
        risks.append("A capacidade de atendimento pode não suportar as vendas adicionais.")
    if capacity_ok is None:
        risks.append("Capacidade de atendimento não informada: confirme se consegue atender às vendas adicionais.")
    if extra_sales == 0:
        risks.append("Nenhuma venda adicional hipotética foi informada.")
    return {
        "investment_cents": investment, "duration_months": duration,
        "margin_per_sale_cents": margin_per_sale, "extra_sales": float(extra_sales),
        "extra_monthly_costs_cents": extra_monthly_costs,
        "incremental_revenue_note": "A receita incremental depende do ticket médio; aqui mostramos a margem por venda.",
        "incremental_contribution_cents": contribution,
        "incremental_cost_cents": total_cost,
        "incremental_result_cents": incremental_result,
        "sales_to_cover_cost": sales_to_cover,
        "cash_impact_cents": -investment,
        "payback_months": payback,
        "risks": risks,
        "limitations": [
            "Não assume que toda pessoa alcançada se torna cliente; use apenas vendas adicionais que você considera plausíveis.",
            "Não há probabilidade de conversão calculada pelo sistema.",
        ],
    }


def evaluate_automation(params: dict) -> dict:
    """Avaliação de automação administrativa: tempo liberado x economia financeira real."""
    hours_before = Decimal(str(params.get("hours_before_month") or 0))
    hours_after = Decimal(str(params.get("hours_after_month") or 0))
    setup = int(params.get("setup_cost_cents") or 0)
    monthly = int(params.get("monthly_cost_cents") or 0)
    maintenance = int(params.get("maintenance_monthly_cents") or 0)
    months = max(1, int(params.get("horizon_months") or 12))
    hourly_value = int(params.get("hour_value_cents") or 0)

    hours_saved = (hours_before - hours_after) * D(months)
    cost_total = setup + (monthly + maintenance) * months
    time_value = _c(hours_saved * D(hourly_value))
    net_financial = time_value - cost_total if hourly_value > 0 else -cost_total
    payback = None
    monthly_saving = _c((hours_before - hours_after) * D(hourly_value)) - (monthly + maintenance)
    if monthly_saving > 0 and setup > 0:
        payback = (D(setup) / D(monthly_saving)).quantize(D("0.1"), rounding=ROUND_HALF_UP)
    worth = None
    if hours_before > hours_after:
        worth = (time_value > cost_total)
    return {
        "months": months,
        "hours_saved_total": float(hours_saved.quantize(D("0.01"))),
        "hours_saved_month": float((hours_before - hours_after).quantize(D("0.01"))),
        "setup_cost_cents": setup, "monthly_cost_cents": monthly,
        "maintenance_monthly_cents": maintenance,
        "total_cost_cents": cost_total,
        "time_value_cents": time_value,
        "financial_saving_cents": None if hourly_value == 0 else net_financial,
        "payback_months": payback,
        "worth_it": worth,
        "note": (
            "O valor do tempo liberado não é economia financeira de caixa, a menos que você informe "
            "quanto vale uma hora do seu tempo. Sem esse valor, o sistema compara apenas custos."
        ),
    }


def evaluate_price_change(params: dict) -> dict:
    """Teste de alteração de preços com mudança de demanda (a quantidade não fica constante)."""
    current_ticket = int(params.get("current_ticket_cents") or 0)
    new_ticket = int(params.get("new_ticket_cents") or 0)
    current_sales = Decimal(str(params.get("current_sales") or 0))
    new_sales = Decimal(str(params.get("new_sales") or 0))
    unit_cost = int(params.get("unit_variable_cost_cents") or 0)

    def _res(ticket, qty):
        rev = _c(qty * D(ticket))
        var = _c(qty * D(unit_cost))
        return rev, var, rev - var

    cur_rev, cur_var, cur_res = _res(current_ticket, current_sales)
    new_rev, new_var, new_res = _res(new_ticket, new_sales)
    return {
        "current": {"ticket_cents": current_ticket, "sales": float(current_sales), "revenue_cents": cur_rev,
                    "contribution_cents": cur_res},
        "simulated": {"ticket_cents": new_ticket, "sales": float(new_sales), "revenue_cents": new_rev,
                      "contribution_cents": new_res},
        "revenue_diff_cents": new_rev - cur_rev,
        "contribution_diff_cents": new_res - cur_res,
        "note": "A quantidade simulada de vendas foi informada por você. O sistema não assume que aumentar preços mantém as vendas.",
    }
