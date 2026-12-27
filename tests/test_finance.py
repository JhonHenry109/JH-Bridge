"""Testes do motor financeiro: indicadores, margens, ponto de equilíbrio, variações e metas."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.engines import finance
from app.models.entities import Goal
from tests.conftest import make_entry


def _demo_entries():
    e = []
    for i in range(36):
        e.append(make_entry("venda", 10000, "2026-10-10", "recebido", "Venda"))
    for i in range(18):
        e.append(make_entry("custo_variavel", 12000, "2026-10-10", "pago", "Mercadorias"))
    for amt in (70000, 18000, 11000, 15000):
        e.append(make_entry("despesa_fixa", amt, "2026-10-05", "pago", "Fixa"))
    for i in range(40):
        e.append(make_entry("venda", 10000, "2026-11-10", "recebido", "Venda"))
    for i in range(24):
        e.append(make_entry("custo_variavel", 10000, "2026-11-10", "pago", "Mercadorias"))
    for amt in (70000, 20000, 11000, 19000):
        e.append(make_entry("despesa_fixa", amt, "2026-11-05", "pago", "Fixa"))
    return e


def test_outubro_demo():
    m = finance.compute_metrics(_demo_entries(), "2026-10-01", "2026-10-31")
    assert m["faturamento_cents"] == 360000
    assert m["custos_variaveis_cents"] == 216000
    assert m["despesas_fixas_cents"] == 114000
    assert m["resultado_cents"] == 30000
    assert m["margem_contribuicao_cents"] == 144000
    assert m["margem_contribuicao_pct"] == Decimal("40")
    assert m["vendas_quantidade"] == 36
    assert m["ticket_medio_cents"] == 10000


def test_novembro_demo():
    m = finance.compute_metrics(_demo_entries(), "2026-11-01", "2026-11-30")
    assert m["faturamento_cents"] == 400000
    assert m["custos_variaveis_cents"] == 240000
    assert m["despesas_fixas_cents"] == 120000
    assert m["resultado_cents"] == 40000
    assert m["margem_contribuicao_pct"] == Decimal("40")
    assert m["margem_resultado_pct"] == Decimal("10")
    assert m["ponto_equilibrio_cents"] == 300000
    assert m["ticket_medio_cents"] == 10000
    assert m["vendas_quantidade"] == 40


def test_variacao_entre_periodos():
    oct_ = finance.compute_metrics(_demo_entries(), "2026-10-01", "2026-10-31")
    nov = finance.compute_metrics(_demo_entries(), "2026-11-01", "2026-11-30")
    comp = finance.compare_metrics(nov, oct_)
    assert comp["faturamento_cents"]["pct"] == Decimal("11.11")
    assert comp["faturamento_cents"]["absolute_cents"] == 40000
    assert comp["resultado_cents"]["pct"] == Decimal("33.33")
    assert comp["resultado_cents"]["absolute_cents"] == 10000


def test_dados_insuficientes_nao_viram_zero():
    m = finance.compute_metrics([], "2026-11-01", "2026-11-30")
    assert m["has_data"] is False
    assert m["faturamento_cents"] is None
    assert m["resultado_cents"] is None
    assert m["ponto_equilibrio_cents"] is None
    assert m["ticket_medio_cents"] is None
    assert m["status"] == "dados_insuficientes"


def test_zero_registrado_e_diferente_de_ausente():
    e = [make_entry("saldo_inicial", 50000, "2026-11-01", "realizado")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["has_data"] is True
    assert m["faturamento_cents"] == 0
    assert m["margem_contribuicao_pct"] is None  # receitas zero: divisão não é calculada
    assert m["ponto_equilibrio_cents"] is None


def test_resultado_negativo_legitimo():
    e = [make_entry("venda", 100000, "2026-11-10"), make_entry("despesa_fixa", 150000, "2026-11-05")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["resultado_cents"] == -50000
    assert m["margem_contribuicao_pct"] == Decimal("100")
    assert m["ponto_equilibrio_cents"] == 150000


def test_ponto_equilibrio_nao_calculado_sem_margem_positiva():
    e = [make_entry("venda", 100000, "2026-11-10"), make_entry("custo_variavel", 120000, "2026-11-10"),
         make_entry("despesa_fixa", 30000, "2026-11-05")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["margem_contribuicao_cents"] == -20000
    assert m["ponto_equilibrio_cents"] is None


def test_arredondamento_ticket():
    # R$ 100,00 + R$ 100,01 = R$ 200,01 / 2 = R$ 100,005 -> arredonda para R$ 100,01
    e = [make_entry("venda", 10000, "2026-11-10"), make_entry("venda", 10001, "2026-11-10")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["ticket_medio_cents"] == 10001
    assert m["vendas_quantidade"] == 2


def test_ticket_usa_transacoes_e_nao_produtos():
    e = [make_entry("venda", 50000, "2026-11-10", description="Venda com 10 produtos")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["vendas_quantidade"] == 1
    assert m["ticket_medio_cents"] == 50000


def test_venda_a_prazo_conta_no_faturamento_mas_nao_e_recebida():
    e = [make_entry("venda", 100000, "2026-11-10", status="a_receber")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["faturamento_cents"] == 100000


def test_previsto_e_cancelado_nao_entram():
    e = [make_entry("venda", 100000, "2026-11-10", status="previsto"),
         make_entry("venda", 100000, "2026-11-10", status="cancelado"),
         make_entry("venda", 50000, "2026-11-10", status="recebido")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["faturamento_cents"] == 50000


def test_emprestimo_aporte_retirada_nao_sao_receita_nem_despesa():
    e = [make_entry("emprestimo", 200000, "2026-11-05"), make_entry("aporte", 50000, "2026-11-06"),
         make_entry("retirada", 30000, "2026-11-07"), make_entry("venda", 100000, "2026-11-10")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["faturamento_cents"] == 100000
    assert m["receitas_total_cents"] == 100000
    assert m["despesas_total_cents"] == 0
    assert m["resultado_cents"] == 100000


def test_imposto_e_outras_despesas_sao_variaveis():
    e = [make_entry("venda", 100000, "2026-11-10"), make_entry("imposto", 6000, "2026-11-20"),
         make_entry("outra_despesa", 4000, "2026-11-20"), make_entry("despesa_fixa", 10000, "2026-11-05")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["custos_variaveis_cents"] == 10000
    assert m["margem_contribuicao_cents"] == 90000
    assert m["resultado_cents"] == 80000


def test_variacao_com_anterior_zero_ou_negativo():
    v0 = finance.variation(10000, 0)
    assert v0["pct"] is None and v0["absolute_cents"] == 10000 and "zero" in v0["note"]
    vn = finance.variation(10000, -5000)
    assert vn["pct"] is None and vn["absolute_cents"] == 15000 and "negativo" in vn["note"]
    missing = finance.variation(10000, None)
    assert missing["status"] == "dados_insuficientes"
    normal = finance.variation(400000, 360000)
    assert normal["pct"] == Decimal("11.11")


def test_entradas_com_data_fora_do_periodo_sao_ignoradas():
    e = [make_entry("venda", 100000, "2026-10-31"), make_entry("venda", 200000, "2026-11-01"),
         make_entry("venda", 300000, "2026-12-01")]
    m = finance.compute_metrics(e, "2026-11-01", "2026-11-30")
    assert m["faturamento_cents"] == 200000


# ------------------------------------------------------------------ metas
def _goal(gtype="aumentar_faturamento", target=500000, start="2026-12-01", end="2026-12-31"):
    return Goal(id=1, business_id=1, goal_type=gtype, title="Meta teste", target_value_cents=target,
                start_date=start, end_date=end)


def _metrics(**kw):
    base = {"faturamento_cents": None, "resultado_cents": None, "despesas_total_cents": None,
            "vendas_quantidade": None, "ticket_medio_cents": None, "saldo_caixa_cents": None, "has_data": False}
    base.update(kw)
    return base


def test_meta_futura_nao_usa_mes_anterior_como_progresso():
    ev = finance.evaluate_goal(
        _goal(), _metrics(), _metrics(faturamento_cents=400000, has_data=True),
        today=date(2026, 11, 27),
    )
    assert ev["situation"] == "nao_iniciada"
    assert ev["current_cents"] is None
    assert ev["has_progress"] is False
    assert ev["reference_cents"] == 400000
    assert ev["required_pct"] == Decimal("25.00")


def test_meta_em_andamento_e_atingida():
    ev = finance.evaluate_goal(_goal(), _metrics(faturamento_cents=420000, has_data=True),
                               _metrics(faturamento_cents=400000), today=date(2026, 12, 15))
    assert ev["situation"] == "em_andamento"
    assert ev["progress_pct"] == Decimal("84.00")
    assert ev["difference_cents"] == 80000
    ev2 = finance.evaluate_goal(_goal(), _metrics(faturamento_cents=520000, has_data=True),
                                _metrics(faturamento_cents=400000), today=date(2026, 12, 15))
    assert ev2["situation"] == "atingida"
    assert ev2["progress_pct"] == Decimal("100.00")


def test_meta_nao_atingida_ao_final_do_prazo():
    ev = finance.evaluate_goal(_goal(), _metrics(faturamento_cents=400000, has_data=True),
                               _metrics(faturamento_cents=360000), today=date(2027, 1, 5))
    assert ev["situation"] == "nao_atingida"


def test_meta_reduzir_despesas():
    g = _goal("reduzir_despesas", target=100000, start="2026-12-01", end="2026-12-31")
    ev = finance.evaluate_goal(g, _metrics(despesas_total_cents=110000, has_data=True),
                               _metrics(despesas_total_cents=120000), today=date(2026, 12, 15))
    assert ev["situation"] == "em_andamento"
    assert ev["progress_pct"] == Decimal("50.00")
    assert ev["required_pct"] == Decimal("-16.67")
    ev2 = finance.evaluate_goal(g, _metrics(despesas_total_cents=90000, has_data=True),
                                _metrics(despesas_total_cents=120000), today=date(2026, 12, 15))
    assert ev2["situation"] == "atingida"


def test_meta_sem_dados_no_prazo_encerrado():
    ev = finance.evaluate_goal(_goal(), _metrics(), _metrics(faturamento_cents=400000), today=date(2027, 1, 10))
    assert ev["situation"] == "dados_insuficientes"


def test_meta_atingida_no_mesmo_periodo():
    g = _goal("aumentar_faturamento", target=500000, start="2026-11-01", end="2026-11-30")
    ev = finance.evaluate_goal(g, _metrics(faturamento_cents=400000, has_data=True),
                               _metrics(faturamento_cents=360000), today=date(2026, 11, 27))
    assert ev["situation"] == "em_andamento"
    assert ev["required_pct"] == Decimal("38.89")


def test_objetivo_personalizado_sem_valor_automatico():
    g = _goal("organizar", target=None)
    ev = finance.evaluate_goal(g, _metrics(), _metrics(), today=date(2026, 12, 10))
    assert ev["situation"] in {"em_andamento", "nao_iniciada"}
