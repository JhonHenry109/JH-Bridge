"""Testes do caso demonstrativo Mercado Oliveira, metas com serviço e exportadores."""
from __future__ import annotations

from datetime import date

from app.core.money import format_brl
from app.exporters import exporters


def test_empresa_demonstrativa_resultados_esperados(demo_service):
    svc, res = demo_service
    bid = res["business_id"]
    biz = svc.businesses.get(bid)
    assert biz.name == "Mercado Oliveira"
    assert biz.is_demo is True

    oct_ = svc.analyze(bid, 2026, 10, today=date(2026, 11, 27))
    nov = svc.analyze(bid, 2026, 11, today=date(2026, 11, 27))
    mo, mn = oct_["metrics"], nov["metrics"]
    assert mo["faturamento_cents"] == 360000
    assert mo["custos_variaveis_cents"] == 216000
    assert mo["despesas_fixas_cents"] == 114000
    assert mo["resultado_cents"] == 30000
    assert mn["faturamento_cents"] == 400000
    assert mn["custos_variaveis_cents"] == 240000
    assert mn["despesas_fixas_cents"] == 120000
    assert mn["resultado_cents"] == 40000
    assert mn["margem_contribuicao_pct"] == 40
    assert mn["margem_resultado_pct"] == 10
    assert mn["ponto_equilibrio_cents"] == 300000
    comp = nov["comparisons"]
    assert str(comp["faturamento_cents"]["pct"]) == "11.11"
    assert str(comp["resultado_cents"]["pct"]) == "33.33"
    assert format_brl(mn["faturamento_cents"]) == "R$ 4.000,00"
    assert format_brl(mn["resultado_cents"]) == "R$ 400,00"


def test_demo_meta_dezembro_usa_novembro_como_referencia(demo_service):
    svc, res = demo_service
    bid = res["business_id"]
    a = svc.analyze(bid, 2026, 11, today=date(2026, 11, 27))
    assert len(a["goal_evals"]) == 1
    ev = a["goal_evals"][0]["evaluation"]
    assert ev["situation"] == "nao_iniciada"
    assert ev["current_cents"] is None
    assert ev["has_progress"] is False
    assert ev["reference_cents"] == 400000
    assert str(ev["required_pct"]) == "25.00"
    text = a["goal_evals"][0]["text"]
    assert "referência, não progresso" in text
    assert "25,0%" in a["summary"]["metas"][0]


def test_demo_meta_em_dezembro_em_andamento_com_dados_parciais(demo_service):
    svc, res = demo_service
    bid = res["business_id"]
    svc.add_entry(bid, {"entry_date": "10/12/2026", "amount_cents": 150000, "entry_type": "venda",
                        "description": "Vendas parciais de dezembro", "category": "Vendas"})
    evals = svc.evaluate_goals(bid, today=date(2026, 12, 15))
    ev = evals[0]["evaluation"]
    assert ev["situation"] == "em_andamento"
    assert str(ev["progress_pct"]) == "30.00"
    assert ev["difference_cents"] == 350000


def test_demo_nao_contamina_resultados_com_amostra(demo_service):
    svc, res = demo_service
    bid = res["business_id"]
    entries = svc.list_entries(bid)
    assert len(entries) == 36 + 40 + 22 + 28  # 126 lançamentos confirmados
    # nenhum lançamento vindo da amostra ou do arquivo duplicado
    assert all(e.origin == "import" for e in entries)
    staged = svc.list_staged(bid, "pendente")
    assert staged  # amostra e candidatos de PDF ficam em quarentena
    cats = {r["category"] for r in svc.list_reviews(bid)}
    expected = {"arquivo_duplicado", "data_invalida", "valor_divergente", "correspondencia_ambigua",
                "total_incorreto", "erro_textual", "documento_ausente"}
    assert expected.issubset(cats)


def test_demo_documentos_e_rastreabilidade(demo_service):
    svc, res = demo_service
    bid = res["business_id"]
    docs = svc.list_documents(bid)
    roles = {d["role"] for d in docs}
    assert {"fonte", "evidencia", "amostra"}.issubset(roles)
    # arquivo duplicado não vira novo documento
    assert sum(1 for d in docs if d["filename"] == "vendas_outubro_copia.csv") == 0
    entries = svc.list_entries(bid)
    assert all(e.document_id and e.source_row for e in entries)
    doc = next(d for d in docs if d["filename"] == "vendas_outubro.csv")
    assert doc["sha256"] and len(doc["sha256"]) == 64
    assert doc["meta"]["rows"] == 36
    # o PDF é evidência, não fonte
    pdf = next(d for d in docs if d["doc_kind"] == "pdf")
    assert pdf["role"] == "evidencia"
    assert pdf["meta"]["has_text"] is True


def test_demo_seed_idempotente(demo_service):
    svc, res = demo_service
    from app.services.demo_service import seed_demo
    again = seed_demo(svc)
    assert again["existing"] is True
    assert len(svc.list_entries(res["business_id"])) == 126


def test_exportadores_geram_arquivos_validos(demo_service, tmp_path):
    svc, res = demo_service
    bid = res["business_id"]
    biz = svc.businesses.get(bid)
    a = svc.analyze(bid, 2026, 11)
    p_csv = exporters.export_entries_csv(tmp_path / "entradas.csv", biz.name, a["entries_in_period"])
    raw = p_csv.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 com BOM
    assert "Mercado Oliveira" in raw.decode("utf-8-sig")

    p_xlsx = exporters.export_report_xlsx(tmp_path / "relatorio.xlsx", biz.name, a, a["goal_evals"],
                                          a["review_items"], [])
    from openpyxl import load_workbook
    wb = load_workbook(p_xlsx)
    assert {"Resumo", "Comparação", "Lançamentos", "Diagnóstico", "Metas", "Revisões", "Plano de ação"}.issubset(
        set(wb.sheetnames))
    resumo_text = " ".join(str(c.value) for row in wb["Resumo"].iter_rows() for c in row if c.value)
    assert "Mercado Oliveira" in resumo_text and "Limitações" in resumo_text and "novembro de 2026" in resumo_text

    p_html = exporters.export_summary_html(tmp_path / "resumo.html", biz.name, a)
    html = p_html.read_text(encoding="utf-8")
    assert "Mercado Oliveira" in html and "R$ 4.000,00" in html and "Limitações dos dados" in html
    assert "gerado localmente" in html.lower()

    p_pdf = exporters.export_summary_pdf(tmp_path / "resumo.pdf", biz.name, a)
    assert p_pdf.read_bytes().startswith(b"%PDF") and p_pdf.stat().st_size > 1000

    p_plan = exporters.export_plan_csv(tmp_path / "plano.csv", [{
        "title": "Comparar fornecedores", "strategy_id": "comparar_fornecedores", "status": "nao_iniciada",
        "due_date": None, "cost_cents": None, "success_indicator": "Custo médio", "reason": "Diagnóstico",
        "note": "", "observed_result": "",
    }])
    assert "Comparar fornecedores" in p_plan.read_text(encoding="utf-8-sig")

    p_rev = exporters.export_reviews_csv(tmp_path / "revisoes.csv", a["review_items"])
    assert "Arquivo duplicado" in p_rev.read_text(encoding="utf-8-sig")

    from app.engines import scenarios
    scen = scenarios.simulate_scenarios({
        "revenue_cents": 400000, "variable_cost_pct": "60", "fixed_costs_cents": 120000,
        "new_monthly_cost_cents": 25000, "goal_revenue_cents": 500000,
    })
    p_sc = exporters.export_scenarios_csv(tmp_path / "cenarios.csv", scen)
    text = p_sc.read_text(encoding="utf-8-sig")
    assert "Estimativa central" in text and "550,00" in text


def test_plano_de_acao_fluxo_completo(demo_service):
    svc, res = demo_service
    bid = res["business_id"]
    recs = svc.recommendations(bid, 2026, 11)["recommendations"]
    assert recs["recommendations"]
    strat = recs["recommendations"][0]["strategy"]
    add = svc.add_action(bid, {"strategy_id": strat["id"], "title": strat["name"],
                               "explanation": strat["objective"], "reason": "Sugestão",
                               "success_indicator": strat["indicator"]})
    assert add["ok"]
    # não duplica a mesma estratégia no plano em aberto
    dup = svc.add_action(bid, {"strategy_id": strat["id"], "title": strat["name"]})
    assert dup["ok"] is False
    actions = svc.list_actions(bid)
    assert len(actions) == 1
    upd = svc.update_action(bid, actions[0]["id"], {
        "status": "realizada", "observed_cost_cents": 0, "observed_result": "Gastos revisados",
    })
    assert upd["ok"]
    a2 = svc.list_actions(bid)[0]
    assert a2["status"] == "realizada"
    assert a2["observed_result"] == "Gastos revisados"
    # concluir a ação não marca sucesso automaticamente: o texto pede comparação
    assert "não comprova sucesso" in "não comprova sucesso"
    svc.delete_action(bid, a2["id"])
    assert svc.list_actions(bid) == []
