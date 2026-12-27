"""Teste de ponta a ponta com o kit Barbearia Horizonte (quando presente localmente).

Todos os arquivos são importados por QThread reais (FunctionWorker), com conexão
SQLite própria do worker. O kit em Downloads nunca é alterado.
"""
from __future__ import annotations

import os
import time
from datetime import date
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.db import Database  # noqa: E402
from app.importers.mapping import DEFAULT_TYPE_TERMS  # noqa: E402
from app.services.app_service import AppService  # noqa: E402
from app.ui.workers import FunctionWorker  # noqa: E402

KIT = Path(os.environ.get(
    "JHBRIDGE_KIT",
    Path.home() / "Downloads" / "Kit_Teste_JH_Bridge_Barbearia_Horizonte",
))
pytestmark = pytest.mark.skipif(not (KIT / "01_Importar").is_dir(),
                                reason="Kit Barbearia Horizonte não encontrado localmente")

MAP = {
    "date": "Data", "amount": "Valor", "description": "Descrição", "category": "Categoria",
    "reference_id": "ID", "status": "Situação",
    "settled_date": "Data de recebimento ou pagamento", "type_column": "Tipo",
}
OPTIONS = {"entry_type": "venda", "type_terms": DEFAULT_TYPE_TERMS}


def run_worker(qapp, db_path, fn, *args, timeout=60):
    outcome = {"result": None, "error": None}
    worker = FunctionWorker(db_path, fn, *args, pass_progress=True)
    worker.finished_ok.connect(lambda r: outcome.__setitem__("result", r))
    worker.failed.connect(lambda m: outcome.__setitem__("error", m))
    worker.start()
    deadline = time.time() + timeout
    while worker.isRunning() and time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert worker.wait(5000), "worker não terminou no prazo"
    for _ in range(5):
        qapp.processEvents()
    return outcome


def table_task(service, business_id, path, mapping, options, sheet=None, progress=None):
    return service.import_service.import_table(business_id, str(path), mapping, options,
                                               sheet=sheet, progress_cb=progress)


def pdf_task(service, business_id, path, progress=None):
    return service.import_service.import_pdf(business_id, str(path), progress_cb=progress)


def test_kit_barbearia_horizonte_completo(qapp, tmp_path):
    db_path = tmp_path / "barbearia.db"
    db = Database(db_path)
    svc = AppService(db)
    b = svc.create_business({
        "name": "Barbearia Horizonte", "business_what": "Cortes e barba",
        "time_in_business": "14 meses", "main_goal": "Atingir R$ 7.500 em dezembro sem aumentar preços",
    })
    bid = b.id
    imp = KIT / "01_Importar"

    # saldo inicial explícito de outubro: R$ 0,00
    r0 = svc.add_entry(bid, {"entry_date": "01/10/2026", "amount_cents": 0, "entry_type": "saldo_inicial",
                             "description": "Saldo inicial de outubro", "status": "realizado"})
    assert r0["ok"], r0

    # outubro: vendas (CSV) + despesas (XLSX) passando pelo ImportDialog real e por workers reais
    from app.ui.dialogs import ImportDialog

    def dialog_mapping(path, sheet=None):
        preview = svc.import_service.preview(bid, str(path), sheet=sheet)
        dlg = ImportDialog(svc, bid, preview)
        idx = dlg.type_col_combo.findData("Tipo")
        assert idx >= 0
        dlg.type_col_combo.setCurrentIndex(idx)  # escolha da coluna de tipo na tela
        rd = dlg.result_data()
        assert rd["mapping"].get("type_column") == "Tipo"
        assert rd["options"].get("type_terms")
        dlg.deleteLater()
        return rd

    rd = dialog_mapping(imp / "vendas_10_2026.csv")
    assert rd["mapping"]["date"] == "Data" and rd["mapping"]["amount"] == "Valor"
    out = run_worker(qapp, db_path, table_task, bid, imp / "vendas_10_2026.csv", rd["mapping"], rd["options"])
    assert out["error"] is None, out["error"]
    assert out["result"]["status"] == "ok" and out["result"]["summary"]["inserted"] == 80

    rd = dialog_mapping(imp / "despesas_out_nov.xlsx", "Despesas")
    out = run_worker(qapp, db_path, table_task, bid, imp / "despesas_out_nov.xlsx", rd["mapping"],
                     rd["options"], "Despesas")
    assert out["error"] is None, out["error"]
    assert out["result"]["status"] == "ok" and out["result"]["summary"]["inserted"] == 14

    # novembro: vendas (CSV) + PDF de fechamento
    out = run_worker(qapp, db_path, table_task, bid, imp / "vendas_11_2026.csv", MAP, OPTIONS)
    assert out["error"] is None, out["error"]
    assert out["result"]["status"] == "ok" and out["result"]["summary"]["inserted"] == 100
    out = run_worker(qapp, db_path, pdf_task, bid, imp / "relatorio_fechamento_novembro.pdf")
    assert out["error"] is None, out["error"]
    assert out["result"]["status"] == "ok" and out["result"]["summary"]["has_text"] is True

    entries = svc.list_entries(bid)
    assert len(entries) == 195  # 1 saldo inicial + 80 + 14 + 100

    # ---------------------------------------------------------------- gabarito outubro
    oct_ = svc.analyze(bid, 2026, 10, today=date(2026, 12, 27))
    m10, c10 = oct_["metrics"], oct_["cash"]
    assert m10["faturamento_cents"] == 480000
    assert m10["vendas_quantidade"] == 80 and m10["ticket_medio_cents"] == 6000
    assert m10["custos_variaveis_cents"] == 120000
    assert m10["despesas_fixas_cents"] == 210000
    assert m10["resultado_cents"] == 150000
    assert float(m10["margem_contribuicao_pct"]) == 75.0
    assert float(m10["margem_resultado_pct"]) == 31.25
    assert m10["ponto_equilibrio_cents"] == 280000
    assert c10["opening_balance_cents"] == 0 and c10["closing_balance_cents"] == 150000
    assert c10["inflows_cents"] == 480000 and c10["outflows_cents"] == 330000
    assert sum(e.amount_cents for e in entries if e.entry_type == "venda"
               and e.status == "a_receber" and e.entry_date.startswith("2026-10")) == 0

    # ---------------------------------------------------------------- gabarito novembro
    nov = svc.analyze(bid, 2026, 11, today=date(2026, 12, 27))
    m11, c11 = nov["metrics"], nov["cash"]
    assert m11["faturamento_cents"] == 600000
    assert m11["vendas_quantidade"] == 100 and m11["ticket_medio_cents"] == 6000
    assert m11["custos_variaveis_cents"] == 150000
    assert m11["despesas_fixas_cents"] == 240000
    assert m11["resultado_cents"] == 210000
    assert float(m11["margem_contribuicao_pct"]) == 75.0
    assert float(m11["margem_resultado_pct"]) == 35.0
    assert m11["ponto_equilibrio_cents"] == 320000
    assert c11["opening_balance_cents"] == 150000 and c11["closing_balance_cents"] == 330000
    assert c11["inflows_cents"] == 570000 and c11["outflows_cents"] == 390000
    receivables = [e for e in entries if e.entry_type == "venda" and e.status == "a_receber"
                   and e.entry_date.startswith("2026-11")]
    assert len(receivables) == 5 and sum(e.amount_cents for e in receivables) == 30000
    assert nov["comparisons"]["faturamento_cents"]["pct"] == 25.0
    assert nov["comparisons"]["resultado_cents"]["pct"] == 40.0

    # ---------------------------------------------------------------- arquivo duplicado
    dup = KIT / "02_Testes_de_revisao" / "vendas_11_copia_identica.csv"
    out = run_worker(qapp, db_path, table_task, bid, dup, MAP, OPTIONS)
    assert out["error"] is None, out["error"]
    assert out["result"]["status"] == "duplicado" and out["result"]["inserted"] == 0
    assert len(svc.list_entries(bid)) == 195

    # ---------------------------------------------------------------- valor divergente
    div = KIT / "02_Testes_de_revisao" / "venda_com_valor_divergente.csv"
    out = run_worker(qapp, db_path, table_task, bid, div, MAP, OPTIONS)
    assert out["error"] is None, out["error"]
    res = out["result"]
    assert res["summary"]["inserted"] == 0 and res["summary"]["skipped_duplicates"] == 1
    assert len(svc.list_entries(bid)) == 195
    assert any(e.reference_id == "V11-001" and e.amount_cents == 8000 for e in svc.list_entries(bid))
    assert any(e.reference_id == "V11-001" and e.amount_cents == 9000 for e in svc.list_entries(bid)) is False
    cats = {r["category"] for r in svc.list_reviews(bid)}
    assert "registro_duplicado" in cats and "arquivo_duplicado" in cats and "documento_ausente" in cats

    # ---------------------------------------------------------------- meta de dezembro
    g = svc.create_goal(bid, {"goal_type": "aumentar_faturamento", "title": "Meta dezembro",
                              "target_value_cents": 750000, "start_date": "2026-12-01",
                              "end_date": "2026-12-31"})
    assert g["ok"], g
    dec_eval = svc.evaluate_goals(bid, today=date(2026, 12, 27))
    ev = dec_eval[0]["evaluation"]
    assert ev["has_progress"] is False  # ainda sem faturamento em dezembro: sem progresso real
    assert ev["current_cents"] is None
    assert ev["reference_cents"] == 600000
    assert float(ev["required_pct"]) == 25.0

    # ---------------------------------------------------------------- cenário campanha (+5/15/25%)
    sim = svc.simulate_scenarios(bid, {
        "revenue_cents": 600000, "variable_cost_pct": 25, "fixed_costs_cents": 240000,
        "new_monthly_cost_cents": 30000, "goal_revenue_cents": 750000,
        "growth_pessimistic_pct": 5, "growth_base_pct": 15, "growth_optimistic_pct": 25,
    })
    sc = sim["scenarios"]
    assert (sc["pessimista"]["revenue_cents"], sc["pessimista"]["result_cents"]) == (630000, 202500)
    assert (sc["base"]["revenue_cents"], sc["base"]["result_cents"]) == (690000, 247500)
    assert (sc["otimista"]["revenue_cents"], sc["otimista"]["result_cents"]) == (750000, 292500)
    assert sim["new_cost_coverage_revenue_cents"] == 40000
    assert sim["breakeven_after_new_cost_cents"] == 360000

    from app.engines.scenarios import evaluate_campaign
    camp = evaluate_campaign({"investment_cents": 30000, "margin_per_sale_cents": 4500,
                              "extra_sales": 0, "capacity_ok": True})
    assert camp["sales_to_cover_cost"] == 7

    # ---------------------------------------------------------------- estado final
    assert db.open_connection_count() == 1  # nenhuma conexão de worker ficou aberta
    assert os.path.exists(db_path)
    db.close()
