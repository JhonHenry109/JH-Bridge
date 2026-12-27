"""Motor de recomendações: biblioteca de estratégias, restrições e orientação."""
from __future__ import annotations

import json
from functools import lru_cache

from app.core import paths
from app.core.constants import ORIENTATION_STATES, RESTRICTION_CODES, STRATEGY_RESTRICTION_FLAGS


@lru_cache(maxsize=1)
def load_strategies() -> list[dict]:
    path = paths.knowledge_dir() / "strategies.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("strategies", [])


def reload_strategies() -> list[dict]:
    load_strategies.cache_clear()
    return load_strategies()


def get_strategy(strategy_id: str) -> dict | None:
    for s in load_strategies():
        if s["id"] == strategy_id:
            return s
    return None


def strategy_blockers(strategy: dict, active_codes: set[str] | list[str]) -> list[str]:
    """Retorna códigos de restrição ativos que bloqueiam a estratégia."""
    active = set(active_codes or [])
    flags = set(strategy.get("flags", []))
    blockers = []
    for code in active:
        if code.startswith("ja_tentei:"):
            if code.split(":", 1)[1] == strategy["id"]:
                blockers.append(code)
            continue
        req_flags = set(STRATEGY_RESTRICTION_FLAGS.get(code, []))
        if flags & req_flags:
            blockers.append(code)
    return blockers


def blocker_label(code: str, tried_names: dict | None = None) -> str:
    if code.startswith("ja_tentei:"):
        sid = code.split(":", 1)[1]
        return f"Já tentei esta estratégia ({sid})"
    return RESTRICTION_CODES.get(code, code)


def recommend(
    findings: list[dict],
    active_restrictions: list[str],
    tried_ids: list[str] | None = None,
    max_recommendations: int = 6,
) -> dict:
    """Relaciona diagnósticos + estratégias + restrições.

    Retorna recomendações priorizadas com estado de orientação explícito,
    estratégias bloqueadas com o motivo, e alternativas quando possível.
    """
    strategies = load_strategies()
    by_id = {s["id"]: s for s in strategies}
    active = set(active_restrictions or [])
    for sid in tried_ids or []:
        active.add(f"ja_tentei:{sid}")

    recs: list[dict] = []
    blocked: list[dict] = []
    seen: set[str] = set()
    priority = {"alto": 0, "medio": 1, "baixo": 2}

    maintain_only = all(f.get("orientation") == "manter" for f in findings) and bool(findings)
    if maintain_only:
        # quando não há problemas, nenhuma estratégia de mudança é empurrada
        return {
            "recommendations": [], "blocked": [], "alternatives": [],
            "maintain_only": True, "no_viable": False,
            "conclusion": "Com as evidências disponíveis, não há necessidade de mudanças agora. Manter o acompanhamento é a orientação.",
            "active_restrictions": sorted(active), "catalog_size": len(strategies),
            "limitations": [
                "As estratégias são possibilidades para investigar, não garantias de resultado.",
                "O sistema não estima retorno sem premissas informadas por você.",
            ],
        }

    ordered_findings = sorted(findings, key=lambda f: priority.get(f.get("severity", "baixo"), 3))
    for finding in ordered_findings:
        for sid in finding.get("strategies", []):
            s = by_id.get(sid)
            if not s:
                continue
            blockers = strategy_blockers(s, active)
            if blockers:
                if sid not in seen:
                    seen.add(sid)
                    blocked.append({
                        "strategy": s, "finding_id": finding["id"], "finding_title": finding["title"],
                        "blockers": [blocker_label(b) for b in blockers],
                        "orientation": "incompativel", "orientation_label": ORIENTATION_STATES["incompativel"],
                        "explanation": "Esta estratégia não foi incluída porque conflita com uma restrição informada por você.",
                    })
                continue
            if sid in seen:
                continue
            seen.add(sid)
            recs.append({
                "strategy": s,
                "finding_id": finding["id"], "finding_title": finding["title"],
                "finding_severity": finding.get("severity", "baixo"),
                "orientation": finding.get("orientation", "investigar"),
                "orientation_label": ORIENTATION_STATES.get(finding.get("orientation", "investigar")),
                "reason": finding.get("title", ""),
                "blockers": [],
            })
            if len(recs) >= max_recommendations:
                break
        if len(recs) >= max_recommendations:
            break

    # Sugestões alternativas de baixo custo para estratégias bloqueadas por preço/investimento
    alternatives: list[dict] = []
    blocked_ids = {b["strategy"]["id"] for b in blocked}
    preferred_when_price_blocked = ["fidelizacao", "combos_produtos", "divulgacao_organica", "indicacoes",
                                    "comparar_fornecedores", "revisar_despesas_recorrentes", "horarios_ociosos"]
    if blocked and any(any("preço" in x.lower() or "aumentar preços" in x.lower() for x in b["blockers"]) for b in blocked):
        for sid in preferred_when_price_blocked:
            s = by_id.get(sid)
            if s and not strategy_blockers(s, active) and sid not in {r["strategy"]["id"] for r in recs}:
                alternatives.append(s)

    no_viable = (not recs) and (bool(blocked)) and not maintain_only
    conclusion = ""
    if maintain_only or not findings:
        conclusion = "Com as evidências disponíveis, não há necessidade de mudanças agora. Manter o acompanhamento é a orientação."
    elif no_viable:
        conclusion = ("Não há estratégia adequadamente sustentada para as suas restrições no momento. "
                      "Você pode revisar alguma restrição ou registrar novos dados para reavaliar.")
    elif recs:
        conclusion = "As sugestões abaixo foram relacionadas ao que foi encontrado no diagnóstico. Escolha o que fizer sentido para você."

    return {
        "recommendations": recs,
        "blocked": blocked,
        "alternatives": [{"id": s["id"], "name": s["name"], "category": s["category"]} for s in alternatives],
        "maintain_only": maintain_only,
        "no_viable": no_viable,
        "conclusion": conclusion,
        "active_restrictions": sorted(active),
        "catalog_size": len(strategies),
        "limitations": [
            "As estratégias são possibilidades para investigar, não garantias de resultado.",
            "O sistema não estima retorno sem premissas informadas por você.",
        ],
    }


def filter_catalog(active_restrictions: list[str], category: str | None = None,
                   search: str = "", tried_ids: list[str] | None = None) -> list[dict]:
    active = set(active_restrictions or [])
    for sid in tried_ids or []:
        active.add(f"ja_tentei:{sid}")
    out = []
    q = search.strip().lower()
    for s in load_strategies():
        if category and category != "todas" and s["category"] != category:
            continue
        if q and q not in s["name"].lower() and q not in s["objective"].lower():
            continue
        blockers = strategy_blockers(s, active)
        out.append({**s, "blockers": [blocker_label(b) for b in blockers], "available": not blockers})
    return out
