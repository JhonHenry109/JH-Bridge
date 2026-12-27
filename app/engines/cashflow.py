"""Motor de fluxo de caixa, projeção e simulador de crescimento comercial.

Caixa é diferente de resultado:
- Venda a prazo (status 'a_receber') entra no faturamento, mas não no caixa.
- Empréstimo e aporte aumentam o caixa, mas não são faturamento.
- Retirada pessoal reduz o caixa, mas não é despesa do negócio.
- Pagamento futuro ('a_pagar', 'previsto') não reduz o caixa antes de ser pago.
- Saldo inicial ausente não vira zero: o saldo final fica desconhecido.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from app.core.constants import (
    CASH_IN_STATUSES,
    INFLOW_CASH_TYPES,
    OUTFLOW_CASH_TYPES,
)
from app.core.money import add_months, iso
from app.models.entities import Entry

D = Decimal


def _effective_date(e: Entry) -> str:
    return e.settled_date or e.entry_date


def is_cash_inflow(e: Entry) -> bool:
    return (e.deleted_at is None and e.entry_type in INFLOW_CASH_TYPES
            and e.status in {"recebido", "realizado"})


def is_cash_outflow(e: Entry) -> bool:
    return (e.deleted_at is None and e.entry_type in OUTFLOW_CASH_TYPES
            and e.status in {"pago", "realizado"})


def cash_flow(entries: Iterable[Entry], start: date | str | None = None,
              end: date | str | None = None) -> dict:
    s = start.isoformat() if isinstance(start, date) else start
    e_ = end.isoformat() if isinstance(end, date) else end
    entries = [e for e in entries if e.deleted_at is None]

    opening_entries = [e for e in entries if e.entry_type == "saldo_inicial"
                       and e.status not in {"cancelado", "previsto"}
                       and (not e_ or e.entry_date <= e_)]
    opening_known = len(opening_entries) > 0
    opening = sum(int(e.amount_cents) for e in opening_entries) if opening_known else None

    # movimentos anteriores ao início entram no saldo de abertura
    prior_in = prior_out = 0
    inflows = outflows = 0
    inflow_items: list[Entry] = []
    outflow_items: list[Entry] = []
    for e in entries:
        if e.entry_type == "saldo_inicial":
            continue
        d = _effective_date(e)
        inflow = is_cash_inflow(e)
        outflow = is_cash_outflow(e)
        if not (inflow or outflow):
            continue
        before = bool(s and d < s)
        in_period = (not s or d >= s) and (not e_ or d <= e_)
        if before:
            if inflow:
                prior_in += int(e.amount_cents)
            else:
                prior_out += int(e.amount_cents)
        elif in_period:
            if inflow:
                inflows += int(e.amount_cents)
                inflow_items.append(e)
            else:
                outflows += int(e.amount_cents)
                outflow_items.append(e)

    net = inflows - outflows
    if opening_known:
        opening_total = opening + prior_in - prior_out
        closing = opening_total + net
    else:
        opening_total = None
        closing = None

    return {
        "period_start": s, "period_end": e_,
        "opening_known": opening_known,
        "opening_balance_cents": opening_total,
        "inflows_cents": inflows,
        "outflows_cents": outflows,
        "net_cents": net,
        "closing_balance_cents": closing,
        "inflows_count": len(inflow_items),
        "outflows_count": len(outflow_items),
        "evidence": {"inflows": [x.id for x in inflow_items], "outflows": [x.id for x in outflow_items],
                     "opening": [x.id for x in opening_entries]},
        "limitation": None if opening_known else
        "Saldo inicial não informado: o saldo final não pode ser calculado. Apenas o movimento líquido do período é mostrado.",
    }


def project_cash(
    opening_cents: int | None,
    months: int,
    monthly_inflows_cents: int,
    monthly_outflows_cents: int,
    one_time_events: list[dict] | None = None,
    start: date | None = None,
) -> dict:
    """Projeção simples mês a mês (1 a 12 meses).

    one_time_events: [{'month_index': 1..n, 'description': str, 'amount_cents': int, 'direction': 'in'|'out'}]
    """
    start = start or date.today().replace(day=1)
    months = max(1, min(int(months), 12))
    events = one_time_events or []
    rows = []
    balance = opening_cents
    first_negative = None
    for i in range(1, months + 1):
        m_start = add_months(start, i - 1)
        label = m_start.strftime("%m/%Y")
        extra_in = sum(ev["amount_cents"] for ev in events if ev["month_index"] == i and ev["direction"] == "in")
        extra_out = sum(ev["amount_cents"] for ev in events if ev["month_index"] == i and ev["direction"] == "out")
        inflow = monthly_inflows_cents + extra_in
        outflow = monthly_outflows_cents + extra_out
        net = inflow - outflow
        if balance is not None:
            balance = balance + net
            if balance < 0 and first_negative is None:
                first_negative = i
        rows.append({
            "month_index": i, "month": label,
            "inflows_cents": inflow, "outflows_cents": outflow,
            "net_cents": net,
            "balance_cents": balance,
            "extra_events": [ev for ev in events if ev["month_index"] == i],
        })
    return {
        "start": start.isoformat(), "months": months,
        "opening_known": opening_cents is not None,
        "opening_cents": opening_cents,
        "monthly_inflows_cents": monthly_inflows_cents,
        "monthly_outflows_cents": monthly_outflows_cents,
        "rows": rows,
        "first_negative_month": first_negative,
        "limitation": None if opening_cents is not None else
        "Sem saldo atual informado, o saldo mês a mês não é calculado. Apenas o movimento líquido é projetado.",
    }


def growth_simulator(
    working_days: int,
    transactions_per_day: Decimal | float,
    ticket_cents: int,
    cost_per_sale_cents: int,
    fixed_costs_cents: int,
    extra_costs_cents: int = 0,
) -> dict:
    """Faturamento = dias de funcionamento x transações por dia x ticket médio."""
    t = D(str(transactions_per_day))
    sales = D(working_days) * t
    revenue = int((sales * D(ticket_cents)).quantize(D("1"), rounding=ROUND_HALF_UP))
    variable = int((sales * D(cost_per_sale_cents)).quantize(D("1"), rounding=ROUND_HALF_UP))
    fixed = int(fixed_costs_cents) + int(extra_costs_cents)
    contribution = revenue - variable
    result = contribution - fixed
    breakeven_sales = None
    if ticket_cents > cost_per_sale_cents:
        breakeven_sales = int((D(fixed) * D(100) / D(ticket_cents - cost_per_sale_cents) * D(100)).quantize(
            D("1"), rounding=ROUND_HALF_UP)) / 100
    return {
        "days": working_days, "transactions_per_day": float(t),
        "monthly_sales": float(sales.quantize(D("0.01"))),
        "ticket_cents": ticket_cents, "cost_per_sale_cents": cost_per_sale_cents,
        "revenue_cents": revenue, "variable_costs_cents": variable,
        "fixed_costs_cents": fixed, "result_cents": result,
        "contribution_cents": contribution,
        "breakeven_sales_count": breakeven_sales,
        "breakeven_revenue_cents": (int((D(breakeven_sales) * D(ticket_cents)).quantize(D("1"))) if breakeven_sales else None),
        "assumptions": [
            "Faturamento = dias de funcionamento x transações por dia x ticket médio.",
            "Cada venda tem o mesmo custo por venda informado.",
            "A capacidade de atendimento não é verificada: confirme se o negócio consegue atender às vendas adicionais.",
            "Aumentar preços pode reduzir a demanda; simule também a queda na quantidade de vendas.",
        ],
    }


def sales_needed_for_goal(
    target_revenue_cents: int,
    current_revenue_cents: int,
    current_ticket_cents: int | None,
    current_sales_count: int | None,
) -> dict:
    """Quantas vendas adicionais ou qual ticket seria necessário para uma meta de faturamento."""
    out = {"additional_revenue_cents": max(0, target_revenue_cents - current_revenue_cents),
           "additional_sales": None, "required_ticket_cents": None, "ticket_growth_pct": None}
    if current_ticket_cents and current_ticket_cents > 0:
        out["additional_sales"] = int(
            (D(target_revenue_cents - current_revenue_cents) * 100 / D(current_ticket_cents)).quantize(
                D("1"), rounding=ROUND_HALF_UP)) / 100
    if current_sales_count and current_sales_count > 0:
        out["required_ticket_cents"] = int((D(target_revenue_cents) / D(current_sales_count)).quantize(
            D("1"), rounding=ROUND_HALF_UP))
        if current_ticket_cents and current_ticket_cents > 0:
            out["ticket_growth_pct"] = (D(out["required_ticket_cents"] - current_ticket_cents) * 100
                                        / D(current_ticket_cents)).quantize(D("0.01"), rounding=ROUND_HALF_UP)
    return out
