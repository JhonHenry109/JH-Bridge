"""Verificação real da Correção 001 com a aplicação e o kit Barbearia Horizonte.

Executa a janela real do JH Bridge (MainWindow) em um diretório de dados
temporário (JHBRIDGE_DATA_DIR), sem tocar nos dados do usuário, importa o kit
pelos workers reais da tela Documentos e grava as evidências em JSON.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

KIT = Path(os.environ.get(
    "JHBRIDGE_KIT", Path.home() / "Downloads" / "Kit_Teste_JH_Bridge_Barbearia_Horizonte"))
OUT = ROOT / "REVISAO_CHATGPT" / "CORRECAO_001_THREAD_SQLITE" / "evidencias" / "importacao_real.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="jhbridge_c001_"))
    data_dir = tmp / "data"
    os.environ["JHBRIDGE_DATA_DIR"] = str(data_dir)
    os.environ.pop("QT_QPA_PLATFORM", None)  # janela real do Windows

    from app.main import build_application
    from app.core.db import Database
    from app.services.app_service import AppService
    from app.ui.main_window import MainWindow
    from app.ui.dialogs import ImportDialog

    app = build_application(["jhbridge"])
    db = Database()
    svc = AppService(db)
    win = MainWindow(svc)
    win.show()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)

    ev: dict = {"data_dir": str(data_dir), "database": str(db.path), "kit": str(KIT)}
    results: dict = {}

    # 1) cadastro da empresa pela tela de primeiro acesso
    assert win.business is None
    win.onboarding.name_edit.setText("Barbearia Horizonte")
    win.onboarding.what_edit.setText("Cortes e barba")
    win.onboarding.mode_combo.setCurrentIndex(1)  # começar do zero
    win.onboarding._create()
    for _ in range(10):
        app.processEvents()
    assert win.business is not None and win.business.name == "Barbearia Horizonte"
    bid = win.business.id
    results["cadastro_empresa"] = {"ok": True, "business_id": bid}

    # saldo inicial explícito de outubro: R$ 0,00
    r0 = svc.add_entry(bid, {"entry_date": "01/10/2026", "amount_cents": 0,
                             "entry_type": "saldo_inicial", "status": "realizado",
                             "description": "Saldo inicial de outubro"})
    assert r0["ok"], r0

    win.navigate("Documentos")
    for _ in range(5):
        app.processEvents()
    page = win._pages["Documentos"]

    def wait_page(timeout=60.0):
        progress_seen: list[str] = []
        end = time.time() + timeout
        while page._busy and time.time() < end:
            app.processEvents()
            lb = getattr(page, "_busy_label", None)
            if lb is not None:
                try:
                    txt = lb.text()
                    if txt and (not progress_seen or progress_seen[-1] != txt):
                        progress_seen.append(txt)
                except RuntimeError:
                    pass
            time.sleep(0.01)
        for _ in range(8):
            app.processEvents()
        assert not page._busy, "importação não terminou"
        return progress_seen

    def import_table_ui(path: Path, sheet: str | None = None) -> dict:
        preview = svc.import_service.preview(bid, str(path), sheet=sheet)
        dlg = ImportDialog(svc, bid, preview)
        idx = dlg.type_col_combo.findData("Tipo")
        assert idx >= 0
        dlg.type_col_combo.setCurrentIndex(idx)
        rd = dlg.result_data()
        dlg.deleteLater()

        def fn(service, business_id, p, mapping, options, sh, save_name, progress=None):
            return service.import_service.import_table(
                business_id, p, mapping, options, sh, save_name, progress_cb=progress)

        page._run_worker(fn, (bid, str(path), rd["mapping"], rd["options"],
                              rd["sheet"] or sheet, rd["save_name"]), page._after_table_import)
        progress = wait_page()
        return {
            "message": page.last_message, "kind": page.last_message_kind,
            "mapping": rd["mapping"], "progress_signals": progress,
            "entries": len(svc.list_entries(bid)), "documents": len(svc.list_documents(bid)),
        }

    imp = KIT / "01_Importar"
    results["import_vendas_out"] = import_table_ui(imp / "vendas_10_2026.csv")
    results["import_despesas_xlsx"] = import_table_ui(imp / "despesas_out_nov.xlsx", "Despesas")
    results["import_vendas_nov"] = import_table_ui(imp / "vendas_11_2026.csv")

    # PDF pelo worker real da tela Documentos
    pdf_path = imp / "relatorio_fechamento_novembro.pdf"
    preview_pdf = svc.import_service.preview(bid, str(pdf_path))
    results["preview_pdf"] = {"kind": preview_pdf.get("kind"), "warnings": preview_pdf.get("warnings")}
    page._run_worker(
        lambda service, business_id, p, progress=None:
            service.import_service.import_pdf(business_id, p, progress_cb=progress),
        (bid, str(pdf_path)), page._after_pdf_import)
    pdf_progress = wait_page()
    results["import_pdf"] = {"message": page.last_message, "kind": page.last_message_kind,
                             "progress_signals": pdf_progress,
                             "documents": len(svc.list_documents(bid))}

    # duplicado e divergente pelos mesmos workers da UI
    results["import_duplicado"] = import_table_ui(
        KIT / "02_Testes_de_revisao" / "vendas_11_copia_identica.csv")
    results["import_divergente"] = import_table_ui(
        KIT / "02_Testes_de_revisao" / "venda_com_valor_divergente.csv")

    entries = svc.list_entries(bid)
    oct_ = svc.analyze(bid, 2026, 10, today=date(2026, 12, 27))
    nov = svc.analyze(bid, 2026, 11, today=date(2026, 12, 27))
    m10, c10, m11, c11 = oct_["metrics"], oct_["cash"], nov["metrics"], nov["cash"]
    receb = [e for e in entries if e.entry_type == "venda" and e.status == "a_receber"
             and e.entry_date.startswith("2026-11")]

    g = svc.create_goal(bid, {"goal_type": "aumentar_faturamento", "title": "Meta dezembro",
                              "target_value_cents": 750000, "start_date": "2026-12-01",
                              "end_date": "2026-12-31"})
    ev_goal = svc.evaluate_goals(bid, today=date(2026, 12, 27))[0]["evaluation"]
    sim = svc.simulate_scenarios(bid, {
        "revenue_cents": 600000, "variable_cost_pct": 25, "fixed_costs_cents": 240000,
        "new_monthly_cost_cents": 30000, "goal_revenue_cents": 750000,
        "growth_pessimistic_pct": 5, "growth_base_pct": 15, "growth_optimistic_pct": 25,
    })
    from app.engines.scenarios import evaluate_campaign
    camp = evaluate_campaign({"investment_cents": 30000, "margin_per_sale_cents": 4500,
                              "extra_sales": 0, "capacity_ok": True})

    values = {
        "out_faturamento": m10["faturamento_cents"], "out_vendas": m10["vendas_quantidade"],
        "out_ticket": m10["ticket_medio_cents"], "out_variaveis": m10["custos_variaveis_cents"],
        "out_fixas": m10["despesas_fixas_cents"], "out_resultado": m10["resultado_cents"],
        "out_mc_pct": float(m10["margem_contribuicao_pct"]),
        "out_margem_pct": float(m10["margem_resultado_pct"]),
        "out_pe": m10["ponto_equilibrio_cents"],
        "out_saldo_inicial": c10["opening_balance_cents"],
        "out_recebimentos": c10["inflows_cents"], "out_pagamentos": c10["outflows_cents"],
        "out_saldo_final": c10["closing_balance_cents"], "out_contas_receber": 0,
        "nov_faturamento": m11["faturamento_cents"], "nov_vendas": m11["vendas_quantidade"],
        "nov_ticket": m11["ticket_medio_cents"], "nov_variaveis": m11["custos_variaveis_cents"],
        "nov_fixas": m11["despesas_fixas_cents"], "nov_resultado": m11["resultado_cents"],
        "nov_mc_pct": float(m11["margem_contribuicao_pct"]),
        "nov_margem_pct": float(m11["margem_resultado_pct"]),
        "nov_pe": m11["ponto_equilibrio_cents"],
        "nov_saldo_inicial": c11["opening_balance_cents"],
        "nov_recebimentos": c11["inflows_cents"], "nov_pagamentos": c11["outflows_cents"],
        "nov_saldo_final": c11["closing_balance_cents"],
        "nov_contas_receber": sum(e.amount_cents for e in receb),
        "nov_contas_receber_qtd": len(receb),
        "variacao_faturamento_pct": float(nov["comparisons"]["faturamento_cents"]["pct"]),
        "variacao_resultado_pct": float(nov["comparisons"]["resultado_cents"]["pct"]),
        "meta_dez_7500": g["ok"], "meta_dez_progresso_real": ev_goal["has_progress"],
        "meta_dez_referencia": ev_goal["reference_cents"], "meta_dez_crescimento_pct": float(ev_goal["required_pct"]),
        "cenario_5pct": [sim["scenarios"]["pessimista"]["revenue_cents"], sim["scenarios"]["pessimista"]["result_cents"]],
        "cenario_15pct": [sim["scenarios"]["base"]["revenue_cents"], sim["scenarios"]["base"]["result_cents"]],
        "cenario_25pct": [sim["scenarios"]["otimista"]["revenue_cents"], sim["scenarios"]["otimista"]["result_cents"]],
        "campanha_cobertura": sim["new_cost_coverage_revenue_cents"],
        "campanha_pe": sim["breakeven_after_new_cost_cents"],
        "campanha_vendas_inteiras": camp["sales_to_cover_cost"],
        "total_lancamentos": len(entries),
        "documentos": len(svc.list_documents(bid)),
        "conexoes_abertas_instancia_principal": db.open_connection_count(),
        "revisoes": sorted({r["category"] for r in svc.list_reviews(bid)}),
    }
    expected = {
        "out_faturamento": 480000, "out_vendas": 80, "out_ticket": 6000, "out_variaveis": 120000,
        "out_fixas": 210000, "out_resultado": 150000, "out_mc_pct": 75.0, "out_margem_pct": 31.25,
        "out_pe": 280000, "out_saldo_inicial": 0, "out_recebimentos": 480000,
        "out_pagamentos": 330000, "out_saldo_final": 150000, "out_contas_receber": 0,
        "nov_faturamento": 600000, "nov_vendas": 100, "nov_ticket": 6000, "nov_variaveis": 150000,
        "nov_fixas": 240000, "nov_resultado": 210000, "nov_mc_pct": 75.0, "nov_margem_pct": 35.0,
        "nov_pe": 320000, "nov_saldo_inicial": 150000, "nov_recebimentos": 570000,
        "nov_pagamentos": 390000, "nov_saldo_final": 330000, "nov_contas_receber": 30000,
        "nov_contas_receber_qtd": 5, "variacao_faturamento_pct": 25.0,
        "variacao_resultado_pct": 40.0, "meta_dez_7500": True, "meta_dez_progresso_real": False,
        "meta_dez_referencia": 600000, "meta_dez_crescimento_pct": 25.0,
        "cenario_5pct": [630000, 202500], "cenario_15pct": [690000, 247500],
        "cenario_25pct": [750000, 292500], "campanha_cobertura": 40000, "campanha_pe": 360000,
        "campanha_vendas_inteiras": 7, "total_lancamentos": 195, "documentos": 5,
        "conexoes_abertas_instancia_principal": 1,
    }
    checks = {k: (values.get(k) == v) for k, v in expected.items()}
    results["gabarito"] = {"valores": values, "esperado": expected, "checks": checks,
                           "todos_conferem": all(checks.values())}
    ev["resultados"] = results

    win.close()
    for _ in range(8):
        app.processEvents()
    db.close()
    ev["banco_apos_fechar_existe"] = db.path.exists()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(ev, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "gabarito_ok": all(checks.values()),
        "checks_falhos": [k for k, ok in checks.items() if not ok],
        "valores": values,
        "mensagens_ui": {k: v.get("message") for k, v in results.items()
                         if isinstance(v, dict) and "message" in v},
        "evidencia": str(OUT),
    }, ensure_ascii=False, indent=2))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
