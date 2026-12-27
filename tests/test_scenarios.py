"""Testes de referência dos cenários (seção 44 da missão)."""
from __future__ import annotations

from decimal import Decimal

from app.engines import scenarios


def _params(**kw):
    p = {
        "revenue_cents": 400000, "variable_cost_pct": "60", "fixed_costs_cents": 120000,
        "new_monthly_cost_cents": 25000, "investment_cents": 0, "goal_revenue_cents": 500000,
        "growth_pessimistic_pct": "10", "growth_base_pct": "25", "growth_optimistic_pct": "40",
    }
    p.update(kw)
    return p


def test_tres_cenarios_referencia():
    res = scenarios.simulate_scenarios(_params())
    p = res["scenarios"]["pessimista"]
    assert p["revenue_cents"] == 440000
    assert p["total_costs_cents"] == 409000
    assert p["result_cents"] == 31000
    assert p["breakeven_cents"] == 362500
    assert p["goal_progress_pct"] == Decimal("88.00")

    b = res["scenarios"]["base"]
    assert b["label"] == "Estimativa central"
    assert b["revenue_cents"] == 500000
    assert b["total_costs_cents"] == 445000
    assert b["result_cents"] == 55000
    assert b["goal_progress_pct"] == Decimal("100.00")

    o = res["scenarios"]["otimista"]
    assert o["revenue_cents"] == 560000
    assert o["total_costs_cents"] == 481000
    assert o["result_cents"] == 79000
    assert o["goal_progress_pct"] == Decimal("112.00")


def test_faturamento_para_cobrir_novo_gasto_e_novo_ponto_de_equilibrio():
    res = scenarios.simulate_scenarios(_params())
    assert res["new_cost_coverage_revenue_cents"] == 62500  # R$ 625,00
    assert res["breakeven_after_new_cost_cents"] == 362500  # R$ 3.625,00


def test_diferenca_em_relacao_a_situacao_atual():
    res = scenarios.simulate_scenarios(_params())
    assert res["params"]["current_result_cents"] == 40000  # R$ 400,00
    assert res["scenarios"]["pessimista"]["result_vs_current_cents"] == -9000
    assert res["scenarios"]["base"]["result_vs_current_cents"] == 15000
    assert res["scenarios"]["otimista"]["result_vs_current_cents"] == 39000


def test_investimento_inicial_nao_e_gasto_mensal():
    res = scenarios.simulate_scenarios(_params(investment_cents=50000))
    b = res["scenarios"]["base"]
    assert b["new_costs_cents"] == 25000
    assert b["total_costs_cents"] == 445000  # investimento não entra nos custos do mês
    assert b["result_cents"] == 55000
    assert b["payback_months"] == Decimal("3.3")  # 500 / 150 = 3,33 -> 3,3


def test_premissas_e_limitacoes_sempre_presentes():
    res = scenarios.simulate_scenarios(_params())
    assert res["assumptions"] and res["limitations"]
    for key in res["order"]:
        s = res["scenarios"][key]
        assert "risks" in s
        assert "probabilidade" not in s  # sem probabilidade inventada


def test_cenario_negativo_gera_risco():
    res = scenarios.simulate_scenarios(_params(growth_pessimistic_pct="-60"))
    p = res["scenarios"]["pessimista"]
    assert p["result_cents"] < 0
    assert any("não cobrem" in r for r in p["risks"])


def test_margem_invalida_custos_acima_de_100():
    res = scenarios.simulate_scenarios(_params(variable_cost_pct="110"))
    assert res["breakeven_after_new_cost_cents"] is None
    assert res["new_cost_coverage_revenue_cents"] is None


def test_campanha_de_divulgacao():
    res = scenarios.evaluate_campaign({
        "investment_cents": 30000, "duration_months": 1, "margin_per_sale_cents": 4000,
        "extra_sales": "10", "extra_monthly_costs_cents": 0, "capacity_ok": True,
    })
    assert res["incremental_contribution_cents"] == 40000
    assert res["incremental_cost_cents"] == 30000
    assert res["incremental_result_cents"] == 10000
    assert res["sales_to_cover_cost"] == 8  # 300 / 40 = 7,5 -> 8 vendas
    assert res["cash_impact_cents"] == -30000
    assert res["payback_months"] == Decimal("3.0")


def test_campanha_sem_capacidade_gera_risco():
    res = scenarios.evaluate_campaign({
        "investment_cents": 50000, "duration_months": 1, "margin_per_sale_cents": 4000,
        "extra_sales": "5", "extra_monthly_costs_cents": 0, "capacity_ok": False,
    })
    assert res["incremental_result_cents"] == -30000
    assert any("capacidade" in r.lower() for r in res["risks"])


def test_automacao_pode_nao_compensar():
    res = scenarios.evaluate_automation({
        "hours_before_month": "20", "hours_after_month": "6", "setup_cost_cents": 20000,
        "monthly_cost_cents": 5000, "maintenance_monthly_cents": 0, "horizon_months": 12,
        "hour_value_cents": 0,
    })
    assert res["hours_saved_total"] == 168.0
    assert res["total_cost_cents"] == 80000
    assert res["financial_saving_cents"] is None
    assert res["worth_it"] is False
    assert "não é economia financeira" in res["note"]


def test_automacao_compensa_com_valor_da_hora():
    res = scenarios.evaluate_automation({
        "hours_before_month": "20", "hours_after_month": "6", "setup_cost_cents": 20000,
        "monthly_cost_cents": 5000, "maintenance_monthly_cents": 0, "horizon_months": 12,
        "hour_value_cents": 2000,
    })
    assert res["time_value_cents"] == 336000
    assert res["financial_saving_cents"] == 256000
    assert res["worth_it"] is True
    assert res["payback_months"] == Decimal("0.9")  # 200 / (14*20 - 50) = 0,87 -> 0,9


def test_mudanca_de_preco_com_demanda_menor():
    res = scenarios.evaluate_price_change({
        "current_ticket_cents": 10000, "new_ticket_cents": 11000,
        "current_sales": "40", "new_sales": "36", "unit_variable_cost_cents": 6000,
    })
    assert res["current"]["revenue_cents"] == 400000
    assert res["simulated"]["revenue_cents"] == 396000
    assert res["current"]["contribution_cents"] == 160000
    assert res["simulated"]["contribution_cents"] == 180000
    assert res["contribution_diff_cents"] == 20000
