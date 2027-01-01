"""Projeção somente leitura. Cada bloco tem uma revisão de conteúdo."""
import json
from datetime import datetime, timezone

from app.core.constants import ENTRY_TYPES
from .identity import digest


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True,
                      allow_nan=False, default=str).encode()


def only(data, keys):
    return {k: data.get(k) for k in keys.split()}


def project(svc, bid, scope, months, details, period=None):
    with svc.db.transaction():
        if svc.get_setting(f"connect.{bid}") != scope or not svc.businesses.get(bid):
            raise PermissionError()
        y, m = period or svc.latest_data_month(bid)
        result = svc.recommendations(bid, y, m)
        a = result["analysis"]
        blocks = {
            "company": {"name": a["business"].name, "period": a["period_label"],
                        "partial": a["period_partial"], "demo": a["business"].is_demo,
                        "reviews": a["open_high_impact"], "details": details},
            "finance": only(a["metrics"], "has_data faturamento_cents receitas_total_cents "
                            "custos_variaveis_cents despesas_fixas_cents despesas_total_cents "
                            "resultado_cents ponto_equilibrio_cents limitations"),
            "cash": only(a["cash"], "opening_known opening_balance_cents inflows_cents outflows_cents "
                         "net_cents closing_balance_cents limitation"),
            "report": only(a["summary"], "situacao_geral mudancas_relevantes pontos_positivos"),
            "alerts": [only(x, "id title explanation orientation_label") for x in a["findings"][:20]],
            "tips": [only(r["strategy"], "name objective risks")
                     for r in result["recommendations"]["recommendations"][:10]],
            "goals": [only(g["evaluation"], "goal_id title target_cents current_cents start_date end_date")
                      for g in a["goal_evals"][:30]],
            "history": svc.monthly_evolution(bid, months, y, m),
        }
        if details:
            blocks["categories"] = svc.category_distribution(bid, y, m)[:30]
            ordered = sorted(a["entries_in_period"], key=lambda e: (e.entry_date, e.id), reverse=True)
            blocks["order"] = [str(e.id) for e in ordered[:100]]
            for e in ordered[:100]:
                blocks["e" + str(e.id)] = dict(date=e.entry_date, status=e.status,
                                              type=ENTRY_TYPES.get(e.entry_type, e.entry_type),
                                              category=e.category, cents=e.amount_cents)
        return blocks


def sync(blocks, cursor, previous):
    # Enviar o JSON de cada bloco exatamente como foi resumido, sem recodificar no telefone.
    values = {k: encode(v).decode() for k, v in blocks.items()}
    revisions = {k: digest(v.encode()) for k, v in values.items()}
    current = digest(encode(revisions))
    full = not previous or previous[0] != cursor
    old = {} if full else previous[1]
    return ({"v": 1, "schema": 1, "stamp": datetime.now(timezone.utc).isoformat(),
             "base": "" if full else cursor, "cursor": current, "revisions": revisions,
             "put": {k: v for k, v in values.items() if revisions[k] != old.get(k)},
             "delete": sorted(set(old) - set(values))}, (current, revisions))
