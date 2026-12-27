"""Testes do fluxo de caixa, projeção e simulador de vendas."""
from __future__ import annotations

from decimal import Decimal

from app.engines import cashflow
from app.engines.finance import compute_metrics
from tests.conftest import make_entry


def test_fluxo_de_caixa_referencia():
    e = [
        make_entry("saldo_inicial", 100000, "2026-11-01", "realizado"),
        make_entry("venda", 350000, "2026-11-10", "recebido"),
        make_entry("despesa_fixa", 360000, "2026-11-20", "pago"),
    ]
    cf = cashflow.cash_flow(e, "2026-11-01", "2026-11-30")
    assert cf["opening_known"] is True
    assert cf["opening_balance_cents"] == 100000
    assert cf["inflows_cents"] == 350000
    assert cf["outflows_cents"] == 360000
    assert cf["closing_balance_cents"] == 90000


def test_venda_a_prazo_nao_aumenta_caixa_antes_do_recebimento():
    e = [make_entry("saldo_inicial", 0, "2026-11-01", "realizado"),
         make_entry("venda", 100000, "2026-11-10", "a_receber")]
    cf = cashflow.cash_flow(e, "2026-11-01", "2026-11-30")
    assert cf["inflows_cents"] == 0
    assert cf["closing_balance_cents"] == 0
    # e conta no faturamento
    assert compute_metrics(e, "2026-11-01", "2026-11-30")["faturamento_cents"] == 100000


def test_emprestimo_aumenta_caixa_sem_aumentar_faturamento():
    e = [make_entry("saldo_inicial", 0, "2026-11-01", "realizado"),
         make_entry("emprestimo", 500000, "2026-11-05", "realizado")]
    cf = cashflow.cash_flow(e, "2026-11-01", "2026-11-30")
    m = compute_metrics(e, "2026-11-01", "2026-11-30")
    assert cf["closing_balance_cents"] == 500000
    assert m["faturamento_cents"] == 0
    assert m["resultado_cents"] == 0


def test_retirada_reduz_caixa_sem_ser_despesa():
    e = [make_entry("saldo_inicial", 100000, "2026-11-01", "realizado"),
         make_entry("retirada", 40000, "2026-11-10", "realizado")]
    cf = cashflow.cash_flow(e, "2026-11-01", "2026-11-30")
    m = compute_metrics(e, "2026-11-01", "2026-11-30")
    assert cf["closing_balance_cents"] == 60000
    assert m["despesas_total_cents"] == 0
    assert m["resultado_cents"] == 0


def test_transferencia_interna_nao_duplica_receita():
    e = [make_entry("saldo_inicial", 0, "2026-11-01", "realizado"),
         make_entry("entrada_caixa", 50000, "2026-11-10", "realizado", description="Transferência entre contas"),
         make_entry("saida_caixa", 50000, "2026-11-10", "realizado", description="Transferência entre contas")]
    cf = cashflow.cash_flow(e, "2026-11-01", "2026-11-30")
    m = compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["receitas_total_cents"] == 0
    assert m["faturamento_cents"] == 0
    assert cf["closing_balance_cents"] == 0
    assert cf["inflows_cents"] == 50000 and cf["outflows_cents"] == 50000


def test_pagamento_futuro_nao_e_tratado_como_realizado():
    e = [make_entry("saldo_inicial", 100000, "2026-11-01", "realizado"),
         make_entry("despesa_fixa", 80000, "2026-11-25", "a_pagar", due_date="2026-12-10"),
         make_entry("conta_pagar", 30000, "2026-11-26", "a_pagar", due_date="2026-12-05")]
    cf = cashflow.cash_flow(e, "2026-11-01", "2026-11-30")
    assert cf["outflows_cents"] == 0
    assert cf["closing_balance_cents"] == 100000


def test_ausencia_de_saldo_inicial_nao_vira_zero():
    e = [make_entry("venda", 100000, "2026-11-10", "recebido"),
         make_entry("custo_variavel", 40000, "2026-11-10", "pago")]
    cf = cashflow.cash_flow(e, "2026-11-01", "2026-11-30")
    assert cf["opening_known"] is False
    assert cf["opening_balance_cents"] is None
    assert cf["closing_balance_cents"] is None
    assert cf["net_cents"] == 60000
    assert "Saldo inicial" in cf["limitation"]


def test_saldo_inicial_em_mes_anterior_acumula_movimentos():
    e = [make_entry("saldo_inicial", 100000, "2026-10-01", "realizado"),
         make_entry("venda", 50000, "2026-10-15", "recebido"),
         make_entry("venda", 30000, "2026-11-10", "recebido")]
    cf = cashflow.cash_flow(e, "2026-11-01", "2026-11-30")
    assert cf["opening_balance_cents"] == 150000
    assert cf["closing_balance_cents"] == 180000


def test_projecao_de_caixa():
    res = cashflow.project_cash(100000, 3, 50000, 80000)
    assert [r["balance_cents"] for r in res["rows"]] == [70000, 40000, 10000]
    assert res["first_negative_month"] is None


def test_projecao_primeiro_mes_negativo():
    res = cashflow.project_cash(100000, 4, 10000, 60000)
    assert [r["balance_cents"] for r in res["rows"]] == [50000, 0, -50000, -100000]
    assert res["first_negative_month"] == 3


def test_projecao_sem_saldo_inicial_mostra_so_movimento():
    res = cashflow.project_cash(None, 2, 10000, 15000)
    assert res["opening_known"] is False
    assert all(r["balance_cents"] is None for r in res["rows"])
    assert res["rows"][0]["net_cents"] == -5000


def test_projecao_com_evento_pontual():
    res = cashflow.project_cash(50000, 2, 10000, 10000,
                                [{"month_index": 2, "description": "Equipamento", "amount_cents": 30000, "direction": "out"}])
    assert res["rows"][0]["balance_cents"] == 50000
    assert res["rows"][1]["balance_cents"] == 20000
    assert res["rows"][1]["outflows_cents"] == 40000


def test_simulador_de_crescimento():
    res = cashflow.growth_simulator(26, Decimal("10"), 10000, 6000, 120000, 0)
    assert res["revenue_cents"] == 2600000
    assert res["variable_costs_cents"] == 1560000
    assert res["result_cents"] == 920000
    assert res["monthly_sales"] == 260.0


def test_vendas_adicionais_e_ticket_para_meta():
    res = cashflow.sales_needed_for_goal(500000, 400000, 10000, 40)
    assert res["additional_revenue_cents"] == 100000
    assert res["additional_sales"] == 10.0
    assert res["required_ticket_cents"] == 12500
    assert res["ticket_growth_pct"] == Decimal("25.00")
