"""Motor de indicadores financeiros (independente da interface).

Regras principais
-----------------
- Faturamento = vendas reconhecidas (tipo 'venda', status recebido/a_receber/realizado).
- Receitas totais = faturamento + outras receitas operacionais ('receita').
- Custos variáveis = 'custo_variavel' + 'outra_despesa' + 'imposto' (reconhecidos).
- Despesas fixas = 'despesa_fixa' (reconhecidas).
- Resultado operacional simplificado = receitas - custos variáveis - despesas fixas.
- Margem de contribuição = receitas - custos variáveis.
- Ponto de equilíbrio = despesas fixas / margem de contribuição (decimal).
- Ticket médio = faturamento / quantidade de vendas (transações), nunca quantidade de produtos.
- Valores ausentes ficam como None (nunca viram zero automático).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from app.core.constants import (
    FIXED_COST_TYPES,
    IGNORED_STATUS,
    INFLOW_CASH_TYPES,
    OUTFLOW_CASH_TYPES,
    RECOGNIZED_EXPENSE_STATUSES,
    RECOGNIZED_REVENUE_STATUSES,
    REVENUE_TYPES,
    VARIABLE_COST_TYPES,
)
from app.core.money import format_brl, format_percent, iso
from app.models.entities import Entry, Goal

D = Decimal


def _rec(e: Entry) -> bool:
    return e.deleted_at is None and e.status not in IGNORED_STATUS


def filter_period(entries: Iterable[Entry], start: date | str | None, end: date | str | None) -> list[Entry]:
    s = start.isoformat() if isinstance(start, date) else start
    e_ = end.isoformat() if isinstance(end, date) else end
    out = []
    for e in entries:
        if e.deleted_at is not None or e.status == "cancelado":
            continue
        if s and e.entry_date < s:
            continue
        if e_ and e.entry_date > e_:
            continue
        out.append(e)
    return out


def _recognized_revenue(e: Entry) -> bool:
    return (e.deleted_at is None and e.entry_type in REVENUE_TYPES
            and e.status in RECOGNIZED_REVENUE_STATUSES)


def _recognized_expense(e: Entry) -> bool:
    return (e.deleted_at is None
            and (e.entry_type in VARIABLE_COST_TYPES or e.entry_type in FIXED_COST_TYPES)
            and e.status in RECOGNIZED_EXPENSE_STATUSES)


def sum_type(entries: Iterable[Entry], types: set[str], recognized_only: bool = True) -> int:
    total = 0
    for e in entries:
        if e.deleted_at is not None or e.status in IGNORED_STATUS:
            continue
        if e.entry_type not in types:
            continue
        if recognized_only and e.entry_type in REVENUE_TYPES and not _recognized_revenue(e):
            continue
        if recognized_only and e.entry_type not in REVENUE_TYPES and not _recognized_expense(e):
            continue
        total += int(e.amount_cents)
    return total


def compute_metrics(entries: Iterable[Entry], start: date | str | None = None,
                    end: date | str | None = None) -> dict:
    """Calcula indicadores do período. Retorna dict estruturado com evidências."""
    all_entries = [e for e in entries if e.deleted_at is None]
    period = filter_period(all_entries, start, end)
    acknowledged = [e for e in period if e.status not in {"cancelado", "previsto"}]

    has_data = len(acknowledged) > 0
    revenue_entries = [e for e in period if _recognized_revenue(e) and e.entry_type == "venda"]
    other_rev_entries = [e for e in period if _recognized_revenue(e) and e.entry_type == "receita"]
    var_entries = [e for e in period if _recognized_expense(e) and e.entry_type in VARIABLE_COST_TYPES]
    fix_entries = [e for e in period if _recognized_expense(e) and e.entry_type in FIXED_COST_TYPES]

    faturamento = sum(int(e.amount_cents) for e in revenue_entries) if has_data else None
    outras_receitas = sum(int(e.amount_cents) for e in other_rev_entries) if has_data else None
    if has_data:
        receitas_total = int(faturamento or 0) + int(outras_receitas or 0)
        custos_variaveis = sum(int(e.amount_cents) for e in var_entries)
        despesas_fixas = sum(int(e.amount_cents) for e in fix_entries)
        margem_contrib = receitas_total - custos_variaveis
        resultado = margem_contrib - despesas_fixas
        margem_contrib_pct = (D(margem_contrib) * 100 / D(receitas_total)) if receitas_total > 0 else None
        margem_resultado_pct = (D(resultado) * 100 / D(receitas_total)) if receitas_total > 0 else None
        if margem_contrib_pct is not None and margem_contrib > 0 and despesas_fixas >= 0:
            # ponto de equilíbrio = despesas fixas / (margem de contribuição em decimal)
            breakeven = int((D(despesas_fixas) * 100 / margem_contrib_pct).quantize(D("1"), rounding=ROUND_HALF_UP))
        else:
            breakeven = None
    else:
        receitas_total = None
        custos_variaveis = None
        despesas_fixas = None
        margem_contrib = None
        resultado = None
        margem_contrib_pct = None
        margem_resultado_pct = None
        breakeven = None

    sales_count = len(revenue_entries) if has_data else None
    ticket = None
    if has_data and sales_count and sales_count > 0 and faturamento is not None:
        ticket = int((D(faturamento) / D(sales_count)).quantize(D("1"), rounding=ROUND_HALF_UP))

    # Dias com movimento (para comparação de períodos incompletos)
    dates_with_moves = sorted({e.entry_date for e in acknowledged})
    total_despesas = (custos_variaveis + despesas_fixas) if has_data else None

    limitations: list[str] = []
    if not has_data:
        limitations.append("Não há registros no período. Os indicadores não foram calculados.")
    if has_data and resultado is not None:
        limitations.append(
            "Resultado operacional simplificado: considera apenas os registros classificados. "
            "Não representa lucro líquido contábil (não inclui depreciação, provisões ou ajustes contábeis)."
        )
    if has_data and custos_variaveis == 0 and (faturamento or 0) > 0:
        limitations.append("Nenhum custo variável foi registrado. O resultado pode estar superestimado.")
    if has_data and despesas_fixas == 0:
        limitations.append("Nenhuma despesa fixa foi registrada. Verifique se elas existem.")

    return {
        "period_start": iso(start) if isinstance(start, date) else start,
        "period_end": iso(end) if isinstance(end, date) else end,
        "has_data": has_data,
        "entry_count": len(period),
        "status": "calculado" if has_data else "dados_insuficientes",
        # valores em centavos (None = ausente)
        "faturamento_cents": faturamento,
        "outras_receitas_cents": outras_receitas,
        "receitas_total_cents": receitas_total,
        "custos_variaveis_cents": custos_variaveis,
        "despesas_fixas_cents": despesas_fixas,
        "despesas_total_cents": total_despesas,
        "margem_contribuicao_cents": margem_contrib,
        "resultado_cents": resultado,
        "margem_contribuicao_pct": margem_contrib_pct,
        "margem_resultado_pct": margem_resultado_pct,
        "ponto_equilibrio_cents": breakeven,
        "vendas_quantidade": sales_count,
        "ticket_medio_cents": ticket,
        "dias_com_movimento": len(dates_with_moves),
        "limitations": limitations,
        # evidências: ids dos registros usados
        "evidence": {
            "vendas": [e.id for e in revenue_entries],
            "receitas": [e.id for e in other_rev_entries],
            "custos_variaveis": [e.id for e in var_entries],
            "despesas_fixas": [e.id for e in fix_entries],
        },
        "confidence": "estimado" if not has_data else "calculado",
    }


def variation(current_cents: int | None, previous_cents: int | None) -> dict:
    """Variação absoluta e percentual entre dois valores.

    O percentual só é calculado quando o valor anterior é positivo.
    Com anterior zero ou negativo, explica a mudança em valores absolutos.
    """
    if current_cents is None or previous_cents is None:
        return {"absolute_cents": None, "pct": None, "status": "dados_insuficientes", "note": "Dados insuficientes para comparar."}
    abs_c = int(current_cents) - int(previous_cents)
    if previous_cents > 0:
        pct = (D(abs_c) * 100 / D(previous_cents)).quantize(D("0.01"), rounding=ROUND_HALF_UP)
        return {"absolute_cents": abs_c, "pct": pct, "status": "calculado", "note": ""}
    if previous_cents == 0:
        if abs_c == 0:
            note = "Os dois períodos estão zerados."
        else:
            note = f"O período anterior era zero; a mudança é de {format_brl(abs_c, show_sign=True)} em valores absolutos."
        return {"absolute_cents": abs_c, "pct": None, "status": "sem_percentual", "note": note}
    note = (f"O período anterior era negativo ({format_brl(previous_cents)}). "
            f"A mudança é de {format_brl(abs_c, show_sign=True)} em valores absolutos; percentual não se aplica.")
    return {"absolute_cents": abs_c, "pct": None, "status": "sem_percentual", "note": note}


def compare_metrics(current: dict, previous: dict) -> dict:
    fields = [
        ("faturamento_cents", "Faturamento"),
        ("receitas_total_cents", "Receitas totais"),
        ("custos_variaveis_cents", "Custos variáveis"),
        ("despesas_fixas_cents", "Despesas fixas"),
        ("despesas_total_cents", "Despesas totais"),
        ("margem_contribuicao_cents", "Margem de contribuição"),
        ("resultado_cents", "Resultado operacional"),
        ("ticket_medio_cents", "Ticket médio"),
        ("vendas_quantidade", "Quantidade de vendas"),
    ]
    out = {}
    for key, label in fields:
        cur = current.get(key)
        prev = previous.get(key)
        v = variation(cur, prev)
        out[key] = {"label": label, "current": cur, "previous": prev, **v}
    for key, label in [("margem_contribuicao_pct", "Margem de contribuição (%)"),
                       ("margem_resultado_pct", "Margem de resultado (%)")]:
        cur, prev = current.get(key), previous.get(key)
        if cur is None or prev is None:
            diff = None
        else:
            diff = (D(cur) - D(prev)).quantize(D("0.01"), rounding=ROUND_HALF_UP)
        out[key] = {"label": label, "current": cur, "previous": prev, "difference_pp": diff}
    return out


# ---------------------------------------------------------------------------
# Metas
# ---------------------------------------------------------------------------

GOAL_METRIC_KEYS = {
    "aumentar_faturamento": ("faturamento_cents", True),
    "aumentar_resultado": ("resultado_cents", True),
    "reduzir_despesas": ("despesas_total_cents", False),
    "aumentar_vendas": ("vendas_quantidade", True),
    "melhorar_ticket": ("ticket_medio_cents", True),
    "reserva": ("saldo_caixa_cents", True),
}


def goal_metric_value(goal: Goal, metrics: dict) -> int | None:
    key_dir = GOAL_METRIC_KEYS.get(goal.goal_type)
    if not key_dir:
        return None
    return metrics.get(key_dir[0])


def evaluate_goal(
    goal: Goal,
    period_metrics: dict | None,
    reference_metrics: dict | None = None,
    today: date | None = None,
    manual_current_cents: int | None = None,
) -> dict:
    """Avalia uma meta.

    period_metrics: indicadores do período da própria meta (start_date..end_date).
    reference_metrics: indicadores do período anterior, usados como referência
    (nunca como progresso efetivo da meta futura).
    """
    today = today or date.today()
    start = date.fromisoformat(goal.start_date)
    end = date.fromisoformat(goal.end_date)
    target = goal.target_value_cents
    higher_is_better = GOAL_METRIC_KEYS.get(goal.goal_type, (None, True))[1]

    result = {
        "goal_id": goal.id, "title": goal.title, "goal_type": goal.goal_type,
        "target_cents": target, "start_date": goal.start_date, "end_date": goal.end_date,
        "current_cents": None, "reference_cents": None, "reference_label": "Período anterior",
        "difference_cents": None, "required_pct": None, "progress_pct": None,
        "situation": "dados_insuficientes", "situation_label": "Dados insuficientes",
        "note": "", "has_progress": False, "days_left": (end - today).days,
    }
    if goal.goal_type in {"organizar", "personalizado"} and (target is None or target <= 0):
        result["situation"] = "em_andamento" if today >= start else "nao_iniciada"
        result["situation_label"] = "Em andamento" if today >= start else "Ainda não iniciada"
        result["has_progress"] = False
        result["note"] = "Meta sem valor monetário: acompanhe pelo checklist do plano."
        return result
    if target is None or target <= 0:
        result["note"] = "Informe um valor desejado maior que zero."
        return result
    if goal.goal_type in {"organizar", "personalizado"}:
        current = manual_current_cents
        result["current_cents"] = current
        if current is None:
            result["situation"] = "em_andamento" if today >= start else "nao_iniciada"
            result["situation_label"] = "Em andamento" if today >= start else "Ainda não iniciada"
            result["note"] = "Meta sem valor atual calculável automaticamente. Acompanhe pelo checklist do plano."
            return result
        progress = min(max(D(current) * 100 / D(target), D(0)), D(100))
        result["progress_pct"] = progress.quantize(D("0.01"))
        result["difference_cents"] = target - current
        result["has_progress"] = True
        if current >= target:
            result["situation"], result["situation_label"] = "atingida", "Meta atingida"
        elif today > end:
            result["situation"], result["situation_label"] = "nao_atingida", "Não atingida ao final do prazo"
        else:
            result["situation"], result["situation_label"] = "em_andamento", "Em andamento"
        return result

    # valor de referência (período anterior)
    if reference_metrics is not None:
        ref_val = reference_metrics.get(GOAL_METRIC_KEYS[goal.goal_type][0])
        result["reference_cents"] = ref_val
        if ref_val is not None and ref_val > 0:
            req = (D(target - ref_val) * 100 / D(ref_val)).quantize(D("0.01"), rounding=ROUND_HALF_UP)
            result["required_pct"] = req

    # período da meta ainda não começou
    if today < start:
        result["situation"], result["situation_label"] = "nao_iniciada", "Ainda não iniciada"
        result["note"] = "A meta ainda não começou. O resultado do período anterior serve apenas de referência."
        return result

    current = None
    if period_metrics is not None:
        current = period_metrics.get(GOAL_METRIC_KEYS[goal.goal_type][0])
    if goal.goal_type in {"organizar", "personalizado"} and current is None:
        current = manual_current_cents
    result["current_cents"] = current

    if current is None:
        if today > end:
            result["situation"], result["situation_label"] = "dados_insuficientes", "Dados insuficientes"
            result["note"] = "O prazo terminou, mas não há registros suficientes no período para avaliar a meta."
        else:
            result["situation"], result["situation_label"] = "nao_iniciada", "Ainda não iniciada"
            result["note"] = ("Ainda não há registros no período desta meta. "
                              "O resultado anterior é mostrado apenas como referência.")
        return result

    result["difference_cents"] = target - current
    if higher_is_better:
        progress = D(current) * 100 / D(target)
        if current >= target:
            progress = D(100)
        progress = max(progress, D(0))
        result["progress_pct"] = progress.quantize(D("0.01"))
        result["has_progress"] = True
        if current >= target:
            result["situation"], result["situation_label"] = "atingida", "Meta atingida"
        elif today > end:
            result["situation"], result["situation_label"] = "nao_atingida", "Não atingida ao final do prazo"
        else:
            result["situation"], result["situation_label"] = "em_andamento", "Em andamento"
    else:
        # reduzir despesas: base = valor de referência (período anterior) ou o próprio atual se já menor
        base = result["reference_cents"]
        if base is None or base <= 0:
            result["progress_pct"] = D(100) if current <= target else D(0)
        else:
            span = D(base) - D(target)
            if span > 0:
                p = (D(base) - D(current)) * 100 / span
                result["progress_pct"] = min(max(p, D(0)), D(100)).quantize(D("0.01"))
            else:
                result["progress_pct"] = D(100) if current <= target else D(0)
        result["has_progress"] = True
        if current <= target:
            result["situation"], result["situation_label"] = "atingida", "Meta atingida"
        elif today > end:
            result["situation"], result["situation_label"] = "nao_atingida", "Não atingida ao final do prazo"
        else:
            result["situation"], result["situation_label"] = "em_andamento", "Em andamento"
    return result


def describe_goal(goal: Goal, ev: dict) -> str:
    """Frase curta e compreensível sobre a meta."""
    label = ev["situation_label"]
    if ev["situation"] == "dados_insuficientes":
        return f"{goal.title}: dados insuficientes para avaliar."
    if ev["situation"] == "nao_iniciada":
        ref = ev.get("reference_cents")
        extra = ""
        if ref is not None and goal.goal_type in {"aumentar_faturamento", "aumentar_resultado", "melhorar_ticket"}:
            extra = f" No período anterior, o valor foi {format_brl(ref)} (referência, não progresso)."
        need = ""
        if ev.get("required_pct") is not None and goal.goal_type not in {"reduzir_despesas"}:
            need = f" Para chegar à meta a partir do período anterior, seria necessário crescer {format_percent(ev['required_pct'])}."
        return f"{goal.title}: ainda não iniciada.{need}{extra}"
    if ev["situation"] == "atingida":
        return f"{goal.title}: meta atingida ({format_brl(ev['current_cents'])} de {format_brl(ev['target_cents'])})."
    if ev["situation"] == "nao_atingida":
        return (f"{goal.title}: não atingida ao final do prazo. "
                f"Valor observado: {format_brl(ev['current_cents'])}; objetivo: {format_brl(ev['target_cents'])}.")
    prog = format_percent(ev.get("progress_pct")) if ev.get("progress_pct") is not None else "—"
    falta = format_brl(ev.get("difference_cents")) if ev.get("difference_cents") is not None else "—"
    if goal.goal_type == "reduzir_despesas":
        return f"{goal.title}: em andamento ({prog} do caminho). É preciso reduzir mais {falta}."
    return f"{goal.title}: em andamento ({prog}). Faltam {falta} para o objetivo."
