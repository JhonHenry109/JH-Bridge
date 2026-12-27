"""Gera evidência JSON dos indicadores da empresa demonstrativa e dos cenários de referência."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="jhbridge_ev_"))
os.environ["JHBRIDGE_DATA_DIR"] = str(TMP)

from app.core.db import Database  # noqa: E402
from app.engines import cashflow  # noqa: E402
from app.engines.scenarios import simulate_scenarios  # noqa: E402
from app.models.entities import Entry  # noqa: E402
from app.services.app_service import AppService  # noqa: E402
from app.services.demo_service import seed_demo  # noqa: E402


def met(x: dict) -> dict:
    return {k: (str(v) if str(type(v)).endswith("Decimal'>") else v) for k, v in x.items()}


def main():
    db = Database(TMP / "t.db")
    svc = AppService(db)
    r = seed_demo(svc)
    b = svc.businesses.get(r["business_id"])
    a = svc.analyze(b.id, 2026, 11)
    m, pm, c = a["metrics"], a["prev_metrics"], a["comparisons"]
    rec = svc.recommendations(b.id, 2026, 11)["recommendations"]
    params = {
        "revenue_cents": 400000, "variable_cost_pct": "60", "fixed_costs_cents": 120000,
        "new_monthly_cost_cents": 25000, "investment_cents": 0, "goal_revenue_cents": 500000,
        "growth_pessimistic_pct": "10", "growth_base_pct": "25", "growth_optimistic_pct": "40",
    }
    s = simulate_scenarios(params)

    # fluxo de caixa independente: 1.000 + 3.500 - 3.600 = 900
    def e(t, cents, dt, status, desc):
        return Entry(business_id=999, entry_date=dt, amount_cents=cents, entry_type=t, status=status, description=desc)
    fluxo = cashflow.cash_flow([
        e("saldo_inicial", 100000, "2026-11-01", "realizado", "Saldo inicial"),
        e("venda", 350000, "2026-11-10", "recebido", "Recebimentos"),
        e("despesa_fixa", 360000, "2026-11-20", "pago", "Pagamentos"),
    ], "2026-11-01", "2026-11-30")

    out = {
        "empresa": b.name, "ficticia": bool(b.is_demo),
        "outubro_2026": met(pm), "novembro_2026": met(m),
        "comparacoes": {k: {kk: str(vv) if kk in ("pct", "difference_pp") else vv for kk, vv in v.items()}
                        for k, v in c.items()},
        "metas": [{"titulo": g["goal"].title, "situacao": g["evaluation"]["situation_label"],
                   "progresso_pct": g["evaluation"].get("progress_pct"),
                   "crescimento_necessario_pct": g["evaluation"].get("required_pct")}
                  for g in a["goal_evals"]],
        "achados": [{"id": f["id"], "orientacao": f["orientation"], "severidade": f["severity"]} for f in a["findings"]],
        "recomendacoes": [x["strategy"]["id"] for x in rec["recommendations"]],
        "resumo_situacao_geral": a["summary"]["situacao_geral"],
        "cenarios": {k: {"faturamento": v["revenue_cents"], "custos_despesas": v["total_costs_cents"],
                         "resultado": v["result_cents"], "pe": v.get("breakeven_cents"),
                         "progresso_meta_pct": str(v.get("goal_progress_pct"))}
                     for k, v in s["scenarios"].items()},
        "novo_gasto_cobertura_cents": s["new_cost_coverage_revenue_cents"],
        "pe_pos_gasto_cents": s["breakeven_after_new_cost_cents"],
        "fluxo_caixa_exemplo": {"abertura": fluxo["opening_balance_cents"], "entradas": fluxo["inflows_cents"],
                                "saidas": fluxo["outflows_cents"], "saldo_final": fluxo["closing_balance_cents"]},
    }
    dest = ROOT / "REVISAO_CHATGPT" / "001_JH_BRIDGE_MVP" / "evidencias" / "demo_indicadores.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("ok:", dest)
    db.close()
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
