"""Testes do motor de diagnóstico, resumo e recomendações/restrições."""
from __future__ import annotations

from datetime import date

from app.engines import recommendations as rec
from app.engines.recommendations import load_strategies


def _add(service, bid, entry_type, cents, d, status=None, desc="", cat="", **kw):
    res = service.add_entry(bid, {
        "entry_date": d, "amount_cents": cents, "entry_type": entry_type,
        "status": status, "description": desc, "category": cat, **kw,
    })
    assert res["ok"], res
    return res["id"]


def test_empresa_sem_problemas_relevantes(service, business):
    bid = business.id
    _add(service, bid, "saldo_inicial", 50000, "2026-11-01")
    _add(service, bid, "venda", 100000, "2026-11-10", "recebido", "Vendas")
    _add(service, bid, "custo_variavel", 40000, "2026-11-10", "pago", "Mercadorias", "Mercadorias")
    _add(service, bid, "despesa_fixa", 30000, "2026-11-05", "pago", "Aluguel", "Aluguel")
    a = service.analyze(bid, 2026, 11)
    assert [f["id"] for f in a["findings"]] == ["SEM_PROBLEMAS_RELEVANTES"]
    assert a["findings"][0]["orientation"] == "manter"
    assert a["confidence"]["level"] == "alta"
    recs = service.recommendations(bid, 2026, 11)["recommendations"]
    assert recs["maintain_only"] is True
    assert "não há necessidade de mudanças" in recs["conclusion"]
    assert recs["recommendations"] == []


def test_resultado_negativo(service, business):
    bid = business.id
    _add(service, bid, "venda", 100000, "2026-11-10", "recebido")
    _add(service, bid, "despesa_fixa", 150000, "2026-11-05", "pago")
    a = service.analyze(bid, 2026, 11)
    ids = [f["id"] for f in a["findings"]]
    assert "RESULTADO_NEGATIVO" in ids
    assert "GASTOS_FIXOS_ACIMA_MARGEM" in ids
    neg = next(f for f in a["findings"] if f["id"] == "RESULTADO_NEGATIVO")
    assert neg["orientation"] == "risco"
    assert "não significa automaticamente falta de dinheiro em caixa" in neg["explanation"].lower()
    recs = service.recommendations(bid, 2026, 11)["recommendations"]
    assert recs["recommendations"]
    assert recs["maintain_only"] is False


def test_dados_insuficientes(service, business):
    a = service.analyze(business.id, 2026, 11)
    assert [f["id"] for f in a["findings"]] == ["DADOS_INSUFICIENTES"]
    assert a["confidence"]["level"] == "sem_dados"
    assert "ainda não tem lançamentos" in a["summary"]["situacao_geral"][0]
    assert a["metrics"]["faturamento_cents"] is None


def test_gastos_crescentes_com_faturamento_crescendo(service, business):
    bid = business.id
    for etype, cents, d, cat in [
        ("venda", 100000, "2026-10-10", "Vendas"),
        ("custo_variavel", 30000, "2026-10-10", "Mercadorias"),
        ("despesa_fixa", 30000, "2026-10-05", "Aluguel"),
    ]:
        _add(service, bid, etype, cents, d, desc=cat, cat=cat)
    for etype, cents, d, cat in [
        ("venda", 120000, "2026-11-10", "Vendas"),
        ("custo_variavel", 70000, "2026-11-10", "Mercadorias"),
        ("despesa_fixa", 40000, "2026-11-05", "Aluguel"),
    ]:
        _add(service, bid, etype, cents, d, desc=cat, cat=cat)
    a = service.analyze(bid, 2026, 11)
    ids = [f["id"] for f in a["findings"]]
    assert "FATURAMENTO_CRESCE_RESULTADO_CAI" in ids
    assert "GASTO_CATEGORIA_CRESCEU" in ids
    cat_f = next(f for f in a["findings"] if f["id"] == "GASTO_CATEGORIA_CRESCEU")
    assert "Mercadorias" in cat_f["title"]
    assert "não prova que um causou o outro" in next(
        f for f in a["findings"] if f["id"] == "FATURAMENTO_CRESCE_RESULTADO_CAI")["limitations"]


def test_resultado_positivo_com_caixa_reduzido(service, business):
    bid = business.id
    _add(service, bid, "saldo_inicial", 10000, "2026-11-01")
    _add(service, bid, "venda", 100000, "2026-11-10", "a_receber", "Venda a prazo")
    _add(service, bid, "despesa_fixa", 30000, "2026-11-05", "pago", "Aluguel")
    a = service.analyze(bid, 2026, 11)
    ids = [f["id"] for f in a["findings"]]
    assert "RESULTADO_POSITIVO_CAIXA_REDUZIDO" in ids
    assert "CAIXA_NEGATIVO" in ids
    assert a["cash"]["closing_balance_cents"] == -20000
    assert a["metrics"]["resultado_cents"] == 70000


def test_meta_muito_superior_ao_historico(service, business):
    bid = business.id
    _add(service, bid, "venda", 400000, "2026-11-10", "recebido")
    res = service.create_goal(bid, {
        "goal_type": "aumentar_faturamento", "title": "Meta ousada",
        "target_value_cents": 1000000, "start_date": "2026-12-01", "end_date": "2026-12-31",
    })
    assert res["ok"]
    a = service.analyze(bid, 2026, 11, today=date(2026, 11, 27))
    goal_f = [f for f in a["findings"] if f["id"] == "META_ACIMA_HISTORICO"]
    assert goal_f
    assert "150,0%" in goal_f[0]["explanation"]


def test_gastos_pessoais_misturados(service, business):
    bid = business.id
    _add(service, bid, "venda", 100000, "2026-11-10", "recebido")
    _add(service, bid, "despesa_fixa", 20000, "2026-11-05", "pago", "Conta de luz da minha casa", "Casa")
    a = service.analyze(bid, 2026, 11)
    f = [x for x in a["findings"] if x["id"] == "GASTOS_PESSOAIS_MISTURADOS"]
    assert f and "falsos positivos" in f[0]["limitations"]


def test_revisoes_abertas_reduzem_confiabilidade(service, business):
    bid = business.id
    _add(service, bid, "venda", 100000, "2026-11-10", "recebido")
    _add(service, bid, "despesa_fixa", 50000, "2026-11-05", "pago")
    service.reviews.create(bid, "valor_divergente", "Divergência", impact_level="alto")
    a = service.analyze(bid, 2026, 11)
    assert a["confidence"]["level"] == "baixa"
    assert "REVISOES_ABERTAS" in [f["id"] for f in a["findings"]]


# ------------------------------------------------------------------ recomendações e restrições
def _finding(strategies, orientation="investigar", severity="alto"):
    return [{"id": "TESTE", "title": "Teste", "severity": severity, "orientation": orientation,
             "strategies": strategies}]


def test_restricao_bloqueia_estrategia_e_oferece_alternativa():
    res = rec.recommend(_finding(["combos_produtos", "fidelizacao"]), ["nao_aumentar_precos"])
    ids = [r["strategy"]["id"] for r in res["recommendations"]]
    assert "combos_produtos" not in ids
    assert "fidelizacao" in ids
    blocked_ids = [b["strategy"]["id"] for b in res["blocked"]]
    assert "combos_produtos" in blocked_ids
    assert any("preços" in b for b in res["blocked"][0]["blockers"])
    assert res["alternatives"]


def test_sem_estrategia_viavel_informa_honestamente():
    res = rec.recommend(_finding(["divulgacao_local"]), ["sem_dinheiro_investir"])
    assert res["recommendations"] == []
    assert res["no_viable"] is True
    assert "Não há estratégia" in res["conclusion"]


def test_estrategia_ja_tentada_nao_e_repetida():
    res = rec.recommend(_finding(["fidelizacao"]), [], tried_ids=["fidelizacao"])
    assert res["recommendations"] == []
    assert res["no_viable"] is True
    assert "Já tentei" in res["blocked"][0]["blockers"][0]


def test_orientacao_explicita_do_finding_e_mantida():
    res = rec.recommend(_finding(["registrar_gastos_diariamente"], orientation="dados_insuficientes", severity="atencao"), [])
    assert res["recommendations"][0]["orientation"] == "dados_insuficientes"
    assert res["recommendations"][0]["orientation_label"] == "Dados insuficientes"


def test_biblioteca_de_estrategias_completa_e_valida():
    strategies = load_strategies()
    assert len(strategies) == 27
    ids = [s["id"] for s in strategies]
    assert len(ids) == len(set(ids))
    required = ["id", "name", "category", "objective", "segments", "data_needed", "conditions",
                "possible_costs", "possible_benefits", "risks", "restrictions", "flags",
                "indicator", "test_guidance", "source", "limitations"]
    for s in strategies:
        for key in required:
            assert key in s and s[key] not in (None, ""), (s["id"], key)
    cats = {s["category"] for s in strategies}
    assert cats == {"organizacao_financeira", "reducao_gastos", "crescimento_comercial", "organizacao_operacional"}


def test_catalogo_filtra_por_categoria_e_busca():
    org = rec.filter_catalog([], category="organizacao_financeira")
    assert len(org) == 6
    assert all(s["category"] == "organizacao_financeira" for s in org)
    found = rec.filter_catalog([], search="fornecedor")
    assert any(s["id"] == "comparar_fornecedores" for s in found)
    blocked = rec.filter_catalog(["sem_espaco_estoque"])
    assert next(s for s in blocked if s["id"] == "diversificacao_controlada")["available"] is False
